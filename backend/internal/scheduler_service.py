from __future__ import annotations

import asyncio
import logging
import time

from backend.app.config import Settings
from backend.app.logging_utils import log_event
from backend.internal.queue import RedisQueue
from backend.internal.repository import JobRepository


class SchedulerService:
    """Runs delayed/retry promotion, lease expiration reclamation, and telemetry metrics publishing."""

    def __init__(
        self,
        repo: JobRepository,
        redis_queue: RedisQueue,
        settings: Settings,
        logger: logging.Logger,
    ) -> None:
        self.repo = repo
        self.redis = redis_queue
        self.settings = settings
        self.logger = logger
        self._stop_event = asyncio.Event()

    def request_stop(self) -> None:
        self._stop_event.set()

    async def _promoter_loop(self) -> None:
        while not self._stop_event.is_set():
            started = time.monotonic()
            try:
                spawned = await self.repo.trigger_due_schedules(limit=50)
                if spawned:
                    log_event(
                        self.logger,
                        logging.INFO,
                        f"Triggered {len(spawned)} recurring schedule job(s)",
                        spawned_count=len(spawned),
                    )
                promoted = await self.repo.promote_due_jobs(limit=200)
                if promoted:
                    elapsed_ms = (time.monotonic() - started) * 1000.0
                    log_event(
                        self.logger,
                        logging.INFO,
                        f"Promoted {len(promoted)} due job(s) to QUEUED",
                        latency_ms=elapsed_ms,
                        promoted_count=len(promoted),
                    )
            except Exception as exc:
                log_event(
                    self.logger,
                    logging.ERROR,
                    f"Promoter loop error: {exc}",
                )
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.settings.scheduler_poll_interval_sec,
                )
            except asyncio.TimeoutError:
                pass

    async def _reaper_loop(self) -> None:
        while not self._stop_event.is_set():
            started = time.monotonic()
            try:
                reclaimed = await self.repo.reclaim_expired_leases(
                    lease_ttl_sec=self.settings.lease_ttl_sec,
                    limit=100,
                )
                if reclaimed:
                    elapsed_ms = (time.monotonic() - started) * 1000.0
                    log_event(
                        self.logger,
                        logging.WARNING,
                        f"Reclaimed {len(reclaimed)} expired job lease(s)",
                        latency_ms=elapsed_ms,
                        reclaimed_count=len(reclaimed),
                    )
                if self.settings.job_retention_days:
                    pruned = await self.repo.prune_old_jobs(self.settings.job_retention_days)
                    if pruned:
                        log_event(
                            self.logger,
                            logging.INFO,
                            f"Pruned {pruned} expired job(s) older than {self.settings.job_retention_days}d",
                            pruned_count=pruned,
                        )
            except Exception as exc:
                log_event(
                    self.logger,
                    logging.ERROR,
                    f"Reaper loop error: {exc}",
                )
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.settings.reaper_interval_sec,
                )
            except asyncio.TimeoutError:
                pass

    async def _metrics_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                snapshot = await self.repo.get_metrics_snapshot()
                await self.redis.publish_event("metrics_snapshot", snapshot)
            except Exception as exc:
                log_event(
                    self.logger,
                    logging.ERROR,
                    f"Metrics loop error: {exc}",
                )
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.settings.streams_metrics_interval_sec,
                )
            except asyncio.TimeoutError:
                pass

    async def run(self) -> None:
        log_event(self.logger, logging.INFO, "Scheduler service started")
        tasks = [
            asyncio.create_task(self._promoter_loop(), name="scheduler-promoter"),
            asyncio.create_task(self._reaper_loop(), name="scheduler-reaper"),
            asyncio.create_task(self._metrics_loop(), name="scheduler-metrics"),
        ]
        try:
            await self._stop_event.wait()
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            log_event(self.logger, logging.INFO, "Scheduler service stopped cleanly")
