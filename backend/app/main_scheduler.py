from __future__ import annotations

import asyncio
import logging
import signal

from backend.app.config import get_settings
from backend.app.logging_utils import configure_logging, log_event
from backend.internal.db import init_db_pool, run_migrations
from backend.internal.queue import RedisQueue
from backend.internal.repository import JobRepository
from backend.internal.scheduler_service import SchedulerService


async def main() -> None:
    settings = get_settings()
    logger = configure_logging("scheduler")

    pool = await init_db_pool(settings.database_url)
    applied = await run_migrations(pool)
    if applied:
        log_event(logger, logging.INFO, f"Applied migrations: {applied}")

    redis_queue = RedisQueue.from_url(settings.redis_url)
    repo = JobRepository(pool=pool, redis_queue=redis_queue)
    service = SchedulerService(repo=repo, redis_queue=redis_queue, settings=settings, logger=logger)

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, service.request_stop)
        except NotImplementedError:
            # Windows ProactorEventLoop fallback
            signal.signal(sig, lambda *_args: service.request_stop())

    try:
        await service.run()
    finally:
        await redis_queue.close()
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
