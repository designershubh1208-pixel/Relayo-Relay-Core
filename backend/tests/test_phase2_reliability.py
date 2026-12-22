from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
import pytest

from backend.internal.models import JobCreateRequest
from backend.internal.state_machine import JobStatus
from backend.internal.worker_service import WorkerService


@pytest.mark.asyncio
async def test_concurrent_claiming_zero_duplicates(infra) -> None:
    pool, redis_queue, repo = infra

    total_jobs = 40
    created_ids: list[UUID] = []
    for i in range(total_jobs):
        job, _ = await repo.create_job(
            JobCreateRequest(
                job_type="pipeline_step",
                payload={"step_name": f"step-{i}", "delay_ms": 5},
                priority=5,
            )
        )
        created_ids.append(job["id"])

    claimed_by_workers: list[tuple[str, UUID]] = []
    lock = asyncio.Lock()

    async def worker_race(worker_name: str) -> None:
        while True:
            popped = await redis_queue.pop_ready(count=1)
            pref = popped[0] if popped else None
            job = await repo.claim_job(worker_id=worker_name, lease_ttl_sec=15, preferred_job_id=pref)
            if job is None:
                return
            async with lock:
                claimed_by_workers.append((worker_name, job["id"]))

    await asyncio.gather(*(worker_race(f"race-worker-{w}") for w in range(6)))

    claimed_ids = [jid for _w, jid in claimed_by_workers]
    assert len(claimed_ids) == total_jobs
    assert len(set(claimed_ids)) == total_jobs
    assert set(claimed_ids) == set(created_ids)


@pytest.mark.asyncio
async def test_lease_reaper_recovers_crashed_worker_job(infra, test_settings) -> None:
    pool, redis_queue, repo = infra

    job, _ = await repo.create_job(
        JobCreateRequest(
            job_type="sleep_heartbeat_test",
            payload={"sleep_seconds": 0.05},
            max_retries=2,
        )
    )
    job_id = job["id"]

    # Worker A claims the job and records a heartbeat, then "crashes" (stops renewing)
    claimed = await repo.claim_job(worker_id="crashed-worker", lease_ttl_sec=1)
    assert claimed is not None
    await repo.upsert_worker_heartbeat(
        worker_id="crashed-worker",
        status="ACTIVE",
        concurrency=2,
        active_jobs=1,
        processed_count=0,
        failed_count=0,
        ttl_sec=1,
    )

    # Force lease & heartbeat timestamps into the past to simulate crash without slow wall-clock sleep
    past = datetime.now(timezone.utc) - timedelta(seconds=30)
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE jobs SET lease_expires_at = $2 WHERE id = $1",
            job_id,
            past,
        )
        await conn.execute(
            "UPDATE worker_heartbeats SET last_heartbeat_at = $1 WHERE worker_id = 'crashed-worker'",
            past,
        )

    reclaimed = await repo.reclaim_expired_leases(lease_ttl_sec=15)
    assert len(reclaimed) == 1
    assert reclaimed[0]["id"] == job_id
    assert reclaimed[0]["status"] == JobStatus.QUEUED.value

    # Verify crashed worker marked DEAD
    workers = await repo.list_workers()
    crashed = [w for w in workers if w["worker_id"] == "crashed-worker"][0]
    assert crashed["status"] == "DEAD"

    # Healthy Worker B picks up the reclaimed job and completes it
    worker_b = WorkerService(
        repo=repo,
        redis_queue=redis_queue,
        settings=test_settings,
        logger=logging.getLogger("worker-b"),
    )
    assert await worker_b.process_one_tick() is True
    await asyncio.gather(*list(worker_b._active_jobs.values()))

    final_job = await repo.get_job(job_id)
    assert final_job["status"] == JobStatus.COMPLETED.value
    assert final_job["attempts"] == 2


@pytest.mark.asyncio
async def test_flaky_api_call_retries_and_succeeds(infra, test_settings) -> None:
    _pool, redis_queue, repo = infra

    job, _ = await repo.create_job(
        JobCreateRequest(
            job_type="flaky_api_call",
            payload={"fail_times": 2, "delay_ms": 2},
            max_retries=3,
        )
    )
    job_id = job["id"]

    worker = WorkerService(
        repo=repo,
        redis_queue=redis_queue,
        settings=test_settings,
        logger=logging.getLogger("flaky-worker"),
    )

    # Attempt 1 -> fails -> RETRYING
    assert await worker.process_one_tick() is True
    await asyncio.gather(*list(worker._active_jobs.values()))
    j1 = await repo.get_job(job_id)
    assert j1["status"] == JobStatus.RETRYING.value
    assert j1["attempts"] == 1

    # Wait for short test backoff (base_backoff_sec=0.05) and promote
    await asyncio.sleep(0.15)
    await repo.promote_due_jobs()

    # Attempt 2 -> fails -> RETRYING
    assert await worker.process_one_tick() is True
    await asyncio.gather(*list(worker._active_jobs.values()))
    j2 = await repo.get_job(job_id)
    assert j2["status"] == JobStatus.RETRYING.value
    assert j2["attempts"] == 2

    await asyncio.sleep(0.25)
    await repo.promote_due_jobs()

    # Attempt 3 -> succeeds -> COMPLETED
    assert await worker.process_one_tick() is True
    await asyncio.gather(*list(worker._active_jobs.values()))
    j3 = await repo.get_job(job_id)
    assert j3["status"] == JobStatus.COMPLETED.value
    assert j3["attempts"] == 3
    assert j3["result"]["succeeded_on_attempt"] == 3


@pytest.mark.asyncio
async def test_poison_pill_dlq_and_replay(api_app, infra, test_settings) -> None:
    _pool, redis_queue, repo = infra
    transport = httpx.ASGITransport(app=api_app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/jobs",
            json={
                "job_type": "poison_pill_job",
                "payload": {"reason": "corrupt schema", "delay_ms": 1},
                "max_retries": 1,
            },
        )
        assert resp.status_code == 202
        job_id = UUID(resp.json()["id"])

        worker = WorkerService(
            repo=repo,
            redis_queue=redis_queue,
            settings=test_settings,
            logger=logging.getLogger("dlq-worker"),
        )

        # Attempt 1 -> RETRYING
        await worker.process_one_tick()
        await asyncio.gather(*list(worker._active_jobs.values()))
        assert (await repo.get_job(job_id))["status"] == JobStatus.RETRYING.value

        await asyncio.sleep(0.15)
        await repo.promote_due_jobs()

        # Attempt 2 -> exhausts max_retries=1 -> DEAD_LETTER
        await worker.process_one_tick()
        await asyncio.gather(*list(worker._active_jobs.values()))
        dead_job = await repo.get_job(job_id)
        assert dead_job["status"] == JobStatus.DEAD_LETTER.value

        dlq_resp = await client.get("/api/v1/dlq")
        assert dlq_resp.status_code == 200
        dlq_items = dlq_resp.json()
        assert len(dlq_items) == 1
        assert dlq_items[0]["job_id"] == str(job_id)
        assert "corrupt schema" in dlq_items[0]["error_message"]

        # Replay via API
        replay_resp = await client.post(f"/api/v1/dlq/{dlq_items[0]['id']}/replay")
        assert replay_resp.status_code == 200
        replayed = replay_resp.json()
        assert replayed["status"] == JobStatus.QUEUED.value
        assert replayed["attempts"] == 0

        dlq_after = (await client.get("/api/v1/dlq")).json()
        assert dlq_after[0]["replay_count"] == 1


@pytest.mark.asyncio
async def test_live_worker_heartbeat_renews_lease_and_prevents_reclamation(infra, test_settings) -> None:
    _pool, redis_queue, repo = infra

    test_settings.lease_ttl_sec = 2
    test_settings.heartbeat_interval_sec = 1

    job, _ = await repo.create_job(
        JobCreateRequest(
            job_type="sleep_heartbeat_test",
            payload={"sleep_seconds": 2.4},
            max_retries=1,
        )
    )
    job_id = job["id"]

    worker = WorkerService(
        repo=repo,
        redis_queue=redis_queue,
        settings=test_settings,
        logger=logging.getLogger("hb-worker"),
    )

    hb_task = asyncio.create_task(worker._heartbeat_loop())
    try:
        assert await worker.process_one_tick() is True
        # Midway through 2.4s sleep (at ~1.2s), heartbeat should have renewed the 2s lease
        await asyncio.sleep(1.3)
        reclaimed = await repo.reclaim_expired_leases(lease_ttl_sec=2)
        assert reclaimed == []

        # Wait for job completion
        await asyncio.gather(*list(worker._active_jobs.values()))
        done = await repo.get_job(job_id)
        assert done["status"] == JobStatus.COMPLETED.value
        assert done["attempts"] == 1
    finally:
        worker.request_stop()
        hb_task.cancel()
        await asyncio.gather(hb_task, return_exceptions=True)
