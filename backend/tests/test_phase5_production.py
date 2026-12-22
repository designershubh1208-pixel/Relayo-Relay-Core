from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
import pytest

from backend.app.config import get_settings
from backend.internal.cron_utils import next_cron_run, validate_cron_expression
from backend.internal.models import JobCreateRequest, ScheduleCreateRequest
from backend.internal.state_machine import JobStatus
from backend.internal.worker_service import WorkerService


def test_cron_parser_and_next_run() -> None:
    validate_cron_expression("*/5 * * * *")
    ref = datetime(2026, 12, 19, 10, 2, 30, tzinfo=timezone.utc)
    nxt = next_cron_run("*/5 * * * *", after=ref)
    assert nxt == datetime(2026, 12, 19, 10, 5, 0, tzinfo=timezone.utc)

    with pytest.raises(ValueError):
        validate_cron_expression("invalid cron")


@pytest.mark.asyncio
async def test_real_report_generation_and_download(api_app, infra, test_settings, tmp_path) -> None:
    _pool, redis_queue, repo = infra
    settings = get_settings()
    orig_dir = settings.reports_dir
    settings.reports_dir = str(tmp_path)

    try:
        transport = httpx.ASGITransport(app=api_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/jobs",
                json={
                    "job_type": "generate_report",
                    "payload": {
                        "report_name": "sales_export",
                        "format": "csv",
                        "records": [
                            {"order_id": "A1", "amount": 49.99},
                            {"order_id": "A2", "amount": 120.00},
                        ],
                    },
                },
            )
            assert resp.status_code == 202
            job_id = UUID(resp.json()["id"])

            worker = WorkerService(
                repo=repo,
                redis_queue=redis_queue,
                settings=test_settings,
                logger=logging.getLogger("report-worker"),
            )
            assert await worker.process_one_tick() is True
            await asyncio.gather(*list(worker._active_jobs.values()))

            done = (await client.get(f"/api/v1/jobs/{job_id}")).json()
            assert done["status"] == JobStatus.COMPLETED.value
            assert done["result"]["rows_processed"] == 2
            dl_url = done["result"]["download_url"]

            file_resp = await client.get(dl_url)
            assert file_resp.status_code == 200
            lines = file_resp.text.strip().splitlines()
            assert set(lines[0].split(",")) == {"order_id", "amount"}
            assert "49.99" in file_resp.text and "A1" in file_resp.text
    finally:
        settings.reports_dir = orig_dir


@pytest.mark.asyncio
async def test_cpu_heavy_task_timeout_and_cancellation(api_app, infra, test_settings) -> None:
    _pool, redis_queue, repo = infra
    transport = httpx.ASGITransport(app=api_app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. CPU-heavy task completes
        cpu_resp = await client.post(
            "/api/v1/jobs",
            json={"job_type": "cpu_heavy_task", "payload": {"iterations": 5000, "rounds": 2}},
        )
        assert cpu_resp.status_code == 202
        cpu_id = UUID(cpu_resp.json()["id"])

        worker = WorkerService(
            repo=repo,
            redis_queue=redis_queue,
            settings=test_settings,
            logger=logging.getLogger("prod-worker"),
        )
        assert await worker.process_one_tick() is True
        await asyncio.gather(*list(worker._active_jobs.values()))
        cpu_done = await repo.get_job(cpu_id)
        assert cpu_done["status"] == JobStatus.COMPLETED.value
        assert "digest_hex" in cpu_done["result"]

        # 2. Timeout enforcement on slow job
        to_resp = await client.post(
            "/api/v1/jobs",
            json={
                "job_type": "sleep_heartbeat_test",
                "payload": {"sleep_seconds": 5},
                "timeout_sec": 0.15,
                "max_retries": 0,
            },
        )
        assert to_resp.status_code == 202
        to_id = UUID(to_resp.json()["id"])
        assert await worker.process_one_tick() is True
        await asyncio.gather(*list(worker._active_jobs.values()))
        to_done = await repo.get_job(to_id)
        assert to_done["status"] == JobStatus.DEAD_LETTER.value
        assert "exceeded timeout" in (to_done["last_error"] or "")

        # 3. Job cancellation before execution
        cancel_target = (
            await client.post(
                "/api/v1/jobs",
                json={"job_type": "pipeline_step", "delay_seconds": 60},
            )
        ).json()
        cancel_resp = await client.post(f"/api/v1/jobs/{cancel_target['id']}/cancel")
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == JobStatus.CANCELLED.value


@pytest.mark.asyncio
async def test_recurring_schedules_prometheus_and_api_key(api_app, infra) -> None:
    pool, _redis, repo = infra
    transport = httpx.ASGITransport(app=api_app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Create recurring schedule
        sched_resp = await client.post(
            "/api/v1/schedules",
            json={
                "name": "every-10s-report",
                "interval_seconds": 10,
                "job_type": "generate_report",
                "payload": {"report_name": "sched_test"},
                "priority": 12,
            },
        )
        assert sched_resp.status_code == 201
        sched_id = sched_resp.json()["id"]

        # Force schedule due and trigger
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE recurring_schedules SET next_run_at = $2 WHERE id = $1",
                UUID(sched_id),
                datetime.now(timezone.utc) - timedelta(seconds=5),
            )
        spawned = await repo.trigger_due_schedules()
        assert len(spawned) == 1
        assert spawned[0]["status"] == JobStatus.QUEUED.value

        # Toggle & delete schedule
        toggle_resp = await client.patch(f"/api/v1/schedules/{sched_id}/toggle")
        assert toggle_resp.status_code == 200
        assert toggle_resp.json()["enabled"] is False

        del_resp = await client.delete(f"/api/v1/schedules/{sched_id}")
        assert del_resp.status_code == 204

        # Prometheus metrics endpoint
        prom_resp = await client.get("/metrics")
        assert prom_resp.status_code == 200
        assert "task_scheduler_jobs_total" in prom_resp.text
        assert "task_scheduler_queue_depth" in prom_resp.text

        # Optional API Key auth enforcement
        settings = get_settings()
        orig_key = settings.api_key
        settings.api_key = "super-secret-prod-key"
        try:
            unauth = await client.get("/api/v1/jobs")
            assert unauth.status_code == 401
            auth_ok = await client.get("/api/v1/jobs", headers={"X-API-Key": "super-secret-prod-key"})
            assert auth_ok.status_code == 200
        finally:
            settings.api_key = orig_key

        # Capabilities endpoint & production mode rejects test-only handlers
        settings.enable_test_handlers = False
        cap_resp = await client.get("/api/v1/capabilities")
        assert cap_resp.status_code == 200
        assert "poison_pill_job" not in cap_resp.json()["job_types"]
        assert "http_request" in cap_resp.json()["job_types"]

        rejected = await client.post("/api/v1/jobs", json={"job_type": "poison_pill_job"})
        assert rejected.status_code == 400
