from __future__ import annotations

import asyncio
import json
import logging
import socket
import time
from uuid import UUID

import httpx

from backend.app.config import Settings
from backend.app.logging_utils import log_event
from backend.internal.handlers import JobContext, execute_job_handler, sign_webhook_payload
from backend.internal.queue import RedisQueue
from backend.internal.repository import JobRepository
from backend.internal.ssrf import safe_http_request


class WorkerService:
    """Async concurrent worker pool with Redis/DB heartbeats, lease renewal, and graceful shutdown."""

    def __init__(
        self,
        repo: JobRepository,
        redis_queue: RedisQueue | None,
        settings: Settings,
        logger: logging.Logger,
    ) -> None:
        self.repo = repo
        self.redis = redis_queue
        self.settings = settings
        self.logger = logger
        self.worker_id = settings.worker_id
        self._stop_event = asyncio.Event()
        self._active_jobs: dict[UUID, asyncio.Task[None]] = {}
        self._processed_count = 0
        self._failed_count = 0

    def request_stop(self) -> None:
        self._stop_event.set()

    async def _send_heartbeat(self, status: str = "ACTIVE") -> None:
        await self.repo.upsert_worker_heartbeat(
            worker_id=self.worker_id,
            status=status,
            concurrency=self.settings.concurrency,
            active_jobs=len(self._active_jobs),
            processed_count=self._processed_count,
            failed_count=self._failed_count,
            metadata={
                "hostname": socket.gethostname(),
                "lease_ttl_sec": self.settings.lease_ttl_sec,
            },
            ttl_sec=self.settings.lease_ttl_sec,
        )
        for job_id in list(self._active_jobs.keys()):
            await self.repo.refresh_job_lease(
                job_id=job_id,
                worker_id=self.worker_id,
                lease_ttl_sec=self.settings.lease_ttl_sec,
            )

    async def _heartbeat_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self._send_heartbeat(status="ACTIVE")
                if self.redis is not None:
                    await self.redis.publish_event(
                        "worker_heartbeat",
                        {
                            "worker_id": self.worker_id,
                            "status": "ACTIVE",
                            "active_jobs": len(self._active_jobs),
                            "concurrency": self.settings.concurrency,
                            "processed_count": self._processed_count,
                            "failed_count": self._failed_count,
                        },
                    )
            except Exception as exc:
                log_event(
                    self.logger,
                    logging.ERROR,
                    f"Heartbeat error: {exc}",
                    worker_id=self.worker_id,
                )

            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=float(self.settings.heartbeat_interval_sec),
                )
            except asyncio.TimeoutError:
                pass

    async def _deliver_callback(self, callback_url: str, payload: dict) -> None:
        try:
            raw_bytes = json.dumps(payload, default=str).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if self.settings.webhook_secret:
                headers["X-Webhook-Signature"] = sign_webhook_payload(raw_bytes, self.settings.webhook_secret)
            await safe_http_request(
                method="POST",
                url=callback_url,
                timeout=5.0,
                allow_private=self.settings.allow_private_network_urls,
                follow_redirects=False,
                content=raw_bytes,
                headers=headers,
            )
        except Exception as exc:
            log_event(
                self.logger,
                logging.WARNING,
                f"Callback webhook failed for {callback_url}: {exc}",
                worker_id=self.worker_id,
                job_id=payload.get("job_id"),
            )

    async def _execute_claimed_job(self, job: dict) -> None:
        job_id: UUID = job["id"]
        attempt: int = int(job["attempts"])
        timeout_sec: float | None = job.get("timeout_sec") or self.settings.default_job_timeout_sec
        callback_url: str | None = job.get("callback_url")
        started = time.monotonic()

        try:
            ctx = JobContext(
                job_id=str(job_id),
                job_type=job["job_type"],
                payload=job["payload"] or {},
                attempt=attempt,
                worker_id=self.worker_id,
                parent_results=job.get("parent_results") or {},
                user_id=str(job["user_id"]) if job.get("user_id") else None,
            )
            coro = execute_job_handler(ctx)
            if timeout_sec is not None:
                try:
                    result = await asyncio.wait_for(coro, timeout=timeout_sec)
                except asyncio.TimeoutError as exc:
                    raise TimeoutError(f"Job execution exceeded timeout of {timeout_sec}s") from exc
            else:
                result = await coro

            completed, unlocked = await self.repo.complete_job(job_id, self.worker_id, result)
            elapsed_ms = (time.monotonic() - started) * 1000.0
            if completed is not None:
                self._processed_count += 1
                log_event(
                    self.logger,
                    logging.INFO,
                    f"Completed job ({job['job_type']})",
                    worker_id=self.worker_id,
                    job_id=str(job_id),
                    attempt=attempt,
                    latency_ms=elapsed_ms,
                    unlocked_children=len(unlocked),
                )
                if callback_url:
                    await self._deliver_callback(
                        callback_url,
                        {
                            "job_id": str(job_id),
                            "job_type": job["job_type"],
                            "status": "COMPLETED",
                            "attempt": attempt,
                            "result": result,
                        },
                    )
        except asyncio.CancelledError:
            log_event(
                self.logger,
                logging.WARNING,
                "Job execution cancelled during shutdown",
                worker_id=self.worker_id,
                job_id=str(job_id),
                attempt=attempt,
            )
            raise
        except Exception as exc:
            elapsed_ms = (time.monotonic() - started) * 1000.0
            self._failed_count += 1
            updated = await self.repo.fail_job(
                job_id=job_id,
                worker_id=self.worker_id,
                error_message=str(exc),
                base_backoff_sec=self.settings.base_backoff_sec,
                max_backoff_sec=self.settings.max_backoff_sec,
            )
            new_status = updated["status"] if updated else "UNKNOWN"
            log_event(
                self.logger,
                logging.WARNING,
                f"Job failed -> {new_status}: {exc}",
                worker_id=self.worker_id,
                job_id=str(job_id),
                attempt=attempt,
                latency_ms=elapsed_ms,
            )
            if callback_url and new_status == "DEAD_LETTER":
                await self._deliver_callback(
                    callback_url,
                    {
                        "job_id": str(job_id),
                        "job_type": job["job_type"],
                        "status": "DEAD_LETTER",
                        "attempt": attempt,
                        "error": str(exc),
                    },
                )
        finally:
            self._active_jobs.pop(job_id, None)

    async def process_one_tick(self) -> bool:
        """Attempt to claim and execute one job fairly across tenant pools (returns True if claimed)."""
        preferred_id: str | None = None
        popped_uid: str | None = None
        if self.redis is not None:
            user_running, user_limits = await self.repo.get_user_running_and_limits()
            preferred_id, popped_uid = await self.redis.pop_ready_fair(
                user_running=user_running,
                user_limits=user_limits,
            )

        job = await self.repo.claim_job(
            worker_id=self.worker_id,
            lease_ttl_sec=self.settings.lease_ttl_sec,
            preferred_job_id=preferred_id,
        )
        if preferred_id is not None and (job is None or str(job["id"]) != preferred_id) and self.redis is not None:
            await self.repo.requeue_skipped_preferred_job(preferred_id, popped_uid)
        if job is None:
            return False

        job_id: UUID = job["id"]
        task = asyncio.create_task(self._execute_claimed_job(job), name=f"job-{job_id}")
        self._active_jobs[job_id] = task
        return True

    async def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                if len(self._active_jobs) >= self.settings.concurrency:
                    await asyncio.sleep(0.02)
                    continue

                claimed = await self.process_one_tick()
                if claimed:
                    continue
            except Exception as exc:
                log_event(
                    self.logger,
                    logging.ERROR,
                    f"Worker poll error: {exc}",
                    worker_id=self.worker_id,
                )

            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.settings.worker_poll_interval_sec,
                )
            except asyncio.TimeoutError:
                pass

    async def run(self) -> None:
        log_event(
            self.logger,
            logging.INFO,
            f"Worker service starting (concurrency={self.settings.concurrency})",
            worker_id=self.worker_id,
        )
        await self._send_heartbeat(status="ACTIVE")
        hb_task = asyncio.create_task(self._heartbeat_loop(), name="worker-heartbeat")
        loop_task = asyncio.create_task(self._worker_loop(), name="worker-poll")

        try:
            await self._stop_event.wait()
        finally:
            log_event(
                self.logger,
                logging.INFO,
                f"Worker draining {len(self._active_jobs)} in-flight job(s)",
                worker_id=self.worker_id,
            )
            try:
                await self._send_heartbeat(status="DRAINING")
            except Exception:
                pass

            loop_task.cancel()
            await asyncio.gather(loop_task, return_exceptions=True)

            if self._active_jobs:
                pending = list(self._active_jobs.values())
                done, not_done = await asyncio.wait(pending, timeout=10.0)
                for task in not_done:
                    task.cancel()
                if not_done:
                    await asyncio.gather(*not_done, return_exceptions=True)

            hb_task.cancel()
            await asyncio.gather(hb_task, return_exceptions=True)

            try:
                await self._send_heartbeat(status="DEAD")
            except Exception:
                pass
            log_event(self.logger, logging.INFO, "Worker service stopped cleanly", worker_id=self.worker_id)
