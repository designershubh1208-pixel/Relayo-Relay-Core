"""Self-contained unit tests for multi-tenant isolation & auth security fixes."""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.config import get_settings
from backend.internal.api_routes import router
from backend.internal.auth_utils import create_session_token
from backend.internal.handlers import JobContext, handle_generate_report
from backend.internal.repository import JobRepository, JobStateConflictError


class _FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeConn:
    def __init__(self, users_by_email: dict[str, dict]):
        self.users_by_email = users_by_email
        self.executed: list[tuple[str, tuple]] = []

    def transaction(self):
        return _FakeTransaction()

    async def fetchrow(self, query: str, *args):
        if "FROM users WHERE LOWER(email)" in query:
            return self.users_by_email.get(str(args[0]).lower())
        raise AssertionError(f"Unexpected fetchrow: {query}")

    async def execute(self, query: str, *args):
        self.executed.append((query, args))


class _FakePool:
    def __init__(self, conn: _FakeConn):
        self._conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self._conn


class _FakeRedis:
    def __init__(self):
        self.counts: dict[str, int] = {}

    async def check_rate_limit(self, key: str, limit: int):
        n = self.counts.get(key, 0) + 1
        self.counts[key] = n
        return (n <= limit), max(0, limit - n)

    async def queue_depths(self, user_id: str | None = None):
        return {"ready": 0, "delayed": 99}  # simulate shared global delayed ZSET


@pytest.mark.asyncio
async def test_register_blocks_takeover_of_verified_otp_user() -> None:
    verified_user = {
        "id": uuid4(),
        "name": "Alice",
        "email": "alice@example.com",
        "password_hash": None,
        "verified_at": "2026-12-23T00:00:00Z",
    }
    conn = _FakeConn({"alice@example.com": verified_user})
    repo = JobRepository(pool=_FakePool(conn), redis_queue=None)  # type: ignore[arg-type]

    with pytest.raises(JobStateConflictError):
        await repo.register_user_with_password(
            name="Attacker",
            email="alice@example.com",
            password_hash="hash",
            key_name="Primary Key",
            key_hash="kh",
            key_preview="REC-1234••••5678",
        )

    with pytest.raises(JobStateConflictError):
        await repo.register_user_with_otp(
            name="Attacker",
            email="alice@example.com",
            otp_hash="oh",
            otp_expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        )
    assert conn.executed == []


@pytest.mark.asyncio
async def test_report_files_are_tenant_isolated(tmp_path) -> None:
    settings = get_settings()
    orig_dir = settings.reports_dir
    orig_req = settings.require_user_api_key
    settings.reports_dir = str(tmp_path)
    settings.require_user_api_key = True

    alice_id = uuid4()
    bob_id = uuid4()
    job_id = str(uuid4())

    try:
        res = await handle_generate_report(
            JobContext(
                job_id=job_id,
                job_type="generate_report",
                payload={"report_name": "secret_ledger", "format": "csv", "records": [{"a": 1}]},
                attempt=1,
                worker_id="w-1",
                user_id=str(alice_id),
            )
        )
        filename = res["filename"]
        assert (tmp_path / str(alice_id) / filename).is_file()
        assert not (tmp_path / filename).exists()

        app = FastAPI()
        app.include_router(router)
        fake_repo = AsyncMock()
        fake_repo.get_user_by_id = AsyncMock(
            side_effect=lambda uid: {"id": uid, "email": f"{uid}@x.com", "name": "User", "worker_slots": 3}
        )
        fake_repo.user_owns_report = AsyncMock(return_value=False)
        app.state.repo = fake_repo
        app.state.redis = _FakeRedis()

        alice_tok = create_session_token(str(alice_id), settings.api_key_pepper)
        bob_tok = create_session_token(str(bob_id), settings.api_key_pepper)

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            ok = await client.get(f"/api/v1/reports/{filename}", headers={"Authorization": f"Bearer {alice_tok}"})
            assert ok.status_code == 200
            assert "a" in ok.text

            denied = await client.get(f"/api/v1/reports/{filename}", headers={"Authorization": f"Bearer {bob_tok}"})
            assert denied.status_code == 404
    finally:
        settings.reports_dir = orig_dir
        settings.require_user_api_key = orig_req


@pytest.mark.asyncio
async def test_metrics_snapshot_does_not_leak_global_delayed_count() -> None:
    uid = uuid4()

    class _MetricsConn:
        async def fetch(self, query: str, *args):
            if "GROUP BY status" in query:
                return [{"status": "SCHEDULED", "cnt": 2}, {"status": "RETRYING", "cnt": 1}]
            return []

        async def fetchval(self, query: str, *args):
            return 0

        async def fetchrow(self, query: str, *args):
            return {"worker_slots": 3, "workers_started_at": None}

    class _MetricsPool:
        @asynccontextmanager
        async def acquire(self):
            yield _MetricsConn()

    repo = JobRepository(pool=_MetricsPool(), redis_queue=_FakeRedis())  # type: ignore[arg-type]
    snap = await repo.get_metrics_snapshot(user_id=uid)
    # Must reflect tenant DB count (2 + 1 = 3), NOT the fake Redis global delayed count (99)
    assert snap["redis_queue_depths"]["delayed"] == 3
