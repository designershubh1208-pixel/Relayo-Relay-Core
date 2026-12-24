from __future__ import annotations

import logging
from uuid import UUID

import httpx
import pytest

from backend.app.config import get_settings
from backend.internal.auth_utils import is_rec_api_key_format
from backend.internal.ssrf import SSRFBlockedError, validate_outbound_url
from backend.internal.worker_service import WorkerService


@pytest.mark.asyncio
async def test_ssrf_blocks_private_and_metadata_urls() -> None:
    blocked_urls = [
        "http://169.254.169.254/latest/meta-data/",
        "http://168.63.129.16/machine?comp=goalstate",
        "http://100.64.0.1/internal",
        "http://[::ffff:168.63.129.16]/",
        "http://127.0.0.1:8000/health",
        "http://localhost:5432/",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/admin",
        "http://postgres:5432/",
        "http://redis:6379/",
        "http://mailpit:8025/api/v1/messages",
        "ftp://example.com/file",
    ]
    for url in blocked_urls:
        with pytest.raises(SSRFBlockedError):
            await validate_outbound_url(url, allow_private=False)

    assert await validate_outbound_url("https://8.8.8.8/dns-query", allow_private=False) == "https://8.8.8.8/dns-query"


@pytest.mark.asyncio
async def test_otp_registration_rec_key_isolation_and_revocation(api_app, infra, test_settings) -> None:
    _pool, redis_queue, repo = infra
    settings = get_settings()
    orig_priv = settings.allow_private_network_urls
    settings.allow_private_network_urls = False

    try:
        transport = httpx.ASGITransport(app=api_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Register User 1 & User 2 (Email #1: OTP only; key issued only after OTP verification)
            r1 = await client.post("/api/v1/auth/register", json={"name": "Alice", "email": "alice@example.com"})
            assert r1.status_code == 200
            d1 = r1.json()
            otp1 = d1["dev_otp"]
            assert otp1 and d1["dev_api_key"] is None

            r2 = await client.post("/api/v1/auth/register", json={"name": "Bob", "email": "bob@example.com"})
            assert r2.status_code == 200
            d2 = r2.json()
            otp2 = d2["dev_otp"]
            assert otp2 and d2["dev_api_key"] is None

            # Wrong OTP rejected
            bad_v = await client.post("/api/v1/auth/verify-otp", json={"email": "alice@example.com", "otp": "000000"})
            assert bad_v.status_code == 400

            # 2. Verify OTPs -> returns session_token (no auto-generated API key)
            v1 = await client.post("/api/v1/auth/verify-otp", json={"email": "alice@example.com", "otp": otp1})
            assert v1.status_code == 200
            assert v1.json()["verified"] is True
            assert v1.json()["dev_api_key"] is None
            assert v1.json()["key_preview"] is None
            alice_init_sess = v1.json()["session_token"]
            assert alice_init_sess and alice_init_sess.startswith("sess_")

            v2 = await client.post("/api/v1/auth/verify-otp", json={"email": "bob@example.com", "otp": otp2})
            assert v2.status_code == 200
            assert v2.json()["dev_api_key"] is None
            bob_init_sess = v2.json()["session_token"]
            assert bob_init_sess and bob_init_sess.startswith("sess_")

            # Generate primary REC-XXXXXXXXXXXX API keys explicitly from dashboard API Keys section
            gk1 = await client.post(
                "/api/v1/keys",
                headers={"Authorization": f"Bearer {alice_init_sess}"},
                json={"name": "Alice Primary"},
            )
            assert gk1.status_code == 201
            key1 = gk1.json()["raw_key"]
            assert key1 and is_rec_api_key_format(key1)

            gk2 = await client.post(
                "/api/v1/keys",
                headers={"Authorization": f"Bearer {bob_init_sess}"},
                json={"name": "Bob Primary"},
            )
            assert gk2.status_code == 201
            key2 = gk2.json()["raw_key"]
            assert key2 and is_rec_api_key_format(key2)
            assert key1 != key2

            # 3. Verify API key in dashboard popup (starts 3 virtual workers)
            vk1 = await client.post("/api/v1/auth/verify-key", json={"api_key": key1})
            assert vk1.status_code == 200
            assert vk1.json()["worker_slots"] == 3
            assert vk1.json()["workers_active"] is True

            vk2 = await client.post("/api/v1/auth/verify-key", json={"api_key": key2})
            assert vk2.status_code == 200

            # SSRF check on callback_url at submission time
            ssrf_job = await client.post(
                "/api/v1/jobs",
                headers={"X-API-Key": key1},
                json={"job_type": "pipeline_step", "callback_url": "http://169.254.169.254/latest/meta-data/"},
            )
            assert ssrf_job.status_code == 400
            assert ssrf_job.json()["error"]["code"] == "SSRF_BLOCKED"

            # 4. Tenant isolation: Alice submits 4 jobs (cap = 3 RUNNING slots) + Bob submits 1 job
            alice_jobs = []
            for i in range(4):
                jr = await client.post(
                    "/api/v1/jobs",
                    headers={"X-API-Key": key1},
                    json={"job_type": "pipeline_step", "payload": {"step_name": f"alice-{i}"}},
                )
                assert jr.status_code == 202
                alice_jobs.append(jr.json()["id"])

            bob_jr = await client.post(
                "/api/v1/jobs",
                headers={"X-API-Key": key2},
                json={"job_type": "pipeline_step", "payload": {"step_name": "bob-0"}},
            )
            assert bob_jr.status_code == 202
            bob_job_id = bob_jr.json()["id"]

            # Bob cannot see Alice's job, Alice sees only her 4 jobs
            bob_list = (await client.get("/api/v1/jobs", headers={"X-API-Key": key2})).json()
            assert bob_list["total"] == 1
            assert bob_list["items"][0]["id"] == bob_job_id

            forbidden_get = await client.get(f"/api/v1/jobs/{alice_jobs[0]}", headers={"X-API-Key": key2})
            assert forbidden_get.status_code == 404

            # Claim 3 jobs for Alice -> 4th must stay QUEUED while Bob's job CAN be claimed
            for _ in range(3):
                c = await repo.claim_job("w-test", 15)
                assert c is not None
                assert c["user_id"] == UUID(d1["user_id"])

            # Alice is now at 3/3 running slots, so calling claim_job(None) skips Alice's 4th job and claims Bob's job!
            claimed_bob = await repo.claim_job("w-test", 15)
            assert claimed_bob is not None
            assert str(claimed_bob["id"]) == bob_job_id

            # Alice's 4th job must NOT be claimed while 3 are running
            blocked_alice = await repo.claim_job("w-test", 15, preferred_job_id=alice_jobs[3])
            assert blocked_alice is None
            assert WorkerService(
                repo=repo,
                redis_queue=redis_queue,
                settings=test_settings,
                logger=logging.getLogger("tenant-worker"),
            ) is not None

            # 5. List, create, and revoke API keys + Redis cache invalidation
            keys_list = (await client.get("/api/v1/keys", headers={"X-API-Key": key1})).json()
            assert len(keys_list) == 1
            primary_key_id = keys_list[0]["id"]

            new_k_resp = await client.post("/api/v1/keys", headers={"X-API-Key": key1}, json={"name": "CI Key"})
            assert new_k_resp.status_code == 201
            second_raw = new_k_resp.json()["raw_key"]
            assert is_rec_api_key_format(second_raw)

            # Revoke primary key -> immediately returns 401 even if cached in Redis!
            rev = await client.post(f"/api/v1/keys/{primary_key_id}/revoke", headers={"X-API-Key": second_raw})
            assert rev.status_code == 200
            assert rev.json()["revoked_at"] is not None

            rejected_old = await client.get("/api/v1/jobs", headers={"X-API-Key": key1})
            assert rejected_old.status_code == 401
            ok_second = await client.get("/api/v1/jobs", headers={"X-API-Key": second_raw})
            assert ok_second.status_code == 200

            # 6. OTP-gated password registration, login blocking before verification, duplicate email 409, and session key management
            pw_reg = await client.post(
                "/api/v1/auth/register",
                json={"name": "Charlie", "email": "charlie@example.com", "password": "strong-password-123"},
            )
            assert pw_reg.status_code == 200
            pw_data = pw_reg.json()
            assert pw_data["verified"] is False
            assert pw_data["api_key"] is None
            assert pw_data["session_token"] is None
            charlie_otp = pw_data["dev_otp"]
            assert charlie_otp

            # Cannot sign in before OTP verification
            unverified_login = await client.post(
                "/api/v1/auth/login",
                json={"email": "charlie@example.com", "password": "strong-password-123"},
            )
            assert unverified_login.status_code == 401

            ver_charlie = await client.post(
                "/api/v1/auth/verify-otp",
                json={"email": "charlie@example.com", "otp": charlie_otp},
            )
            assert ver_charlie.status_code == 200
            assert ver_charlie.json()["verified"] is True

            dup = await client.post(
                "/api/v1/auth/register",
                json={"name": "Charlie", "email": "charlie@example.com", "password": "strong-password-123"},
            )
            assert dup.status_code == 409

            bad_login = await client.post(
                "/api/v1/auth/login",
                json={"email": "charlie@example.com", "password": "wrong-password"},
            )
            assert bad_login.status_code == 401

            login_ok = await client.post(
                "/api/v1/auth/login",
                json={"email": "charlie@example.com", "password": "strong-password-123"},
            )
            assert login_ok.status_code == 200
            sess = login_ok.json()["session_token"]
            assert sess.startswith("sess_")

            # Create key using session token
            extra = await client.post(
                "/api/v1/keys",
                headers={"Authorization": f"Bearer {sess}"},
                json={"name": "Charlie CI"},
            )
            assert extra.status_code == 201
            assert is_rec_api_key_format(extra.json()["raw_key"])

            # 7. Returning-user OTP login flow (including when all API keys are revoked)
            # Unknown email -> 404 USER_NOT_FOUND
            unknown_otp = await client.post(
                "/api/v1/auth/login-otp",
                json={"email": "nobody@example.com"},
            )
            assert unknown_otp.status_code == 404
            assert unknown_otp.json()["error"]["code"] == "USER_NOT_FOUND"

            # Revoke Alice's remaining key so she has 0 active keys
            alice_keys = (await client.get("/api/v1/keys", headers={"X-API-Key": second_raw})).json()
            second_id = next(k["id"] for k in alice_keys if k["revoked_at"] is None)
            rev2 = await client.post(f"/api/v1/keys/{second_id}/revoke", headers={"X-API-Key": second_raw})
            assert rev2.status_code == 200

            # Alice logs in via email + OTP -> receives session_token even with 0 active keys
            req_otp = await client.post("/api/v1/auth/login-otp", json={"email": "alice@example.com"})
            assert req_otp.status_code == 200
            login_otp = req_otp.json()["dev_otp"]
            assert login_otp

            ver_login = await client.post(
                "/api/v1/auth/verify-login-otp",
                json={"email": "alice@example.com", "otp": login_otp},
            )
            assert ver_login.status_code == 200
            alice_sess = ver_login.json()["session_token"]
            assert alice_sess.startswith("sess_")

            # /auth/me works with session, returns 0 active keys, and refreshes session_token
            me0 = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {alice_sess}"})
            assert me0.status_code == 200
            assert me0.json()["active_keys_count"] == 0
            assert me0.json()["session_token"].startswith("sess_")

            # Submitting job with 0 active keys returns 403 NO_ACTIVE_API_KEY
            blocked_job = await client.post(
                "/api/v1/jobs",
                headers={"Authorization": f"Bearer {alice_sess}"},
                json={"job_type": "pipeline_step", "payload": {"step_name": "blocked"}},
            )
            assert blocked_job.status_code == 403
            assert blocked_job.json()["error"]["code"] == "NO_ACTIVE_API_KEY"

            # Generate new key from dashboard session -> now active_keys_count == 1 and job submission works
            regen = await client.post(
                "/api/v1/keys",
                headers={"Authorization": f"Bearer {alice_sess}"},
                json={"name": "Recovered Key"},
            )
            assert regen.status_code == 201
            assert is_rec_api_key_format(regen.json()["raw_key"])
            ok_job = await client.post(
                "/api/v1/jobs",
                headers={"Authorization": f"Bearer {alice_sess}"},
                json={"job_type": "pipeline_step", "payload": {"step_name": "recovered"}},
            )
            assert ok_job.status_code == 202

            # 8. Security regressions: no account takeover via /register on verified OTP user
            takeover_pw = await client.post(
                "/api/v1/auth/register",
                json={
                    "name": "Attacker",
                    "email": "alice@example.com",
                    "password": "attacker-password-123",
                },
            )
            assert takeover_pw.status_code == 409
            assert takeover_pw.json()["error"]["code"] == "EMAIL_EXISTS"

            takeover_otp = await client.post(
                "/api/v1/auth/register",
                json={"name": "Attacker", "email": "alice@example.com"},
            )
            assert takeover_otp.status_code == 409
            assert takeover_otp.json()["error"]["code"] == "EMAIL_EXISTS"

            # 9. Tenant isolation on delayed queue depth metric
            delayed_alice = await client.post(
                "/api/v1/jobs",
                headers={"Authorization": f"Bearer {alice_sess}"},
                json={"job_type": "pipeline_step", "delay_seconds": 60},
            )
            assert delayed_alice.status_code == 202
            bob_metrics = (await client.get("/api/v1/metrics", headers={"X-API-Key": key2})).json()
            assert bob_metrics["redis_queue_depths"]["delayed"] == 0
    finally:
        settings.allow_private_network_urls = orig_priv
