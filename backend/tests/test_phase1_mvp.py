from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from backend.internal.worker_service import WorkerService


class _HookSink(BaseHTTPRequestHandler):
    received: list[dict] = []

    def log_message(self, format: str, *args) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        _HookSink.received.append(body)
        resp = json.dumps({"accepted": True}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)


@pytest.mark.asyncio
async def test_health_and_migrations(api_app, infra) -> None:
    pool, _redis, _repo = infra
    async with pool.acquire() as conn:
        tables = await conn.fetch(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public'
            """
        )
        names = {r["table_name"] for r in tables}
    assert {"jobs", "job_dependencies", "dead_letter_jobs", "worker_heartbeats", "recurring_schedules", "schema_migrations"} <= names

    transport = httpx.ASGITransport(app=api_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["postgres"] == "ok"
        assert body["redis"] == "ok"


@pytest.mark.asyncio
async def test_api_validation_and_mvp_job_execution(api_app, infra, test_settings) -> None:
    _pool, redis_queue, repo = infra
    _HookSink.received.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _HookSink)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()

    try:
        transport = httpx.ASGITransport(app=api_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Invalid job_type -> 400 with structured error JSON
            bad_resp = await client.post("/api/v1/jobs", json={"job_type": "unknown_job", "payload": {}})
            assert bad_resp.status_code == 400
            err = bad_resp.json()["error"]
            assert err["code"] == "VALIDATION_ERROR"
            assert "job_type" in (err["field"] or "")

            # Submit real webhook job -> 202 Accepted
            create_resp = await client.post(
                "/api/v1/jobs",
                json={
                    "job_type": "send_webhook",
                    "payload": {"url": f"http://127.0.0.1:{port}/hook", "body": {"event": "mvp.test"}},
                    "priority": 10,
                },
            )
            assert create_resp.status_code == 202
            created = create_resp.json()
            assert created["status"] == "QUEUED"
            job_id = created["id"]

            # Execute with worker
            worker = WorkerService(
                repo=repo,
                redis_queue=redis_queue,
                settings=test_settings,
                logger=logging.getLogger("test-worker"),
            )
            claimed = await worker.process_one_tick()
            assert claimed is True
            if worker._active_jobs:
                await list(worker._active_jobs.values())[0]

            await worker._send_heartbeat("ACTIVE")

            # Verify job COMPLETED via API and real webhook was delivered
            get_resp = await client.get(f"/api/v1/jobs/{job_id}")
            assert get_resp.status_code == 200
            job_data = get_resp.json()
            assert job_data["status"] == "COMPLETED"
            assert job_data["result"]["delivered"] is True
            assert len(_HookSink.received) == 1
            assert _HookSink.received[0]["event"] == "mvp.test"

            # Verify list jobs & workers endpoints
            list_resp = await client.get("/api/v1/jobs?status=COMPLETED")
            assert list_resp.status_code == 200
            assert list_resp.json()["total"] == 1

            workers_resp = await client.get("/api/v1/workers")
            assert workers_resp.status_code == 200
            workers = workers_resp.json()
            assert any(w["worker_id"] == test_settings.worker_id and w["is_alive_redis"] for w in workers)
    finally:
        server.shutdown()
        server.server_close()
