from __future__ import annotations

import asyncio
import json
import socket

import httpx
import pytest
import uvicorn

from backend.internal.models import JobCreateRequest


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.asyncio
async def test_metrics_and_sse_stream_events(api_app, infra) -> None:
    _pool, _redis, repo = infra
    port = _find_free_port()
    config = uvicorn.Config(api_app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    server_task = asyncio.create_task(server.serve())

    try:
        while not server.started:
            await asyncio.sleep(0.05)

        base_url = f"http://127.0.0.1:{port}"
        async with httpx.AsyncClient(base_url=base_url, trust_env=False) as client:
            metrics_resp = await client.get("/api/v1/metrics")
            assert metrics_resp.status_code == 200, metrics_resp.text
            m = metrics_resp.json()
            assert "status_counts" in m
            assert "queue_depth" in m
            assert "throughput_per_sec" in m

            received_events: list[tuple[str, dict]] = []

            async def read_sse() -> None:
                async with client.stream("GET", "/api/v1/stream") as stream:
                    assert stream.status_code == 200
                    event_name = "message"
                    async for line in stream.aiter_lines():
                        if line.startswith("event:"):
                            event_name = line.removeprefix("event:").strip()
                        elif line.startswith("data:"):
                            raw = line.removeprefix("data:").strip()
                            received_events.append((event_name, json.loads(raw)))
                            if len(received_events) >= 2:
                                break

            reader = asyncio.create_task(read_sse())
            await asyncio.sleep(0.2)
            await repo.create_job(JobCreateRequest(job_type="send_webhook", payload={"url": "https://sse.test"}))

            await asyncio.wait_for(reader, timeout=5.0)
            event_names = [e[0] for e in received_events]
            assert "metrics_snapshot" in event_names
            assert "job_state_changed" in event_names
    finally:
        server.should_exit = True
        await asyncio.wait_for(server_task, timeout=5.0)
