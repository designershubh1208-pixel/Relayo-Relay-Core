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

from backend.app.config import Settings, get_settings
from backend.internal.api_routes import router
from backend.internal.auth_utils import (
    create_session_token,
    hash_api_key,
    hash_otp,
    hash_password,
    verify_session_token,
)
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
            otp_hash="oh",
            otp_expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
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
    orig_sess = settings.session_secret
    orig_pepper = settings.api_key_pepper
    orig_env = settings.environment
    settings.environment = "test"
    settings.reports_dir = str(tmp_path)
    settings.require_user_api_key = True
    settings.api_key_pepper = "unit-test-pepper-0123456789abcdef"
    settings.session_secret = "unit-test-session-0123456789abcdef"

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

        alice_tok = create_session_token(str(alice_id), settings.get_session_secret())
        bob_tok = create_session_token(str(bob_id), settings.get_session_secret())

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            ok = await client.get(f"/api/v1/reports/{filename}", headers={"Authorization": f"Bearer {alice_tok}"})
            assert ok.status_code == 200
            assert "a" in ok.text

            denied = await client.get(f"/api/v1/reports/{filename}", headers={"Authorization": f"Bearer {bob_tok}"})
            assert denied.status_code == 404
    finally:
        settings.reports_dir = orig_dir
        settings.require_user_api_key = orig_req
        settings.session_secret = orig_sess
        settings.api_key_pepper = orig_pepper
        settings.environment = orig_env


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



def test_fail_closed_defaults_and_secret_validation() -> None:
    cfg = Settings(_env_file=None)
    assert cfg.environment == "production"
    assert cfg.require_user_api_key is True
    assert cfg.allow_unauthenticated_admin is False
    assert cfg.dev_auth_echo is False
    assert cfg.should_echo_dev_auth is False
    assert cfg.allow_open_admin is False
    assert cfg.api_key_pepper is None

    with pytest.raises(RuntimeError):
        cfg.get_api_key_pepper()

    placeholder_cfg = Settings(_env_file=None, api_key_pepper="relayo-dev-pepper-change-in-production")
    with pytest.raises(RuntimeError):
        placeholder_cfg.get_api_key_pepper()

    prod_echo_cfg = Settings(
        _env_file=None,
        environment="production",
        api_key_pepper="a-real-random-prod-secret-value-1234",
        dev_auth_echo=True,
    )
    assert prod_echo_cfg.should_echo_dev_auth is False
    with pytest.raises(RuntimeError):
        prod_echo_cfg.validate_security_settings()

    prod_open_cfg = Settings(
        _env_file=None,
        environment="production",
        api_key_pepper="a-real-random-prod-secret-value-1234",
        require_user_api_key=False,
        allow_unauthenticated_admin=True,
    )
    assert prod_open_cfg.allow_open_admin is False
    with pytest.raises(RuntimeError):
        prod_open_cfg.validate_security_settings()


def test_auth_utils_context_separation_and_no_empty_secrets() -> None:
    with pytest.raises(ValueError):
        hash_api_key("REC-123456789012", "")
    with pytest.raises(ValueError):
        create_session_token(str(uuid4()), "   ")
    with pytest.raises(ValueError):
        hash_otp("a@b.com", "123456", "")

    shared = "same-root-secret-for-domain-test"
    uid = str(uuid4())
    tok = create_session_token(uid, shared)
    assert verify_session_token(tok, shared) == uid
    assert verify_session_token(tok, "different-secret") is None
    assert hash_api_key("a@b.com:123456", shared) != hash_otp("a@b.com", "123456", shared)


@pytest.mark.asyncio
async def test_require_api_key_fails_closed_even_when_require_user_api_key_false() -> None:
    settings = get_settings()
    orig_env = settings.environment
    orig_api_key = settings.api_key
    orig_req = settings.require_user_api_key
    orig_open = settings.allow_unauthenticated_admin
    orig_pepper = settings.api_key_pepper
    try:
        settings.environment = "production"
        settings.api_key = None
        settings.require_user_api_key = False
        settings.allow_unauthenticated_admin = False
        settings.api_key_pepper = "unit-test-pepper-0123456789abcdef"

        app = FastAPI()
        app.include_router(router)
        app.state.repo = AsyncMock()
        app.state.redis = _FakeRedis()

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/jobs")
            assert resp.status_code == 401
    finally:
        settings.environment = orig_env
        settings.api_key = orig_api_key
        settings.require_user_api_key = orig_req
        settings.allow_unauthenticated_admin = orig_open
        settings.api_key_pepper = orig_pepper


@pytest.mark.asyncio
async def test_password_registration_is_otp_gated_and_no_dev_otp_without_opt_in() -> None:
    settings = get_settings()
    orig_env = settings.environment
    orig_echo = settings.dev_auth_echo
    orig_smtp = settings.smtp_host
    orig_pepper = settings.api_key_pepper
    orig_otp_sec = settings.otp_secret
    orig_sess_sec = settings.session_secret
    try:
        settings.environment = "test"
        settings.dev_auth_echo = False
        settings.smtp_host = None
        settings.api_key_pepper = "unit-test-pepper-0123456789abcdef"
        settings.otp_secret = "unit-test-otp-0123456789abcdef"
        settings.session_secret = "unit-test-sess-0123456789abcdef"

        app = FastAPI()
        app.include_router(router)
        fake_repo = AsyncMock()
        fake_repo.register_user_with_password = AsyncMock(
            return_value={
                "id": uuid4(),
                "name": "Charlie",
                "email": "charlie@example.com",
                "verified_at": None,
                "password_hash": hash_password("strong-password-123"),
                "worker_slots": 3,
            }
        )
        fake_repo.get_user_by_email = AsyncMock(
            return_value={
                "id": uuid4(),
                "name": "Charlie",
                "email": "charlie@example.com",
                "verified_at": None,
                "password_hash": hash_password("strong-password-123"),
                "worker_slots": 3,
            }
        )
        app.state.repo = fake_repo
        app.state.redis = _FakeRedis()

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # With smtp_host=None and dev_auth_echo=False, fail closed (503) rather than leaking dev_otp
            blocked = await client.post(
                "/api/v1/auth/register",
                json={"name": "Charlie", "email": "charlie@example.com", "password": "strong-password-123"},
            )
            assert blocked.status_code == 503
            blocked_body = blocked.json()
            err_obj = blocked_body.get("error") or blocked_body.get("detail") or {}
            assert err_obj["code"] == "EMAIL_DELIVERY_NOT_CONFIGURED"

            # Unverified password account cannot log in before OTP verification
            login_blocked = await client.post(
                "/api/v1/auth/login",
                json={"email": "charlie@example.com", "password": "strong-password-123"},
            )
            assert login_blocked.status_code == 401

            # Explicit non-production opt-in still keeps password registration OTP-gated (verified=False, no key/session)
            settings.dev_auth_echo = True
            gated = await client.post(
                "/api/v1/auth/register",
                json={"name": "Charlie", "email": "charlie@example.com", "password": "strong-password-123"},
            )
            assert gated.status_code == 200
            body = gated.json()
            assert body["verified"] is False
            assert body["api_key"] is None
            assert body["session_token"] is None
            assert body["dev_otp"] is not None
    finally:
        settings.environment = orig_env
        settings.dev_auth_echo = orig_echo
        settings.smtp_host = orig_smtp
        settings.api_key_pepper = orig_pepper
        settings.otp_secret = orig_otp_sec
        settings.session_secret = orig_sess_sec



@pytest.mark.asyncio
async def test_metrics_requires_admin_auth() -> None:
    settings = get_settings()
    orig_env = settings.environment
    orig_key = settings.api_key
    orig_req = settings.require_user_api_key
    orig_open = settings.allow_unauthenticated_admin
    orig_pepper = settings.api_key_pepper
    orig_sess = settings.session_secret
    try:
        settings.environment = "production"
        settings.api_key = "admin-metrics-secret-key"
        settings.require_user_api_key = True
        settings.allow_unauthenticated_admin = False
        settings.api_key_pepper = "unit-test-pepper-0123456789abcdef"
        settings.session_secret = "unit-test-sess-0123456789abcdef"

        uid = uuid4()
        app = FastAPI()
        app.include_router(router)
        fake_repo = AsyncMock()
        fake_repo.get_user_by_id = AsyncMock(
            return_value={"id": uid, "email": "u@x.com", "name": "User", "worker_slots": 3}
        )
        fake_repo.get_metrics_snapshot = AsyncMock(
            return_value={
                "status_counts": {"QUEUED": 1},
                "queue_depth": 1,
                "workers": {"ACTIVE": 1, "DEAD": 0},
                "throughput_per_sec": 0.0,
                "dlq_count": 0,
            }
        )
        app.state.repo = fake_repo
        app.state.redis = _FakeRedis()

        tenant_tok = create_session_token(str(uid), settings.get_session_secret())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            unauth = await client.get("/metrics")
            assert unauth.status_code == 401

            tenant_resp = await client.get("/metrics", headers={"Authorization": f"Bearer {tenant_tok}"})
            assert tenant_resp.status_code == 403

            admin_resp = await client.get("/metrics", headers={"X-API-Key": "admin-metrics-secret-key"})
            assert admin_resp.status_code == 200
            assert "task_scheduler_queue_depth 1" in admin_resp.text
    finally:
        settings.environment = orig_env
        settings.api_key = orig_key
        settings.require_user_api_key = orig_req
        settings.allow_unauthenticated_admin = orig_open
        settings.api_key_pepper = orig_pepper
        settings.session_secret = orig_sess


@pytest.mark.asyncio
async def test_send_email_locks_sender_to_smtp_from_and_rejects_crlf(monkeypatch) -> None:
    from backend.internal import handlers

    settings = get_settings()
    orig_host = settings.smtp_host
    orig_from = settings.smtp_from
    captured: list[dict] = []

    def _fake_smtp_sync(**kwargs):
        captured.append(kwargs)

    monkeypatch.setattr(handlers, "_send_smtp_sync", _fake_smtp_sync)
    try:
        settings.smtp_host = "smtp.internal.test"
        settings.smtp_from = "Relayo <noreply@relayo.dev>"

        res = await handlers.handle_send_email(
            JobContext(
                job_id=str(uuid4()),
                job_type="send_email",
                payload={
                    "from": "ceo-spoof@victim.com",
                    "to": "alice@example.com",
                    "subject": "Hello",
                    "body": "Body",
                },
                attempt=1,
                worker_id="w-1",
            )
        )
        assert res["sent"] is True
        assert len(captured) == 1
        assert captured[0]["sender"] == "Relayo <noreply@relayo.dev>"

        with pytest.raises(ValueError):
            await handlers.handle_send_email(
                JobContext(
                    job_id=str(uuid4()),
                    job_type="send_email",
                    payload={"to": "a@b.com\r\nBcc: evil@x.com", "subject": "Hi", "body": "x"},
                    attempt=1,
                    worker_id="w-1",
                )
            )
    finally:
        settings.smtp_host = orig_host
        settings.smtp_from = orig_from


@pytest.mark.asyncio
async def test_ssrf_blocks_cgnat_azure_mailpit_and_strips_internal_ips(monkeypatch) -> None:
    import asyncio
    import socket
    from backend.internal.ssrf import SSRFBlockedError, validate_outbound_url

    for bad in [
        "http://100.64.0.1/metrics",
        "http://168.63.129.16/machine",
        "http://[::ffff:168.63.129.16]/",
        "http://[::ffff:127.0.0.1]/",
        "http://mailpit:8025/api/v1/messages",
        "http://user:pass@8.8.8.8/",
        "http://8.8.8.8\\@127.0.0.1/",
    ]:
        with pytest.raises(SSRFBlockedError):
            await validate_outbound_url(bad, allow_private=False)

    loop = asyncio.get_running_loop()

    async def _fake_getaddrinfo(host, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.99.88.77", port))]

    monkeypatch.setattr(loop, "getaddrinfo", _fake_getaddrinfo)
    with pytest.raises(SSRFBlockedError) as exc_info:
        await validate_outbound_url("https://rebind.example.com/hook", allow_private=False)
    assert "10.99.88.77" not in str(exc_info.value)


@pytest.mark.asyncio
async def test_ssrf_safe_http_request_pins_ip_and_caps_response_size(monkeypatch) -> None:
    import asyncio
    import socket
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from backend.internal import ssrf

    class _LargeHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            payload = b"x" * 2048
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _LargeHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    try:
        # 1. Response cap rejects > max_response_bytes
        with pytest.raises(ssrf.SSRFBlockedError):
            await ssrf.safe_http_request(
                method="GET",
                url=f"http://127.0.0.1:{port}/big",
                allow_private=True,
                max_response_bytes=100,
            )

        # 2. Within limit succeeds
        ok = await ssrf.safe_http_request(
            method="GET",
            url=f"http://127.0.0.1:{port}/small",
            allow_private=True,
            max_response_bytes=4096,
        )
        assert ok.status_code == 200
        assert len(ok.content) == 2048

        # 3. Single-DNS IP pinning: even if a second DNS lookup would rebind, connect_tcp receives the pinned IP
        loop = asyncio.get_running_loop()
        dns_calls = 0

        async def _rebind_getaddrinfo(host, p, type=0):
            nonlocal dns_calls
            dns_calls += 1
            if dns_calls == 1:
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", p))]
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", p))]

        monkeypatch.setattr(loop, "getaddrinfo", _rebind_getaddrinfo)
        seen_connect_hosts: list[str] = []

        async def _fake_connect_tcp(self, host, p, timeout=None, local_address=None, socket_options=None):
            seen_connect_hosts.append(host)
            raise OSError("pinned-connect-intercepted")

        monkeypatch.setattr(ssrf.AutoBackend, "connect_tcp", _fake_connect_tcp)
        with pytest.raises(Exception):
            await ssrf.safe_http_request(
                method="GET",
                url="http://rebind-test.example.com/callback",
                allow_private=False,
            )
        assert dns_calls == 1
        assert seen_connect_hosts == ["93.184.216.34"]
    finally:
        srv.shutdown()
        srv.server_close()
