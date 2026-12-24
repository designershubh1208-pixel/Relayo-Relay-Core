from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.config import Settings, get_settings
from backend.app.main_api import create_app
from backend.internal.db import init_db_pool, run_migrations
from backend.internal.queue import RedisQueue
from backend.internal.repository import JobRepository


TEST_DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://scheduler:scheduler_pass@localhost:5432/task_scheduler",
)
TEST_REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        database_url=TEST_DATABASE_URL,
        redis_url=TEST_REDIS_URL,
        worker_id="test-worker-1",
        concurrency=4,
        heartbeat_interval_sec=1,
        lease_ttl_sec=5,
        worker_poll_interval_sec=0.05,
        scheduler_poll_interval_sec=0.05,
        reaper_interval_sec=0.2,
        base_backoff_sec=0.05,
        max_backoff_sec=0.2,
    )


@pytest_asyncio.fixture
async def infra():
    settings = get_settings()
    orig_env = settings.environment
    orig_test_flag = settings.enable_test_handlers
    orig_allow_private = settings.allow_private_network_urls
    orig_req_user_key = settings.require_user_api_key
    orig_open_admin = settings.allow_unauthenticated_admin
    orig_dev_echo = settings.dev_auth_echo
    orig_smtp_host = settings.smtp_host
    orig_pepper = settings.api_key_pepper
    orig_sess_secret = settings.session_secret
    orig_otp_secret = settings.otp_secret

    settings.environment = "test"
    settings.enable_test_handlers = True
    settings.allow_private_network_urls = True
    settings.require_user_api_key = False
    settings.allow_unauthenticated_admin = True
    settings.dev_auth_echo = True
    settings.smtp_host = None
    settings.api_key_pepper = settings.api_key_pepper or "test-api-key-pepper-0123456789abcdef"
    settings.session_secret = settings.session_secret or "test-session-secret-0123456789abcdef"
    settings.otp_secret = settings.otp_secret or "test-otp-secret-0123456789abcdef"

    pool = await init_db_pool(TEST_DATABASE_URL, min_size=2, max_size=20)
    await run_migrations(pool)
    redis_queue = RedisQueue.from_url(TEST_REDIS_URL)

    # Clean DB and Redis before each test for deterministic isolation
    async with pool.acquire() as conn:
        await conn.execute(
            "TRUNCATE TABLE dead_letter_jobs, job_dependencies, jobs, worker_heartbeats, recurring_schedules, email_otps, api_keys, users CASCADE"
        )
    await redis_queue.client.flushdb()

    repo = JobRepository(pool=pool, redis_queue=redis_queue)
    try:
        yield pool, redis_queue, repo
    finally:
        settings.environment = orig_env
        settings.enable_test_handlers = orig_test_flag
        settings.allow_private_network_urls = orig_allow_private
        settings.require_user_api_key = orig_req_user_key
        settings.allow_unauthenticated_admin = orig_open_admin
        settings.dev_auth_echo = orig_dev_echo
        settings.smtp_host = orig_smtp_host
        settings.api_key_pepper = orig_pepper
        settings.session_secret = orig_sess_secret
        settings.otp_secret = orig_otp_secret
        await redis_queue.close()
        await pool.close()


@pytest_asyncio.fixture
async def api_app(infra):
    pool, redis_queue, repo = infra
    app = create_app()
    app.state.pool = pool
    app.state.redis = redis_queue
    app.state.repo = repo
    return app
