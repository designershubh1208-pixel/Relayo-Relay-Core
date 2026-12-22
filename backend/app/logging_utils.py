from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line structured JSON with required observability fields."""

    def __init__(self, service_name: str, worker_id: str | None = None) -> None:
        super().__init__()
        self.service_name = service_name
        self.worker_id = worker_id

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": getattr(record, "service", self.service_name),
            "worker_id": getattr(record, "worker_id", self.worker_id),
            "job_id": getattr(record, "job_id", None),
            "attempt": getattr(record, "attempt", None),
            "latency_ms": getattr(record, "latency_ms", None),
            "message": record.getMessage(),
        }
        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            payload.update(extra_fields)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(service_name: str, worker_id: str | None = None, level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(service_name)
    logger.setLevel(level)
    logger.propagate = False
    logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service_name=service_name, worker_id=worker_id))
    logger.addHandler(handler)
    return logger


def log_event(
    logger: logging.Logger,
    level: int,
    message: str,
    *,
    worker_id: str | None = None,
    job_id: str | None = None,
    attempt: int | None = None,
    latency_ms: float | None = None,
    **extra_fields: Any,
) -> None:
    logger.log(
        level,
        message,
        extra={
            "worker_id": worker_id,
            "job_id": job_id,
            "attempt": attempt,
            "latency_ms": round(latency_ms, 3) if latency_ms is not None else None,
            "extra_fields": extra_fields or None,
        },
    )
