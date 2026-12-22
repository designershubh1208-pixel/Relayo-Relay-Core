from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from typing import Any

import redis.asyncio as aioredis


READY_QUEUE_KEY = "sched:ready"
USER_READY_PREFIX = "sched:ready:user:"
ACTIVE_USERS_SET = "sched:active_users"
DELAYED_QUEUE_KEY = "sched:delayed"
TELEMETRY_CHANNEL = "events:telemetry"
WORKER_HB_PREFIX = "worker:hb:"
JOB_LEASE_PREFIX = "job:lease:"
API_KEY_CACHE_PREFIX = "auth:apikey:"
RATE_LIMIT_PREFIX = "ratelimit:"

# Lua script to atomically pop up to `limit` items whose score <= max_score from a ZSET.
POP_DUE_ZSET_LUA = """
local key = KEYS[1]
local max_score = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local items = redis.call('ZRANGEBYSCORE', key, '-inf', max_score, 'LIMIT', 0, limit)
if #items > 0 then
    redis.call('ZREM', key, unpack(items))
end
return items
"""


def priority_score(priority: int, created_seq: int) -> float:
    """
    Compute ZSET score so higher priority pops first (smaller score in ZPOPMIN),
    and ties break in strict FIFO order using `created_seq`.
    priority is in [0, 100]; created_seq < 1e12.
    """
    return float(-priority * 1_000_000_000_000 + created_seq)


class RedisQueue:
    """Redis Sorted Sets (ZSET), Tenant Fair Queues, Heartbeats, Leases, Key Cache, and Telemetry Pub/Sub."""

    def __init__(self, client: aioredis.Redis) -> None:
        self.client = client
        self._pop_due_script = self.client.register_script(POP_DUE_ZSET_LUA)

    @classmethod
    def from_url(cls, redis_url: str) -> "RedisQueue":
        client = aioredis.from_url(redis_url, decode_responses=True)
        return cls(client)

    async def close(self) -> None:
        await self.client.aclose()

    async def ping(self) -> bool:
        return bool(await self.client.ping())

    @staticmethod
    def _ready_key(user_id: str | None) -> str:
        return f"{USER_READY_PREFIX}{user_id}" if user_id else READY_QUEUE_KEY

    async def enqueue_ready(
        self,
        job_id: str,
        priority: int,
        created_seq: int,
        user_id: str | None = None,
    ) -> None:
        score = priority_score(priority, created_seq)
        key = self._ready_key(user_id)
        pipe = self.client.pipeline()
        pipe.zadd(key, {job_id: score})
        if user_id:
            pipe.sadd(ACTIVE_USERS_SET, user_id)
        await pipe.execute()

    async def pop_ready(self, count: int = 1, user_id: str | None = None) -> list[str]:
        result = await self.client.zpopmin(self._ready_key(user_id), count=count)
        return [member for member, _score in result]

    async def pop_ready_fair(
        self,
        *,
        user_running: dict[str, int] | None = None,
        user_limits: dict[str, int] | None = None,
        default_user_slots: int = 3,
    ) -> tuple[str | None, str | None]:
        """
        Fairly pop one ready job ID across global queue and per-tenant queues,
        respecting each tenant's virtual worker slot limit.
        Returns (job_id, user_id).
        """
        global_pop = await self.client.zpopmin(READY_QUEUE_KEY, count=1)
        if global_pop:
            return global_pop[0][0], None

        active_users = list(await self.client.smembers(ACTIVE_USERS_SET))
        if not active_users:
            return None, None

        random.shuffle(active_users)
        running_map = user_running or {}
        limits_map = user_limits or {}

        for uid in active_users:
            cap = limits_map.get(uid, default_user_slots)
            if running_map.get(uid, 0) >= cap:
                continue
            q_key = self._ready_key(uid)
            popped = await self.client.zpopmin(q_key, count=1)
            if popped:
                return popped[0][0], uid
            if await self.client.zcard(q_key) == 0:
                await self.client.srem(ACTIVE_USERS_SET, uid)

        return None, None

    async def remove_ready(self, job_id: str, user_id: str | None = None) -> None:
        pipe = self.client.pipeline()
        pipe.zrem(READY_QUEUE_KEY, job_id)
        if user_id:
            pipe.zrem(self._ready_key(user_id), job_id)
        await pipe.execute()

    async def enqueue_delayed(self, job_id: str, run_at: datetime) -> None:
        ts = run_at.astimezone(timezone.utc).timestamp() if run_at.tzinfo else run_at.timestamp()
        await self.client.zadd(DELAYED_QUEUE_KEY, {job_id: ts})

    async def pop_due_delayed(self, now_ts: float | None = None, limit: int = 100) -> list[str]:
        score = now_ts if now_ts is not None else datetime.now(timezone.utc).timestamp()
        items = await self._pop_due_script(keys=[DELAYED_QUEUE_KEY], args=[score, limit])
        return list(items)

    async def remove_delayed(self, job_id: str) -> None:
        await self.client.zrem(DELAYED_QUEUE_KEY, job_id)

    async def queue_depths(self, user_id: str | None = None) -> dict[str, int]:
        if user_id:
            ready_count = await self.client.zcard(self._ready_key(user_id))
            delayed_count = await self.client.zcard(DELAYED_QUEUE_KEY)
            return {
                "ready": int(ready_count or 0),
                "delayed": int(delayed_count or 0),
            }

        global_ready = int(await self.client.zcard(READY_QUEUE_KEY) or 0)
        delayed_count = int(await self.client.zcard(DELAYED_QUEUE_KEY) or 0)
        active_users = list(await self.client.smembers(ACTIVE_USERS_SET))
        user_ready = 0
        if active_users:
            pipe = self.client.pipeline()
            for uid in active_users:
                pipe.zcard(self._ready_key(uid))
            counts = await pipe.execute()
            user_ready = sum(int(c or 0) for c in counts)
        return {
            "ready": global_ready + user_ready,
            "delayed": delayed_count,
        }

    async def set_worker_heartbeat(
        self,
        worker_id: str,
        payload: dict[str, Any],
        ttl_sec: int,
    ) -> None:
        key = f"{WORKER_HB_PREFIX}{worker_id}"
        await self.client.set(key, json.dumps(payload, default=str), ex=ttl_sec)

    async def is_worker_alive(self, worker_id: str) -> bool:
        key = f"{WORKER_HB_PREFIX}{worker_id}"
        return bool(await self.client.exists(key))

    async def get_alive_workers(self) -> set[str]:
        alive: set[str] = set()
        async for key in self.client.scan_iter(match=f"{WORKER_HB_PREFIX}*"):
            alive.add(key.removeprefix(WORKER_HB_PREFIX))
        return alive

    async def set_job_lease(self, job_id: str, worker_id: str, ttl_sec: int) -> None:
        key = f"{JOB_LEASE_PREFIX}{job_id}"
        await self.client.set(key, worker_id, ex=ttl_sec)

    async def refresh_job_lease(self, job_id: str, worker_id: str, ttl_sec: int) -> None:
        key = f"{JOB_LEASE_PREFIX}{job_id}"
        await self.client.set(key, worker_id, ex=ttl_sec)

    async def clear_job_lease(self, job_id: str) -> None:
        key = f"{JOB_LEASE_PREFIX}{job_id}"
        await self.client.delete(key)

    async def get_cached_api_key(self, key_hash: str) -> dict[str, Any] | None:
        raw = await self.client.get(f"{API_KEY_CACHE_PREFIX}{key_hash}")
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    async def set_cached_api_key(
        self,
        key_hash: str,
        payload: dict[str, Any],
        ttl_sec: int = 60,
    ) -> None:
        await self.client.set(
            f"{API_KEY_CACHE_PREFIX}{key_hash}",
            json.dumps(payload, default=str),
            ex=ttl_sec,
        )

    async def invalidate_cached_api_key(self, key_hash: str) -> None:
        await self.client.delete(f"{API_KEY_CACHE_PREFIX}{key_hash}")

    async def check_rate_limit(self, bucket: str, limit_per_min: int) -> tuple[bool, int]:
        if limit_per_min <= 0:
            return True, 0
        key = f"{RATE_LIMIT_PREFIX}{bucket}"
        pipe = self.client.pipeline()
        pipe.incr(key)
        pipe.ttl(key)
        count, ttl = await pipe.execute()
        if ttl is None or int(ttl) < 0:
            await self.client.expire(key, 60)
        current = int(count or 0)
        return current <= limit_per_min, max(limit_per_min - current, 0)

    async def publish_event(self, event_type: str, data: dict[str, Any]) -> None:
        envelope = {
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }
        await self.client.publish(TELEMETRY_CHANNEL, json.dumps(envelope, default=str))
