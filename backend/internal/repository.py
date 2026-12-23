from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import asyncpg

from backend.internal.backoff import calculate_backoff_seconds
from backend.internal.cron_utils import next_cron_run
from backend.internal.dag import CycleDetectedError, detect_cycle_in_graph, topological_sort
from backend.internal.models import DagCreateRequest, JobCreateRequest, ScheduleCreateRequest
from backend.internal.queue import RedisQueue
from backend.internal.state_machine import JobStatus, validate_transition


class JobNotFoundError(LookupError):
    pass


class ParentJobNotFoundError(LookupError):
    def __init__(self, missing_ids: list[UUID]) -> None:
        self.missing_ids = missing_ids
        super().__init__(f"Parent job(s) not found: {', '.join(str(i) for i in missing_ids)}")


class JobStateConflictError(RuntimeError):
    pass


class InvalidOtpError(ValueError):
    pass


class AuthError(PermissionError):
    pass


class JobRepository:
    def __init__(self, pool: asyncpg.Pool, redis_queue: RedisQueue | None = None) -> None:
        self.pool = pool
        self.redis = redis_queue

    async def register_user_with_password(
        self,
        *,
        name: str,
        email: str,
        password_hash: str,
        key_name: str,
        key_hash: str,
        key_preview: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        clean_email = email.strip().lower()
        clean_name = name.strip()
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                existing = await conn.fetchrow(
                    "SELECT * FROM users WHERE LOWER(email) = LOWER($1) FOR UPDATE",
                    clean_email,
                )
                if existing is not None and (existing.get("password_hash") or existing.get("verified_at") is not None):
                    raise JobStateConflictError("An account with this email already exists. Please sign in.")

                if existing is None:
                    user_row = await conn.fetchrow(
                        """
                        INSERT INTO users (name, email, password_hash, verified_at)
                        VALUES ($1, $2, $3, NOW())
                        RETURNING *
                        """,
                        clean_name,
                        clean_email,
                        password_hash,
                    )
                else:
                    user_row = await conn.fetchrow(
                        """
                        UPDATE users
                        SET name = $2,
                            password_hash = $3,
                            verified_at = COALESCE(verified_at, NOW()),
                            updated_at = NOW()
                        WHERE id = $1
                        RETURNING *
                        """,
                        existing["id"],
                        clean_name,
                        password_hash,
                    )

                key_row = await conn.fetchrow(
                    """
                    INSERT INTO api_keys (user_id, name, key_hash, key_preview, activated_at)
                    VALUES ($1, $2, $3, $4, NOW())
                    RETURNING *
                    """,
                    user_row["id"],
                    key_name,
                    key_hash,
                    key_preview,
                )
        return dict(user_row), dict(key_row)

    async def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM users WHERE LOWER(email) = LOWER($1)",
                email.strip().lower(),
            )
        return dict(row) if row is not None else None

    async def get_user_by_id(self, user_id: UUID) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE id = $1", user_id)
        return dict(row) if row is not None else None

    async def register_user_with_otp(
        self,
        *,
        name: str,
        email: str,
        otp_hash: str,
        otp_expires_at: datetime,
    ) -> dict[str, Any]:
        clean_email = email.strip().lower()
        clean_name = name.strip()
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                existing = await conn.fetchrow(
                    "SELECT * FROM users WHERE LOWER(email) = LOWER($1) FOR UPDATE",
                    clean_email,
                )
                if existing is not None and existing.get("verified_at") is not None:
                    raise JobStateConflictError(
                        "An account with this email already exists. Please sign in with OTP or password."
                    )

                if existing is None:
                    user_row = await conn.fetchrow(
                        """
                        INSERT INTO users (name, email)
                        VALUES ($1, $2)
                        RETURNING *
                        """,
                        clean_name,
                        clean_email,
                    )
                else:
                    user_row = await conn.fetchrow(
                        """
                        UPDATE users
                        SET name = $2,
                            updated_at = NOW()
                        WHERE id = $1
                        RETURNING *
                        """,
                        existing["id"],
                        clean_name,
                    )
                await conn.execute(
                    """
                    INSERT INTO email_otps (user_id, otp_hash, expires_at)
                    VALUES ($1, $2, $3)
                    """,
                    user_row["id"],
                    otp_hash,
                    otp_expires_at,
                )
        return dict(user_row)

    async def create_login_otp(
        self,
        *,
        user_id: UUID,
        otp_hash: str,
        otp_expires_at: datetime,
    ) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO email_otps (user_id, otp_hash, expires_at)
                VALUES ($1, $2, $3)
                """,
                user_id,
                otp_hash,
                otp_expires_at,
            )

    async def _verify_latest_otp(
        self,
        conn: asyncpg.Connection,
        *,
        user_id: UUID,
        otp_hash: str,
    ) -> None:
        otp_row = await conn.fetchrow(
            """
            SELECT * FROM email_otps
            WHERE user_id = $1 AND consumed_at IS NULL
            ORDER BY created_at DESC
            LIMIT 1
            FOR UPDATE
            """,
            user_id,
        )
        if otp_row is None:
            raise InvalidOtpError("No active OTP found. Please request a new OTP.")
        if otp_row["expires_at"] < datetime.now(timezone.utc):
            raise InvalidOtpError("OTP has expired. Please request a new OTP.")
        if int(otp_row["attempts"]) >= 5:
            raise InvalidOtpError("Too many invalid OTP attempts. Please request a new OTP.")

        if otp_row["otp_hash"] != otp_hash:
            await conn.execute(
                "UPDATE email_otps SET attempts = attempts + 1 WHERE id = $1",
                otp_row["id"],
            )
            raise InvalidOtpError("Invalid OTP code. Please check your email and try again.")

        await conn.execute(
            "UPDATE email_otps SET consumed_at = NOW() WHERE id = $1",
            otp_row["id"],
        )

    async def verify_login_otp(
        self,
        *,
        email: str,
        otp_hash: str,
    ) -> dict[str, Any]:
        clean_email = email.strip().lower()
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                user_row = await conn.fetchrow(
                    "SELECT * FROM users WHERE LOWER(email) = LOWER($1) FOR UPDATE",
                    clean_email,
                )
                if user_row is None or user_row["verified_at"] is None:
                    raise JobNotFoundError("No verified account found for this email. Please register first.")
                await self._verify_latest_otp(conn, user_id=user_row["id"], otp_hash=otp_hash)
        return dict(user_row)

    async def verify_email_otp(
        self,
        *,
        email: str,
        otp_hash: str,
    ) -> dict[str, Any]:
        clean_email = email.strip().lower()
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                user_row = await conn.fetchrow(
                    "SELECT * FROM users WHERE LOWER(email) = LOWER($1) FOR UPDATE",
                    clean_email,
                )
                if user_row is None:
                    raise InvalidOtpError("No registration found for this email address")

                await self._verify_latest_otp(conn, user_id=user_row["id"], otp_hash=otp_hash)

                updated_user = await conn.fetchrow(
                    """
                    UPDATE users
                    SET verified_at = COALESCE(verified_at, NOW()),
                        updated_at = NOW()
                    WHERE id = $1
                    RETURNING *
                    """,
                    user_row["id"],
                )
        return dict(updated_user)

    async def authenticate_api_key(self, key_hash: str) -> dict[str, Any] | None:
        if self.redis is not None:
            cached = await self.redis.get_cached_api_key(key_hash)
            if cached is not None:
                return {
                    "user_id": UUID(cached["user_id"]),
                    "key_id": UUID(cached["key_id"]),
                    "email": cached["email"],
                    "name": cached["name"],
                    "key_preview": cached["key_preview"],
                    "worker_slots": int(cached.get("worker_slots", 3)),
                    "workers_started_at": cached.get("workers_started_at"),
                }

        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT k.id AS key_id, k.user_id, k.key_preview, k.last_used_at,
                       u.email, u.name, u.worker_slots, u.workers_started_at
                FROM api_keys k
                JOIN users u ON u.id = k.user_id
                WHERE k.key_hash = $1
                  AND k.revoked_at IS NULL
                  AND k.activated_at IS NOT NULL
                """,
                key_hash,
            )
            if row is None:
                return None

            last_used = row["last_used_at"]
            now = datetime.now(timezone.utc)
            if last_used is None or (now - last_used).total_seconds() > 60:
                await conn.execute(
                    "UPDATE api_keys SET last_used_at = NOW() WHERE id = $1",
                    row["key_id"],
                )

        auth_info = {
            "user_id": row["user_id"],
            "key_id": row["key_id"],
            "email": row["email"],
            "name": row["name"],
            "key_preview": row["key_preview"],
            "worker_slots": int(row["worker_slots"]),
            "workers_started_at": row["workers_started_at"],
        }
        if self.redis is not None:
            await self.redis.set_cached_api_key(
                key_hash,
                {
                    "user_id": str(auth_info["user_id"]),
                    "key_id": str(auth_info["key_id"]),
                    "email": auth_info["email"],
                    "name": auth_info["name"],
                    "key_preview": auth_info["key_preview"],
                    "worker_slots": auth_info["worker_slots"],
                    "workers_started_at": (
                        auth_info["workers_started_at"].isoformat()
                        if auth_info["workers_started_at"] is not None
                        else None
                    ),
                },
                ttl_sec=60,
            )
        return auth_info

    async def activate_user_workers(self, user_id: UUID, key_hash: str | None = None) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE users
                SET workers_started_at = COALESCE(workers_started_at, NOW()),
                    updated_at = NOW()
                WHERE id = $1
                RETURNING *
                """,
                user_id,
            )
            if row is None:
                raise JobNotFoundError("User not found")
        if self.redis is not None and key_hash:
            await self.redis.invalidate_cached_api_key(key_hash)
        return dict(row)

    async def create_user_api_key(
        self,
        *,
        user_id: UUID,
        name: str,
        key_hash: str,
        key_preview: str,
    ) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO api_keys (user_id, name, key_hash, key_preview, activated_at)
                VALUES ($1, $2, $3, $4, NOW())
                RETURNING *
                """,
                user_id,
                name.strip(),
                key_hash,
                key_preview,
            )
        return dict(row)

    async def list_user_api_keys(self, user_id: UUID) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, name, key_preview, activated_at, last_used_at, revoked_at, created_at
                FROM api_keys
                WHERE user_id = $1
                ORDER BY created_at DESC
                """,
                user_id,
            )
        return [dict(r) for r in rows]

    async def count_active_user_api_keys(self, user_id: UUID) -> int:
        async with self.pool.acquire() as conn:
            count = await conn.fetchval(
                """
                SELECT COUNT(*)
                FROM api_keys
                WHERE user_id = $1
                  AND revoked_at IS NULL
                  AND activated_at IS NOT NULL
                """,
                user_id,
            )
        return int(count or 0)

    async def revoke_user_api_key(self, *, user_id: UUID, key_id: UUID) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE api_keys
                SET revoked_at = COALESCE(revoked_at, NOW())
                WHERE id = $1 AND user_id = $2
                RETURNING *
                """,
                key_id,
                user_id,
            )
            if row is None:
                raise JobNotFoundError(f"API key {key_id} not found")
        if self.redis is not None:
            await self.redis.invalidate_cached_api_key(row["key_hash"])
        return dict(row)

    async def _attach_relations(self, conn: asyncpg.Connection, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not jobs:
            return []
        job_ids = [j["id"] for j in jobs]
        parent_rows = await conn.fetch(
            "SELECT child_job_id, parent_job_id FROM job_dependencies WHERE child_job_id = ANY($1::uuid[])",
            job_ids,
        )
        child_rows = await conn.fetch(
            "SELECT parent_job_id, child_job_id FROM job_dependencies WHERE parent_job_id = ANY($1::uuid[])",
            job_ids,
        )
        parents_map: dict[UUID, list[UUID]] = {jid: [] for jid in job_ids}
        children_map: dict[UUID, list[UUID]] = {jid: [] for jid in job_ids}
        for row in parent_rows:
            parents_map[row["child_job_id"]].append(row["parent_job_id"])
        for row in child_rows:
            children_map[row["parent_job_id"]].append(row["child_job_id"])

        for job in jobs:
            job["depends_on"] = parents_map.get(job["id"], [])
            job["children"] = children_map.get(job["id"], [])
        return jobs

    async def create_job(
        self,
        req: JobCreateRequest,
        *,
        user_id: UUID | None = None,
    ) -> tuple[dict[str, Any], bool]:
        now = datetime.now(timezone.utc)
        if req.run_at is not None:
            run_at = req.run_at.astimezone(timezone.utc) if req.run_at.tzinfo else req.run_at.replace(tzinfo=timezone.utc)
        elif req.delay_seconds is not None:
            run_at = now + timedelta(seconds=req.delay_seconds)
        else:
            run_at = now

        async with self.pool.acquire() as conn:
            # Fast path check for idempotency_key scoped by tenant
            if req.idempotency_key is not None:
                if user_id is not None:
                    existing = await conn.fetchrow(
                        "SELECT * FROM jobs WHERE user_id = $1 AND idempotency_key = $2",
                        user_id,
                        req.idempotency_key,
                    )
                else:
                    existing = await conn.fetchrow(
                        "SELECT * FROM jobs WHERE user_id IS NULL AND idempotency_key = $1",
                        req.idempotency_key,
                    )
                if existing is not None:
                    job_dict = dict(existing)
                    await self._attach_relations(conn, [job_dict])
                    job_dict["deduplicated"] = True
                    return job_dict, True

            new_id = uuid4()
            try:
                async with conn.transaction():
                    pending_deps = 0
                    if req.depends_on:
                        sorted_deps = sorted(req.depends_on)
                        if user_id is not None:
                            parent_rows = await conn.fetch(
                                """
                                SELECT id, status
                                FROM jobs
                                WHERE id = ANY($1::uuid[]) AND user_id = $2
                                ORDER BY id
                                FOR UPDATE
                                """,
                                sorted_deps,
                                user_id,
                            )
                        else:
                            parent_rows = await conn.fetch(
                                """
                                SELECT id, status
                                FROM jobs
                                WHERE id = ANY($1::uuid[])
                                ORDER BY id
                                FOR UPDATE
                                """,
                                sorted_deps,
                            )
                        found_map = {row["id"]: row["status"] for row in parent_rows}
                        missing = [dep for dep in sorted_deps if dep not in found_map]
                        if missing:
                            raise ParentJobNotFoundError(missing)

                        edge_rows = await conn.fetch(
                            "SELECT parent_job_id, child_job_id FROM job_dependencies"
                        )
                        edges: dict[UUID, list[UUID]] = {}
                        for er in edge_rows:
                            edges.setdefault(er["parent_job_id"], []).append(er["child_job_id"])

                        if detect_cycle_in_graph(edges, new_id, sorted_deps):
                            raise CycleDetectedError("Adding depends_on edges would create a cycle")

                        pending_deps = sum(
                            1 for status in found_map.values() if status != JobStatus.COMPLETED.value
                        )

                    if pending_deps > 0:
                        target_status = validate_transition(JobStatus.PENDING, JobStatus.WAITING_FOR_DEPS)
                    elif run_at > now:
                        target_status = validate_transition(JobStatus.PENDING, JobStatus.SCHEDULED)
                    else:
                        target_status = validate_transition(JobStatus.PENDING, JobStatus.QUEUED)

                    inserted = await conn.fetchrow(
                        """
                        INSERT INTO jobs (
                            id, user_id, job_type, payload, status, priority, idempotency_key,
                            attempts, max_retries, run_at, pending_deps_count, timeout_sec, callback_url
                        )
                        VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7, 0, $8, $9, $10, $11, $12)
                        RETURNING *
                        """,
                        new_id,
                        user_id,
                        req.job_type,
                        req.payload,
                        target_status.value,
                        req.priority,
                        req.idempotency_key,
                        req.max_retries,
                        run_at,
                        pending_deps,
                        req.timeout_sec,
                        req.callback_url,
                    )

                    if req.depends_on:
                        await conn.executemany(
                            """
                            INSERT INTO job_dependencies (parent_job_id, child_job_id)
                            VALUES ($1, $2)
                            ON CONFLICT DO NOTHING
                            """,
                            [(parent_id, new_id) for parent_id in req.depends_on],
                        )

                    job_dict = dict(inserted)
                    await self._attach_relations(conn, [job_dict])
                    job_dict["deduplicated"] = False

            except asyncpg.UniqueViolationError:
                if req.idempotency_key is None:
                    raise
                if user_id is not None:
                    existing = await conn.fetchrow(
                        "SELECT * FROM jobs WHERE user_id = $1 AND idempotency_key = $2",
                        user_id,
                        req.idempotency_key,
                    )
                else:
                    existing = await conn.fetchrow(
                        "SELECT * FROM jobs WHERE user_id IS NULL AND idempotency_key = $1",
                        req.idempotency_key,
                    )
                if existing is None:
                    raise
                job_dict = dict(existing)
                await self._attach_relations(conn, [job_dict])
                job_dict["deduplicated"] = True
                return job_dict, True

        # Post-commit Redis enqueue & telemetry
        uid_str = str(job_dict["user_id"]) if job_dict.get("user_id") else None
        if self.redis is not None:
            if job_dict["status"] == JobStatus.QUEUED.value:
                await self.redis.enqueue_ready(
                    str(job_dict["id"]),
                    int(job_dict["priority"]),
                    int(job_dict["created_seq"]),
                    user_id=uid_str,
                )
            elif job_dict["status"] == JobStatus.SCHEDULED.value:
                await self.redis.enqueue_delayed(str(job_dict["id"]), job_dict["run_at"])

            await self.redis.publish_event(
                "job_state_changed",
                {
                    "job_id": str(job_dict["id"]),
                    "user_id": uid_str,
                    "job_type": job_dict["job_type"],
                    "from_status": JobStatus.PENDING.value,
                    "to_status": job_dict["status"],
                    "priority": job_dict["priority"],
                },
            )

        return job_dict, False

    async def create_dag(
        self,
        req: DagCreateRequest,
        *,
        user_id: UUID | None = None,
    ) -> tuple[dict[str, dict[str, Any]], list[str]]:
        key_to_node = {}
        key_to_uuid: dict[str, UUID] = {}
        for node in req.nodes:
            if node.key in key_to_node:
                raise ValueError(f"Duplicate DAG node key '{node.key}'")
            key_to_node[node.key] = node
            key_to_uuid[node.key] = uuid4()

        for node in req.nodes:
            for dep_key in node.depends_on:
                if dep_key not in key_to_node:
                    raise ParentJobNotFoundError([])  # handled cleanly with key validation message
                if dep_key == node.key:
                    raise CycleDetectedError(f"Self-dependency detected on node '{node.key}'")

        # Build graph edges parent -> child and run topological sort (rejects cycles)
        edges: dict[UUID, list[UUID]] = {uid: [] for uid in key_to_uuid.values()}
        for node in req.nodes:
            child_uid = key_to_uuid[node.key]
            for dep_key in node.depends_on:
                parent_uid = key_to_uuid[dep_key]
                edges[parent_uid].append(child_uid)

        topo_uuids = topological_sort(list(key_to_uuid.values()), edges)
        uuid_to_key = {v: k for k, v in key_to_uuid.items()}
        execution_order = [uuid_to_key[u] for u in topo_uuids]

        now = datetime.now(timezone.utc)
        created_by_key: dict[str, dict[str, Any]] = {}
        post_commit_jobs: list[dict[str, Any]] = []

        async with self.pool.acquire() as conn:
            async with conn.transaction():
                for key in execution_order:
                    node = key_to_node[key]
                    job_uid = key_to_uuid[key]
                    run_at = (
                        now + timedelta(seconds=node.delay_seconds)
                        if node.delay_seconds is not None
                        else now
                    )
                    pending_deps = len(set(node.depends_on))
                    if pending_deps > 0:
                        target_status = validate_transition(JobStatus.PENDING, JobStatus.WAITING_FOR_DEPS)
                    elif run_at > now:
                        target_status = validate_transition(JobStatus.PENDING, JobStatus.SCHEDULED)
                    else:
                        target_status = validate_transition(JobStatus.PENDING, JobStatus.QUEUED)

                    inserted = await conn.fetchrow(
                        """
                        INSERT INTO jobs (
                            id, user_id, job_type, payload, status, priority,
                            attempts, max_retries, run_at, pending_deps_count, timeout_sec
                        )
                        VALUES ($1, $2, $3, $4::jsonb, $5, $6, 0, $7, $8, $9, $10)
                        RETURNING *
                        """,
                        job_uid,
                        user_id,
                        node.job_type,
                        node.payload,
                        target_status.value,
                        node.priority,
                        node.max_retries,
                        run_at,
                        pending_deps,
                        node.timeout_sec,
                    )
                    if node.depends_on:
                        await conn.executemany(
                            """
                            INSERT INTO job_dependencies (parent_job_id, child_job_id)
                            VALUES ($1, $2)
                            ON CONFLICT DO NOTHING
                            """,
                            [(key_to_uuid[dep_key], job_uid) for dep_key in set(node.depends_on)],
                        )
                    job_dict = dict(inserted)
                    job_dict["deduplicated"] = False
                    created_by_key[key] = job_dict
                    post_commit_jobs.append(job_dict)

                await self._attach_relations(conn, post_commit_jobs)

        if self.redis is not None:
            for job_dict in post_commit_jobs:
                uid_str = str(job_dict["user_id"]) if job_dict.get("user_id") else None
                if job_dict["status"] == JobStatus.QUEUED.value:
                    await self.redis.enqueue_ready(
                        str(job_dict["id"]),
                        int(job_dict["priority"]),
                        int(job_dict["created_seq"]),
                        user_id=uid_str,
                    )
                elif job_dict["status"] == JobStatus.SCHEDULED.value:
                    await self.redis.enqueue_delayed(str(job_dict["id"]), job_dict["run_at"])
                await self.redis.publish_event(
                    "job_state_changed",
                    {
                        "job_id": str(job_dict["id"]),
                        "user_id": uid_str,
                        "job_type": job_dict["job_type"],
                        "from_status": JobStatus.PENDING.value,
                        "to_status": job_dict["status"],
                        "priority": job_dict["priority"],
                    },
                )

        return created_by_key, execution_order

    async def get_job(self, job_id: UUID, *, user_id: UUID | None = None) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            if user_id is not None:
                row = await conn.fetchrow("SELECT * FROM jobs WHERE id = $1 AND user_id = $2", job_id, user_id)
            else:
                row = await conn.fetchrow("SELECT * FROM jobs WHERE id = $1", job_id)
            if row is None:
                raise JobNotFoundError(f"Job {job_id} not found")
            job_dict = dict(row)
            await self._attach_relations(conn, [job_dict])
            return job_dict

    async def list_jobs(
        self,
        *,
        status: str | None = None,
        job_type: str | None = None,
        search: str | None = None,
        user_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        conditions: list[str] = []
        params: list[Any] = []

        if user_id is not None:
            params.append(user_id)
            conditions.append(f"user_id = ${len(params)}")
        if status:
            params.append(status)
            conditions.append(f"status = ${len(params)}")
        if job_type:
            params.append(job_type)
            conditions.append(f"job_type = ${len(params)}")
        if search and search.strip():
            params.append(f"%{search.strip()}%")
            idx = len(params)
            conditions.append(
                f"(id::text ILIKE ${idx} OR job_type ILIKE ${idx} OR COALESCE(idempotency_key, '') ILIKE ${idx} OR COALESCE(last_error, '') ILIKE ${idx})"
            )

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        async with self.pool.acquire() as conn:
            total = await conn.fetchval(f"SELECT COUNT(*) FROM jobs {where_clause}", *params)
            query_params = [*params, limit, offset]
            rows = await conn.fetch(
                f"""
                SELECT * FROM jobs
                {where_clause}
                ORDER BY created_at DESC
                LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}
                """,
                *query_params,
            )
            jobs = [dict(r) for r in rows]
            await self._attach_relations(conn, jobs)
            return jobs, int(total or 0)

    async def get_user_running_and_limits(self) -> tuple[dict[str, int], dict[str, int]]:
        async with self.pool.acquire() as conn:
            running_rows = await conn.fetch(
                """
                SELECT user_id, COUNT(*) AS cnt
                FROM jobs
                WHERE status = 'RUNNING' AND user_id IS NOT NULL
                GROUP BY user_id
                """
            )
            limit_rows = await conn.fetch(
                "SELECT id, worker_slots FROM users"
            )
        running_map = {str(r["user_id"]): int(r["cnt"]) for r in running_rows}
        limits_map = {str(r["id"]): int(r["worker_slots"]) for r in limit_rows}
        return running_map, limits_map

    async def requeue_skipped_preferred_job(self, job_id_str: str, popped_user_id: str | None) -> None:
        if self.redis is None:
            return
        try:
            job_uuid = UUID(job_id_str)
        except ValueError:
            return
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT id, user_id, status, priority, created_seq FROM jobs WHERE id = $1",
                job_uuid,
            )
        if row is not None and row["status"] == JobStatus.QUEUED.value:
            uid_str = str(row["user_id"]) if row["user_id"] is not None else popped_user_id
            await self.redis.enqueue_ready(
                str(row["id"]),
                int(row["priority"]),
                int(row["created_seq"]),
                user_id=uid_str,
            )

    async def claim_job(
        self,
        worker_id: str,
        lease_ttl_sec: int,
        preferred_job_id: str | None = None,
    ) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row: asyncpg.Record | None = None
                if preferred_job_id is not None:
                    try:
                        pref_uuid = UUID(preferred_job_id)
                        row = await conn.fetchrow(
                            """
                            SELECT j.* FROM jobs j
                            WHERE j.id = $1
                              AND j.status = 'QUEUED'
                              AND (
                                  j.user_id IS NULL
                                  OR (
                                      SELECT COUNT(*)
                                      FROM jobs r
                                      WHERE r.user_id = j.user_id AND r.status = 'RUNNING'
                                  ) < COALESCE(
                                      (SELECT u.worker_slots FROM users u WHERE u.id = j.user_id),
                                      3
                                  )
                              )
                            FOR UPDATE OF j SKIP LOCKED
                            """,
                            pref_uuid,
                        )
                    except ValueError:
                        row = None

                if row is None:
                    row = await conn.fetchrow(
                        """
                        SELECT j.* FROM jobs j
                        WHERE j.status = 'QUEUED'
                          AND (
                              j.user_id IS NULL
                              OR (
                                  SELECT COUNT(*)
                                  FROM jobs r
                                  WHERE r.user_id = j.user_id AND r.status = 'RUNNING'
                              ) < COALESCE(
                                  (SELECT u.worker_slots FROM users u WHERE u.id = j.user_id),
                                  3
                              )
                          )
                        ORDER BY j.priority DESC, j.created_seq ASC
                        LIMIT 1
                        FOR UPDATE OF j SKIP LOCKED
                        """
                    )

                if row is None:
                    return None

                validate_transition(row["status"], JobStatus.RUNNING)
                updated = await conn.fetchrow(
                    """
                    UPDATE jobs
                    SET status = 'RUNNING',
                        locked_by = $2,
                        locked_at = NOW(),
                        lease_expires_at = NOW() + ($3 * INTERVAL '1 second'),
                        attempts = attempts + 1,
                        started_at = COALESCE(started_at, NOW()),
                        updated_at = NOW()
                    WHERE id = $1
                    RETURNING *
                    """,
                    row["id"],
                    worker_id,
                    lease_ttl_sec,
                )
                job_dict = dict(updated)
                parent_rows = await conn.fetch(
                    """
                    SELECT p.id, p.result
                    FROM jobs p
                    JOIN job_dependencies d ON d.parent_job_id = p.id
                    WHERE d.child_job_id = $1 AND p.result IS NOT NULL
                    """,
                    job_dict["id"],
                )
                job_dict["parent_results"] = {str(pr["id"]): pr["result"] for pr in parent_rows}

        uid_str = str(job_dict["user_id"]) if job_dict.get("user_id") else None
        if self.redis is not None:
            await self.redis.set_job_lease(str(job_dict["id"]), worker_id, lease_ttl_sec)
            await self.redis.publish_event(
                "job_state_changed",
                {
                    "job_id": str(job_dict["id"]),
                    "user_id": uid_str,
                    "job_type": job_dict["job_type"],
                    "from_status": JobStatus.QUEUED.value,
                    "to_status": JobStatus.RUNNING.value,
                    "worker_id": worker_id,
                    "attempt": job_dict["attempts"],
                },
            )
        return job_dict

    async def refresh_job_lease(self, job_id: UUID, worker_id: str, lease_ttl_sec: int) -> bool:
        async with self.pool.acquire() as conn:
            updated_id = await conn.fetchval(
                """
                UPDATE jobs
                SET lease_expires_at = NOW() + ($3 * INTERVAL '1 second'),
                    updated_at = NOW()
                WHERE id = $1 AND status = 'RUNNING' AND locked_by = $2
                RETURNING id
                """,
                job_id,
                worker_id,
                lease_ttl_sec,
            )
        if updated_id is not None and self.redis is not None:
            await self.redis.refresh_job_lease(str(job_id), worker_id, lease_ttl_sec)
            return True
        return updated_id is not None

    async def complete_job(
        self,
        job_id: UUID,
        worker_id: str,
        result: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        unlocked_children: list[dict[str, Any]] = []
        now = datetime.now(timezone.utc)

        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM jobs WHERE id = $1 FOR UPDATE", job_id)
                if row is None or row["status"] != JobStatus.RUNNING.value or row["locked_by"] != worker_id:
                    return None, []

                validate_transition(row["status"], JobStatus.COMPLETED)
                completed_row = await conn.fetchrow(
                    """
                    UPDATE jobs
                    SET status = 'COMPLETED',
                        locked_by = NULL,
                        locked_at = NULL,
                        lease_expires_at = NULL,
                        result = $2::jsonb,
                        completed_at = NOW(),
                        updated_at = NOW()
                    WHERE id = $1
                    RETURNING *
                    """,
                    job_id,
                    result,
                )
                completed_job = dict(completed_row)

                child_rows = await conn.fetch(
                    """
                    SELECT j.*
                    FROM jobs j
                    JOIN job_dependencies d ON d.child_job_id = j.id
                    WHERE d.parent_job_id = $1
                    ORDER BY j.id
                    FOR UPDATE OF j
                    """,
                    job_id,
                )

                for child in child_rows:
                    if child["status"] != JobStatus.WAITING_FOR_DEPS.value:
                        continue
                    new_pending = max(int(child["pending_deps_count"]) - 1, 0)
                    if new_pending == 0:
                        child_run_at = child["run_at"]
                        if child_run_at > now:
                            next_status = validate_transition(JobStatus.WAITING_FOR_DEPS, JobStatus.SCHEDULED)
                        else:
                            next_status = validate_transition(JobStatus.WAITING_FOR_DEPS, JobStatus.QUEUED)

                        updated_child = await conn.fetchrow(
                            """
                            UPDATE jobs
                            SET pending_deps_count = 0,
                                status = $2,
                                updated_at = NOW()
                            WHERE id = $1
                            RETURNING *
                            """,
                            child["id"],
                            next_status.value,
                        )
                        unlocked_children.append(dict(updated_child))
                    else:
                        await conn.execute(
                            """
                            UPDATE jobs
                            SET pending_deps_count = $2,
                                updated_at = NOW()
                            WHERE id = $1
                            """,
                            child["id"],
                            new_pending,
                        )

        if self.redis is not None:
            uid_str = str(completed_job["user_id"]) if completed_job.get("user_id") else None
            await self.redis.clear_job_lease(str(job_id))
            await self.redis.publish_event(
                "job_state_changed",
                {
                    "job_id": str(completed_job["id"]),
                    "user_id": uid_str,
                    "job_type": completed_job["job_type"],
                    "from_status": JobStatus.RUNNING.value,
                    "to_status": JobStatus.COMPLETED.value,
                    "worker_id": worker_id,
                    "attempt": completed_job["attempts"],
                },
            )
            for child in unlocked_children:
                child_uid = str(child["user_id"]) if child.get("user_id") else None
                if child["status"] == JobStatus.QUEUED.value:
                    await self.redis.enqueue_ready(
                        str(child["id"]),
                        int(child["priority"]),
                        int(child["created_seq"]),
                        user_id=child_uid,
                    )
                elif child["status"] == JobStatus.SCHEDULED.value:
                    await self.redis.enqueue_delayed(str(child["id"]), child["run_at"])
                await self.redis.publish_event(
                    "job_state_changed",
                    {
                        "job_id": str(child["id"]),
                        "user_id": child_uid,
                        "job_type": child["job_type"],
                        "from_status": JobStatus.WAITING_FOR_DEPS.value,
                        "to_status": child["status"],
                        "unlocked_by": str(job_id),
                    },
                )

        return completed_job, unlocked_children

    async def fail_job(
        self,
        job_id: UUID,
        worker_id: str,
        error_message: str,
        *,
        base_backoff_sec: float = 1.0,
        max_backoff_sec: float = 60.0,
    ) -> dict[str, Any] | None:
        now = datetime.now(timezone.utc)
        delay_sec = 0.0

        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM jobs WHERE id = $1 FOR UPDATE", job_id)
                if row is None or row["status"] != JobStatus.RUNNING.value or row["locked_by"] != worker_id:
                    return None

                attempts = int(row["attempts"])
                max_retries = int(row["max_retries"])
                retries_used = max(attempts - 1, 0)

                if retries_used < max_retries:
                    validate_transition(row["status"], JobStatus.RETRYING)
                    delay_sec = calculate_backoff_seconds(
                        attempt=retries_used,
                        base_sec=base_backoff_sec,
                        max_sec=max_backoff_sec,
                    )
                    next_run_at = now + timedelta(seconds=delay_sec)
                    updated_row = await conn.fetchrow(
                        """
                        UPDATE jobs
                        SET status = 'RETRYING',
                            run_at = $2,
                            last_error = $3,
                            locked_by = NULL,
                            locked_at = NULL,
                            lease_expires_at = NULL,
                            updated_at = NOW()
                        WHERE id = $1
                        RETURNING *
                        """,
                        job_id,
                        next_run_at,
                        error_message[:4000],
                    )
                else:
                    validate_transition(row["status"], JobStatus.DEAD_LETTER)
                    updated_row = await conn.fetchrow(
                        """
                        UPDATE jobs
                        SET status = 'DEAD_LETTER',
                            last_error = $2,
                            locked_by = NULL,
                            locked_at = NULL,
                            lease_expires_at = NULL,
                            updated_at = NOW()
                        WHERE id = $1
                        RETURNING *
                        """,
                        job_id,
                        error_message[:4000],
                    )
                    await conn.execute(
                        """
                        INSERT INTO dead_letter_jobs (
                            job_id, user_id, job_type, payload, error_message, error_metadata, attempts, failed_at
                        )
                        VALUES ($1, $2, $3, $4::jsonb, $5, $6::jsonb, $7, NOW())
                        ON CONFLICT (job_id) DO UPDATE SET
                            user_id = EXCLUDED.user_id,
                            error_message = EXCLUDED.error_message,
                            error_metadata = EXCLUDED.error_metadata,
                            attempts = EXCLUDED.attempts,
                            failed_at = NOW()
                        """,
                        job_id,
                        row.get("user_id"),
                        row["job_type"],
                        row["payload"],
                        error_message[:4000],
                        {
                            "worker_id": worker_id,
                            "max_retries": max_retries,
                            "attempts": attempts,
                        },
                        attempts,
                    )

                updated_job = dict(updated_row)

        if self.redis is not None:
            uid_str = str(updated_job["user_id"]) if updated_job.get("user_id") else None
            await self.redis.clear_job_lease(str(job_id))
            if updated_job["status"] == JobStatus.RETRYING.value:
                await self.redis.enqueue_delayed(str(job_id), updated_job["run_at"])
            await self.redis.publish_event(
                "job_state_changed",
                {
                    "job_id": str(updated_job["id"]),
                    "user_id": uid_str,
                    "job_type": updated_job["job_type"],
                    "from_status": JobStatus.RUNNING.value,
                    "to_status": updated_job["status"],
                    "worker_id": worker_id,
                    "attempt": updated_job["attempts"],
                    "backoff_sec": round(delay_sec, 3) if updated_job["status"] == JobStatus.RETRYING.value else None,
                    "error": error_message[:500],
                },
            )

        return updated_job

    async def promote_due_jobs(self, limit: int = 200) -> list[dict[str, Any]]:
        if self.redis is not None:
            await self.redis.pop_due_delayed(limit=limit)

        promoted: list[dict[str, Any]] = []
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch(
                    """
                    SELECT * FROM jobs
                    WHERE status IN ('SCHEDULED', 'RETRYING')
                      AND run_at <= NOW()
                    ORDER BY run_at ASC, priority DESC
                    LIMIT $1
                    FOR UPDATE SKIP LOCKED
                    """,
                    limit,
                )
                for row in rows:
                    prev_status = row["status"]
                    validate_transition(prev_status, JobStatus.QUEUED)
                    updated = await conn.fetchrow(
                        """
                        UPDATE jobs
                        SET status = 'QUEUED',
                            updated_at = NOW()
                        WHERE id = $1
                        RETURNING *
                        """,
                        row["id"],
                    )
                    job_dict = dict(updated)
                    job_dict["_prev_status"] = prev_status
                    promoted.append(job_dict)

        if self.redis is not None:
            for job_dict in promoted:
                prev_status = job_dict.pop("_prev_status")
                uid_str = str(job_dict["user_id"]) if job_dict.get("user_id") else None
                await self.redis.enqueue_ready(
                    str(job_dict["id"]),
                    int(job_dict["priority"]),
                    int(job_dict["created_seq"]),
                    user_id=uid_str,
                )
                await self.redis.publish_event(
                    "job_state_changed",
                    {
                        "job_id": str(job_dict["id"]),
                        "user_id": uid_str,
                        "job_type": job_dict["job_type"],
                        "from_status": prev_status,
                        "to_status": JobStatus.QUEUED.value,
                    },
                )
        else:
            for job_dict in promoted:
                job_dict.pop("_prev_status", None)

        return promoted

    async def reclaim_expired_leases(self, lease_ttl_sec: int = 15, limit: int = 100) -> list[dict[str, Any]]:
        reclaimed: list[dict[str, Any]] = []
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch(
                    """
                    SELECT * FROM jobs
                    WHERE status = 'RUNNING'
                      AND lease_expires_at IS NOT NULL
                      AND lease_expires_at < NOW()
                    ORDER BY lease_expires_at ASC
                    LIMIT $1
                    FOR UPDATE SKIP LOCKED
                    """,
                    limit,
                )
                for row in rows:
                    old_worker = row["locked_by"]
                    attempts = int(row["attempts"])
                    max_retries = int(row["max_retries"])
                    retries_used = max(attempts - 1, 0)
                    err_msg = f"Lease expired while locked by worker '{old_worker}'"

                    if retries_used < max_retries:
                        validate_transition(row["status"], JobStatus.QUEUED)
                        updated = await conn.fetchrow(
                            """
                            UPDATE jobs
                            SET status = 'QUEUED',
                                locked_by = NULL,
                                locked_at = NULL,
                                lease_expires_at = NULL,
                                last_error = $2,
                                updated_at = NOW()
                            WHERE id = $1
                            RETURNING *
                            """,
                            row["id"],
                            err_msg,
                        )
                    else:
                        validate_transition(row["status"], JobStatus.DEAD_LETTER)
                        updated = await conn.fetchrow(
                            """
                            UPDATE jobs
                            SET status = 'DEAD_LETTER',
                                locked_by = NULL,
                                locked_at = NULL,
                                lease_expires_at = NULL,
                                last_error = $2,
                                updated_at = NOW()
                            WHERE id = $1
                            RETURNING *
                            """,
                            row["id"],
                            err_msg,
                        )
                        await conn.execute(
                            """
                            INSERT INTO dead_letter_jobs (
                                job_id, user_id, job_type, payload, error_message, error_metadata, attempts, failed_at
                            )
                            VALUES ($1, $2, $3, $4::jsonb, $5, $6::jsonb, $7, NOW())
                            ON CONFLICT (job_id) DO UPDATE SET
                                user_id = EXCLUDED.user_id,
                                error_message = EXCLUDED.error_message,
                                error_metadata = EXCLUDED.error_metadata,
                                attempts = EXCLUDED.attempts,
                                failed_at = NOW()
                            """,
                            row["id"],
                            row.get("user_id"),
                            row["job_type"],
                            row["payload"],
                            err_msg,
                            {"reason": "lease_expired", "last_worker": old_worker, "attempts": attempts},
                            attempts,
                        )

                    job_dict = dict(updated)
                    job_dict["_reclaimed_from"] = old_worker
                    reclaimed.append(job_dict)

                # Mark stale worker heartbeats as DEAD
                await conn.execute(
                    """
                    UPDATE worker_heartbeats
                    SET status = 'DEAD', active_jobs = 0
                    WHERE status <> 'DEAD'
                      AND last_heartbeat_at < NOW() - ($1 * INTERVAL '1 second')
                    """,
                    lease_ttl_sec,
                )

        if self.redis is not None:
            for job_dict in reclaimed:
                old_worker = job_dict.pop("_reclaimed_from")
                uid_str = str(job_dict["user_id"]) if job_dict.get("user_id") else None
                await self.redis.clear_job_lease(str(job_dict["id"]))
                if job_dict["status"] == JobStatus.QUEUED.value:
                    await self.redis.enqueue_ready(
                        str(job_dict["id"]),
                        int(job_dict["priority"]),
                        int(job_dict["created_seq"]),
                        user_id=uid_str,
                    )
                await self.redis.publish_event(
                    "job_lease_reclaimed",
                    {
                        "job_id": str(job_dict["id"]),
                        "user_id": uid_str,
                        "job_type": job_dict["job_type"],
                        "from_worker": old_worker,
                        "to_status": job_dict["status"],
                    },
                )
        else:
            for job_dict in reclaimed:
                job_dict.pop("_reclaimed_from", None)

        return reclaimed

    async def upsert_worker_heartbeat(
        self,
        *,
        worker_id: str,
        status: str,
        concurrency: int,
        active_jobs: int,
        processed_count: int,
        failed_count: int,
        metadata: dict[str, Any] | None = None,
        ttl_sec: int = 15,
    ) -> None:
        meta = metadata or {}
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO worker_heartbeats (
                    worker_id, status, concurrency, active_jobs, processed_count, failed_count,
                    metadata, last_heartbeat_at, started_at
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, NOW(), NOW())
                ON CONFLICT (worker_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    concurrency = EXCLUDED.concurrency,
                    active_jobs = EXCLUDED.active_jobs,
                    processed_count = EXCLUDED.processed_count,
                    failed_count = EXCLUDED.failed_count,
                    metadata = EXCLUDED.metadata,
                    last_heartbeat_at = NOW()
                """,
                worker_id,
                status,
                concurrency,
                active_jobs,
                processed_count,
                failed_count,
                meta,
            )

        if self.redis is not None and status != "DEAD":
            await self.redis.set_worker_heartbeat(
                worker_id,
                {
                    "worker_id": worker_id,
                    "status": status,
                    "concurrency": concurrency,
                    "active_jobs": active_jobs,
                    "processed_count": processed_count,
                    "failed_count": failed_count,
                },
                ttl_sec=ttl_sec,
            )

    async def list_workers(self, *, user_id: UUID | None = None) -> list[dict[str, Any]]:
        alive_redis: set[str] = set()
        if self.redis is not None:
            alive_redis = await self.redis.get_alive_workers()

        async with self.pool.acquire() as conn:
            if user_id is None:
                rows = await conn.fetch(
                    """
                    SELECT * FROM worker_heartbeats
                    ORDER BY last_heartbeat_at DESC
                    """
                )
                workers: list[dict[str, Any]] = []
                for row in rows:
                    w = dict(row)
                    w["is_alive_redis"] = w["worker_id"] in alive_redis
                    workers.append(w)
                return workers

            user_row = await conn.fetchrow("SELECT * FROM users WHERE id = $1", user_id)
            if user_row is None:
                return []
            hb_rows = await conn.fetch(
                "SELECT worker_id, status, last_heartbeat_at, started_at FROM worker_heartbeats WHERE status = 'ACTIVE'"
            )
            running_count = int(
                await conn.fetchval(
                    "SELECT COUNT(*) FROM jobs WHERE user_id = $1 AND status = 'RUNNING'",
                    user_id,
                )
                or 0
            )
            done_count = int(
                await conn.fetchval(
                    "SELECT COUNT(*) FROM jobs WHERE user_id = $1 AND status = 'COMPLETED'",
                    user_id,
                )
                or 0
            )
            fail_count = int(
                await conn.fetchval(
                    "SELECT COUNT(*) FROM jobs WHERE user_id = $1 AND status = 'DEAD_LETTER'",
                    user_id,
                )
                or 0
            )

        pool_alive = len(alive_redis) > 0 or len(hb_rows) > 0
        started_at = user_row["workers_started_at"]
        slots = int(user_row["worker_slots"] or 3)
        now = datetime.now(timezone.utc)
        short_uid = str(user_id).split("-")[0]
        virtual_status = "ACTIVE" if (started_at is not None and pool_alive) else "DRAINING"

        virtual_workers: list[dict[str, Any]] = []
        for idx in range(slots):
            slot_active = 1 if idx < running_count else 0
            slot_done = (done_count // slots) + (1 if idx < (done_count % slots) else 0)
            slot_fail = (fail_count // slots) + (1 if idx < (fail_count % slots) else 0)
            virtual_workers.append(
                {
                    "worker_id": f"relayo-{short_uid}-worker-{idx + 1}",
                    "status": virtual_status,
                    "concurrency": 1,
                    "active_jobs": slot_active,
                    "processed_count": slot_done,
                    "failed_count": slot_fail,
                    "metadata": {
                        "tenant_isolated": True,
                        "slot": idx + 1,
                        "physical_nodes_alive": len(hb_rows),
                    },
                    "last_heartbeat_at": now,
                    "started_at": started_at or user_row["created_at"],
                    "is_alive_redis": started_at is not None and pool_alive,
                }
            )
        return virtual_workers

    async def list_dlq(
        self,
        limit: int = 50,
        offset: int = 0,
        *,
        user_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            if user_id is not None:
                rows = await conn.fetch(
                    """
                    SELECT * FROM dead_letter_jobs
                    WHERE user_id = $1
                    ORDER BY failed_at DESC
                    LIMIT $2 OFFSET $3
                    """,
                    user_id,
                    limit,
                    offset,
                )
            else:
                rows = await conn.fetch(
                    """
                    SELECT * FROM dead_letter_jobs
                    ORDER BY failed_at DESC
                    LIMIT $1 OFFSET $2
                    """,
                    limit,
                    offset,
                )
        return [dict(r) for r in rows]

    async def replay_dlq_job(
        self,
        target_id: UUID,
        *,
        user_id: UUID | None = None,
    ) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                if user_id is not None:
                    dlq_row = await conn.fetchrow(
                        """
                        SELECT * FROM dead_letter_jobs
                        WHERE (id = $1 OR job_id = $1) AND user_id = $2
                        FOR UPDATE
                        """,
                        target_id,
                        user_id,
                    )
                else:
                    dlq_row = await conn.fetchrow(
                        """
                        SELECT * FROM dead_letter_jobs
                        WHERE id = $1 OR job_id = $1
                        FOR UPDATE
                        """,
                        target_id,
                    )
                if dlq_row is None:
                    raise JobNotFoundError(f"Dead-letter entry {target_id} not found")

                job_row = await conn.fetchrow(
                    "SELECT * FROM jobs WHERE id = $1 FOR UPDATE",
                    dlq_row["job_id"],
                )
                if job_row is None:
                    raise JobNotFoundError(f"Job {dlq_row['job_id']} not found")

                if job_row["status"] != JobStatus.DEAD_LETTER.value:
                    raise JobStateConflictError(
                        f"Job {job_row['id']} is in state {job_row['status']}, expected DEAD_LETTER"
                    )

                validate_transition(job_row["status"], JobStatus.QUEUED)

                updated_job = await conn.fetchrow(
                    """
                    UPDATE jobs
                    SET status = 'QUEUED',
                        attempts = 0,
                        last_error = NULL,
                        locked_by = NULL,
                        locked_at = NULL,
                        lease_expires_at = NULL,
                        run_at = NOW(),
                        updated_at = NOW()
                    WHERE id = $1
                    RETURNING *
                    """,
                    job_row["id"],
                )
                await conn.execute(
                    """
                    UPDATE dead_letter_jobs
                    SET replayed_at = NOW(),
                        replay_count = replay_count + 1
                    WHERE id = $1
                    """,
                    dlq_row["id"],
                )
                job_dict = dict(updated_job)
                await self._attach_relations(conn, [job_dict])

        if self.redis is not None:
            uid_str = str(job_dict["user_id"]) if job_dict.get("user_id") else None
            await self.redis.enqueue_ready(
                str(job_dict["id"]),
                int(job_dict["priority"]),
                int(job_dict["created_seq"]),
                user_id=uid_str,
            )
            await self.redis.publish_event(
                "job_state_changed",
                {
                    "job_id": str(job_dict["id"]),
                    "user_id": uid_str,
                    "job_type": job_dict["job_type"],
                    "from_status": JobStatus.DEAD_LETTER.value,
                    "to_status": JobStatus.QUEUED.value,
                    "replayed": True,
                },
            )

        return job_dict

    async def get_metrics_snapshot(self, *, user_id: UUID | None = None) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            if user_id is not None:
                status_rows = await conn.fetch(
                    "SELECT status, COUNT(*) AS cnt FROM jobs WHERE user_id = $1 GROUP BY status",
                    user_id,
                )
                completed_last_min = await conn.fetchval(
                    "SELECT COUNT(*) FROM jobs WHERE user_id = $1 AND status = 'COMPLETED' AND completed_at >= NOW() - INTERVAL '60 seconds'",
                    user_id,
                )
                completed_last_5s = await conn.fetchval(
                    "SELECT COUNT(*) FROM jobs WHERE user_id = $1 AND status = 'COMPLETED' AND completed_at >= NOW() - INTERVAL '5 seconds'",
                    user_id,
                )
                dlq_count = await conn.fetchval(
                    "SELECT COUNT(*) FROM jobs WHERE user_id = $1 AND status = 'DEAD_LETTER'",
                    user_id,
                )
                user_row = await conn.fetchrow(
                    "SELECT worker_slots, workers_started_at FROM users WHERE id = $1",
                    user_id,
                )
                active_phys = await conn.fetchval(
                    "SELECT COUNT(*) FROM worker_heartbeats WHERE status = 'ACTIVE'"
                )
            else:
                status_rows = await conn.fetch(
                    "SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status"
                )
                worker_rows = await conn.fetch(
                    "SELECT status, COUNT(*) AS cnt, COALESCE(SUM(active_jobs), 0) AS active_jobs FROM worker_heartbeats GROUP BY status"
                )
                completed_last_min = await conn.fetchval(
                    "SELECT COUNT(*) FROM jobs WHERE status = 'COMPLETED' AND completed_at >= NOW() - INTERVAL '60 seconds'"
                )
                completed_last_5s = await conn.fetchval(
                    "SELECT COUNT(*) FROM jobs WHERE status = 'COMPLETED' AND completed_at >= NOW() - INTERVAL '5 seconds'"
                )
                dlq_count = await conn.fetchval(
                    "SELECT COUNT(*) FROM jobs WHERE status = 'DEAD_LETTER'"
                )

        counts = {s.value: 0 for s in JobStatus}
        for r in status_rows:
            counts[r["status"]] = int(r["cnt"])

        if user_id is not None:
            slots = int(user_row["worker_slots"]) if user_row else 3
            started = user_row and user_row["workers_started_at"] is not None
            pool_ok = int(active_phys or 0) > 0
            worker_summary = {
                "ACTIVE": slots if (started and pool_ok) else 0,
                "DRAINING": slots if (not started or not pool_ok) else 0,
                "DEAD": 0,
                "active_jobs": counts["RUNNING"],
            }
        else:
            worker_summary = {"ACTIVE": 0, "DRAINING": 0, "DEAD": 0, "active_jobs": 0}
            for r in worker_rows:
                worker_summary[r["status"]] = int(r["cnt"])
                worker_summary["active_jobs"] += int(r["active_jobs"] or 0)

        redis_depths = {"ready": 0, "delayed": 0}
        if self.redis is not None:
            redis_depths = await self.redis.queue_depths(
                user_id=str(user_id) if user_id is not None else None
            )
        if user_id is not None:
            # DELAYED_QUEUE_KEY in Redis is shared across tenants; derive tenant delayed count from DB.
            redis_depths["delayed"] = counts["SCHEDULED"] + counts["RETRYING"]

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status_counts": counts,
            "queue_depth": counts["QUEUED"],
            "redis_queue_depths": redis_depths,
            "workers": worker_summary,
            "throughput_per_sec": round(float(completed_last_5s or 0) / 5.0, 2),
            "completed_last_60s": int(completed_last_min or 0),
            "dlq_count": int(dlq_count or 0),
        }

    async def cancel_job(self, job_id: UUID, *, user_id: UUID | None = None) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                if user_id is not None:
                    row = await conn.fetchrow(
                        "SELECT * FROM jobs WHERE id = $1 AND user_id = $2 FOR UPDATE",
                        job_id,
                        user_id,
                    )
                else:
                    row = await conn.fetchrow("SELECT * FROM jobs WHERE id = $1 FOR UPDATE", job_id)
                if row is None:
                    raise JobNotFoundError(f"Job {job_id} not found")
                prev_status = row["status"]
                if prev_status in (JobStatus.RUNNING.value, JobStatus.COMPLETED.value, JobStatus.CANCELLED.value):
                    raise JobStateConflictError(f"Cannot cancel job in state '{prev_status}'")
                validate_transition(prev_status, JobStatus.CANCELLED)
                updated = await conn.fetchrow(
                    """
                    UPDATE jobs
                    SET status = 'CANCELLED',
                        locked_by = NULL,
                        locked_at = NULL,
                        lease_expires_at = NULL,
                        updated_at = NOW()
                    WHERE id = $1
                    RETURNING *
                    """,
                    job_id,
                )
                job_dict = dict(updated)
                await self._attach_relations(conn, [job_dict])

        uid_str = str(job_dict["user_id"]) if job_dict.get("user_id") else None
        if self.redis is not None:
            await self.redis.remove_ready(str(job_id), user_id=uid_str)
            await self.redis.remove_delayed(str(job_id))
            await self.redis.publish_event(
                "job_state_changed",
                {
                    "job_id": str(job_id),
                    "user_id": uid_str,
                    "job_type": job_dict["job_type"],
                    "from_status": prev_status,
                    "to_status": JobStatus.CANCELLED.value,
                },
            )
        return job_dict

    async def create_schedule(
        self,
        req: ScheduleCreateRequest,
        *,
        user_id: UUID | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        if req.cron_expr:
            next_run = next_cron_run(req.cron_expr, after=now)
        else:
            next_run = now + timedelta(seconds=req.interval_seconds or 60)

        async with self.pool.acquire() as conn:
            try:
                row = await conn.fetchrow(
                    """
                    INSERT INTO recurring_schedules (
                        user_id, name, cron_expr, interval_seconds, job_type, payload,
                        priority, max_retries, timeout_sec, callback_url, enabled, next_run_at
                    )
                    VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8, $9, $10, $11, $12)
                    RETURNING *
                    """,
                    user_id,
                    req.name,
                    req.cron_expr,
                    req.interval_seconds,
                    req.job_type,
                    req.payload,
                    req.priority,
                    req.max_retries,
                    req.timeout_sec,
                    req.callback_url,
                    req.enabled,
                    next_run,
                )
            except asyncpg.UniqueViolationError as exc:
                raise JobStateConflictError(f"Schedule with name '{req.name}' already exists") from exc
        return dict(row)

    async def list_schedules(self, *, user_id: UUID | None = None) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            if user_id is not None:
                rows = await conn.fetch(
                    "SELECT * FROM recurring_schedules WHERE user_id = $1 ORDER BY created_at DESC",
                    user_id,
                )
            else:
                rows = await conn.fetch("SELECT * FROM recurring_schedules ORDER BY created_at DESC")
        return [dict(r) for r in rows]

    async def toggle_schedule(
        self,
        schedule_id: UUID,
        *,
        user_id: UUID | None = None,
    ) -> dict[str, Any]:
        async with self.pool.acquire() as conn:
            if user_id is not None:
                row = await conn.fetchrow(
                    """
                    UPDATE recurring_schedules
                    SET enabled = NOT enabled,
                        updated_at = NOW()
                    WHERE id = $1 AND user_id = $2
                    RETURNING *
                    """,
                    schedule_id,
                    user_id,
                )
            else:
                row = await conn.fetchrow(
                    """
                    UPDATE recurring_schedules
                    SET enabled = NOT enabled,
                        updated_at = NOW()
                    WHERE id = $1
                    RETURNING *
                    """,
                    schedule_id,
                )
            if row is None:
                raise JobNotFoundError(f"Schedule {schedule_id} not found")
        return dict(row)

    async def delete_schedule(self, schedule_id: UUID, *, user_id: UUID | None = None) -> None:
        async with self.pool.acquire() as conn:
            if user_id is not None:
                deleted = await conn.fetchval(
                    "DELETE FROM recurring_schedules WHERE id = $1 AND user_id = $2 RETURNING id",
                    schedule_id,
                    user_id,
                )
            else:
                deleted = await conn.fetchval(
                    "DELETE FROM recurring_schedules WHERE id = $1 RETURNING id",
                    schedule_id,
                )
            if deleted is None:
                raise JobNotFoundError(f"Schedule {schedule_id} not found")

    async def user_owns_report(self, *, user_id: UUID, filename: str) -> bool:
        async with self.pool.acquire() as conn:
            found = await conn.fetchval(
                """
                SELECT 1
                FROM jobs
                WHERE user_id = $1
                  AND job_type = 'generate_report'
                  AND status = 'COMPLETED'
                  AND result->>'filename' = $2
                LIMIT 1
                """,
                user_id,
                filename,
            )
        return found is not None

    async def delete_dlq_entry(self, target_id: UUID, *, user_id: UUID | None = None) -> None:
        async with self.pool.acquire() as conn:
            if user_id is not None:
                deleted = await conn.fetchval(
                    "DELETE FROM dead_letter_jobs WHERE (id = $1 OR job_id = $1) AND user_id = $2 RETURNING id",
                    target_id,
                    user_id,
                )
            else:
                deleted = await conn.fetchval(
                    "DELETE FROM dead_letter_jobs WHERE id = $1 OR job_id = $1 RETURNING id",
                    target_id,
                )
            if deleted is None:
                raise JobNotFoundError(f"Dead-letter entry {target_id} not found")

    async def prune_old_jobs(self, retention_days: int) -> int:
        if retention_days <= 0:
            return 0
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                DELETE FROM jobs
                WHERE status IN ('COMPLETED', 'CANCELLED')
                  AND updated_at < NOW() - ($1 * INTERVAL '1 day')
                RETURNING id
                """,
                retention_days,
            )
            return len(rows)

    async def trigger_due_schedules(self, limit: int = 50) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc)
        spawned: list[dict[str, Any]] = []

        async with self.pool.acquire() as conn:
            async with conn.transaction():
                due_rows = await conn.fetch(
                    """
                    SELECT * FROM recurring_schedules
                    WHERE enabled = TRUE AND next_run_at <= $1
                    ORDER BY next_run_at ASC
                    LIMIT $2
                    FOR UPDATE SKIP LOCKED
                    """,
                    now,
                    limit,
                )
                for sched in due_rows:
                    slot_ts = int(sched["next_run_at"].timestamp())
                    idem_key = f"sched:{sched['id']}:{slot_ts}"
                    job_row = await conn.fetchrow(
                        """
                        INSERT INTO jobs (
                            user_id, job_type, payload, status, priority, idempotency_key,
                            attempts, max_retries, run_at, timeout_sec, callback_url
                        )
                        VALUES ($1, $2, $3::jsonb, 'QUEUED', $4, $5, 0, $6, $7, $8, $9)
                        ON CONFLICT DO NOTHING
                        RETURNING *
                        """,
                        sched.get("user_id"),
                        sched["job_type"],
                        sched["payload"],
                        sched["priority"],
                        idem_key,
                        sched["max_retries"],
                        now,
                        sched["timeout_sec"],
                        sched["callback_url"],
                    )

                    if sched["cron_expr"]:
                        next_run = next_cron_run(sched["cron_expr"], after=now)
                    else:
                        next_run = now + timedelta(seconds=int(sched["interval_seconds"]))

                    await conn.execute(
                        """
                        UPDATE recurring_schedules
                        SET last_run_at = $2,
                            next_run_at = $3,
                            updated_at = NOW()
                        WHERE id = $1
                        """,
                        sched["id"],
                        now,
                        next_run,
                    )
                    if job_row is not None:
                        spawned.append(dict(job_row))

        if self.redis is not None:
            for job_dict in spawned:
                uid_str = str(job_dict["user_id"]) if job_dict.get("user_id") else None
                await self.redis.enqueue_ready(
                    str(job_dict["id"]),
                    int(job_dict["priority"]),
                    int(job_dict["created_seq"]),
                    user_id=uid_str,
                )
                await self.redis.publish_event(
                    "job_state_changed",
                    {
                        "job_id": str(job_dict["id"]),
                        "user_id": uid_str,
                        "job_type": job_dict["job_type"],
                        "from_status": JobStatus.PENDING.value,
                        "to_status": JobStatus.QUEUED.value,
                        "scheduled": True,
                    },
                )
        return spawned
