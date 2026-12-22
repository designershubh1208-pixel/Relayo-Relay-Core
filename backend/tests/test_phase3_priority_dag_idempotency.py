from __future__ import annotations

import asyncio
import logging
from uuid import UUID, uuid4

import httpx
import pytest

from backend.internal.models import JobCreateRequest
from backend.internal.state_machine import JobStatus
from backend.internal.worker_service import WorkerService


@pytest.mark.asyncio
async def test_priority_queue_and_fifo_tie_breaking(infra) -> None:
    _pool, redis_queue, repo = infra

    low1, _ = await repo.create_job(JobCreateRequest(job_type="pipeline_step", payload={"label": "low-1"}, priority=1))
    low2, _ = await repo.create_job(JobCreateRequest(job_type="pipeline_step", payload={"label": "low-2"}, priority=1))
    med1, _ = await repo.create_job(JobCreateRequest(job_type="pipeline_step", payload={"label": "med-1"}, priority=10))
    high1, _ = await repo.create_job(JobCreateRequest(job_type="pipeline_step", payload={"label": "high-1"}, priority=50))
    high2, _ = await repo.create_job(JobCreateRequest(job_type="pipeline_step", payload={"label": "high-2"}, priority=50))

    order: list[str] = []
    for _ in range(5):
        popped = await redis_queue.pop_ready(count=1)
        assert len(popped) == 1
        job = await repo.claim_job("priority-worker", lease_ttl_sec=15, preferred_job_id=popped[0])
        assert job is not None
        order.append(job["payload"]["label"])

    assert order == ["high-1", "high-2", "med-1", "low-1", "low-2"]


@pytest.mark.asyncio
async def test_delayed_scheduling_promotion(infra, test_settings) -> None:
    _pool, redis_queue, repo = infra

    delayed, _ = await repo.create_job(
        JobCreateRequest(
            job_type="generate_report",
            payload={"report_name": "delayed_q1", "records": [{"q": 1, "total": 100}]},
            delay_seconds=0.4,
        )
    )
    assert delayed["status"] == JobStatus.SCHEDULED.value

    # Should not be claimed before run_at
    assert await repo.claim_job("early-worker", lease_ttl_sec=15) is None
    assert await repo.promote_due_jobs() == []

    await asyncio.sleep(0.5)
    promoted = await repo.promote_due_jobs()
    assert len(promoted) == 1
    assert promoted[0]["id"] == delayed["id"]
    assert promoted[0]["status"] == JobStatus.QUEUED.value

    worker = WorkerService(
        repo=repo,
        redis_queue=redis_queue,
        settings=test_settings,
        logger=logging.getLogger("delayed-worker"),
    )
    assert await worker.process_one_tick() is True
    await asyncio.gather(*list(worker._active_jobs.values()))
    assert (await repo.get_job(delayed["id"]))["status"] == JobStatus.COMPLETED.value


@pytest.mark.asyncio
async def test_idempotency_deduplication_sequential_and_concurrent(api_app, infra) -> None:
    pool, _redis, _repo = infra
    transport = httpx.ASGITransport(app=api_app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "job_type": "send_webhook",
            "payload": {"url": "https://example.com/hook"},
            "idempotency_key": "order-created-9981",
        }
        r1 = await client.post("/api/v1/jobs", json=payload)
        assert r1.status_code == 202
        assert r1.json()["deduplicated"] is False
        job_id = r1.json()["id"]

        r2 = await client.post("/api/v1/jobs", json=payload)
        assert r2.status_code == 200
        assert r2.json()["deduplicated"] is True
        assert r2.json()["id"] == job_id

        # Concurrent race with a fresh idempotency key
        race_payload = {
            "job_type": "send_webhook",
            "payload": {"url": "https://example.com/race"},
            "idempotency_key": "concurrent-race-key-1",
        }
        responses = await asyncio.gather(*(client.post("/api/v1/jobs", json=race_payload) for _ in range(8)))
        ids = {resp.json()["id"] for resp in responses}
        statuses = [resp.status_code for resp in responses]
        assert len(ids) == 1
        assert statuses.count(202) == 1
        assert statuses.count(200) == 7

    async with pool.acquire() as conn:
        count = await conn.fetchval(
            "SELECT COUNT(*) FROM jobs WHERE idempotency_key = 'concurrent-race-key-1'"
        )
    assert count == 1


@pytest.mark.asyncio
async def test_dag_execution_order_and_cycle_rejection(api_app, infra, test_settings) -> None:
    pool, redis_queue, repo = infra
    transport = httpx.ASGITransport(app=api_app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Missing parent -> 404
        missing_resp = await client.post(
            "/api/v1/jobs",
            json={"job_type": "pipeline_step", "depends_on": [str(uuid4())]},
        )
        assert missing_resp.status_code == 404
        assert missing_resp.json()["error"]["code"] == "PARENT_JOB_NOT_FOUND"

        # Diamond DAG: A -> B, A -> C, (B, C) -> D
        a = (await client.post("/api/v1/jobs", json={"job_type": "pipeline_step", "payload": {"step_name": "A", "delay_ms": 5}})).json()
        b = (await client.post("/api/v1/jobs", json={"job_type": "pipeline_step", "payload": {"step_name": "B", "delay_ms": 5}, "depends_on": [a["id"]]})).json()
        c = (await client.post("/api/v1/jobs", json={"job_type": "pipeline_step", "payload": {"step_name": "C", "delay_ms": 5}, "depends_on": [a["id"]]})).json()
        d = (await client.post("/api/v1/jobs", json={"job_type": "pipeline_step", "payload": {"step_name": "D", "delay_ms": 5}, "depends_on": [b["id"], c["id"]]})).json()

        assert a["status"] == JobStatus.QUEUED.value
        assert b["status"] == JobStatus.WAITING_FOR_DEPS.value
        assert c["status"] == JobStatus.WAITING_FOR_DEPS.value
        assert d["status"] == JobStatus.WAITING_FOR_DEPS.value
        assert d["pending_deps_count"] == 2

        worker = WorkerService(
            repo=repo,
            redis_queue=redis_queue,
            settings=test_settings,
            logger=logging.getLogger("dag-worker"),
        )

        # Step 1: Run A -> unlocks B and C, while D stays WAITING_FOR_DEPS
        assert await worker.process_one_tick() is True
        await asyncio.gather(*list(worker._active_jobs.values()))
        assert (await repo.get_job(UUID(a["id"])))["status"] == JobStatus.COMPLETED.value
        assert (await repo.get_job(UUID(b["id"])))["status"] == JobStatus.QUEUED.value
        assert (await repo.get_job(UUID(c["id"])))["status"] == JobStatus.QUEUED.value
        assert (await repo.get_job(UUID(d["id"])))["status"] == JobStatus.WAITING_FOR_DEPS.value

        # Step 2: Run one of B or C -> D still WAITING_FOR_DEPS (pending_deps_count == 1)
        assert await worker.process_one_tick() is True
        await asyncio.gather(*list(worker._active_jobs.values()))
        d_mid = await repo.get_job(UUID(d["id"]))
        assert d_mid["status"] == JobStatus.WAITING_FOR_DEPS.value
        assert d_mid["pending_deps_count"] == 1

        # Step 3: Run the other of B or C -> D becomes QUEUED!
        assert await worker.process_one_tick() is True
        await asyncio.gather(*list(worker._active_jobs.values()))
        d_ready = await repo.get_job(UUID(d["id"]))
        assert d_ready["status"] == JobStatus.QUEUED.value
        assert d_ready["pending_deps_count"] == 0

        # Step 4: Run D -> COMPLETED
        assert await worker.process_one_tick() is True
        await asyncio.gather(*list(worker._active_jobs.values()))
        d_done = await repo.get_job(UUID(d["id"]))
        assert d_done["status"] == JobStatus.COMPLETED.value

        # Verify timestamps preserve DAG order
        a_done = await repo.get_job(UUID(a["id"]))
        b_done = await repo.get_job(UUID(b["id"]))
        c_done = await repo.get_job(UUID(c["id"]))
        assert a_done["completed_at"] <= b_done["started_at"]
        assert a_done["completed_at"] <= c_done["started_at"]
        assert b_done["completed_at"] <= d_done["started_at"]
        assert c_done["completed_at"] <= d_done["started_at"]

        # Cycle rejection via POST /api/v1/dags -> 400 CYCLE_DETECTED
        cycle_resp = await client.post(
            "/api/v1/dags",
            json={
                "nodes": [
                    {"key": "n1", "job_type": "pipeline_step", "depends_on": ["n3"]},
                    {"key": "n2", "job_type": "pipeline_step", "depends_on": ["n1"]},
                    {"key": "n3", "job_type": "pipeline_step", "depends_on": ["n2"]},
                ]
            },
        )
        assert cycle_resp.status_code == 400
        assert cycle_resp.json()["error"]["code"] == "CYCLE_DETECTED"

        # Valid DAG via POST /api/v1/dags -> 202
        dag_resp = await client.post(
            "/api/v1/dags",
            json={
                "nodes": [
                    {"key": "extract", "job_type": "pipeline_step", "payload": {"step_name": "extract"}},
                    {"key": "transform", "job_type": "pipeline_step", "payload": {"step_name": "transform"}, "depends_on": ["extract"]},
                    {"key": "load", "job_type": "pipeline_step", "payload": {"step_name": "load"}, "depends_on": ["transform"]},
                ]
            },
        )
        assert dag_resp.status_code == 202
        dag_body = dag_resp.json()
        assert dag_body["execution_order"] == ["extract", "transform", "load"]
        assert dag_body["nodes"]["extract"]["status"] == JobStatus.QUEUED.value
        assert dag_body["nodes"]["transform"]["status"] == JobStatus.WAITING_FOR_DEPS.value
        assert dag_body["nodes"]["load"]["status"] == JobStatus.WAITING_FOR_DEPS.value
