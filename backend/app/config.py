from __future__ import annotations

import os
from functools import lru_cache
from typing import Any
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql://scheduler:scheduler_pass@localhost:5432/task_scheduler"
    redis_url: str = "redis://localhost:6379/0"

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001"
    api_key: str | None = None
    api_key_pepper: str = "relayo-dev-pepper-change-in-production"
    require_user_api_key: bool = False
    rate_limit_per_min: int = 120
    allow_private_network_urls: bool = False
    otp_ttl_minutes: int = 10
    dev_auth_echo: bool | None = None

    scheduler_poll_interval_sec: float = 0.25
    reaper_interval_sec: float = 2.0
    streams_metrics_interval_sec: float = 1.0

    worker_id: str = f"worker-{os.getpid()}"
    concurrency: int = 8
    heartbeat_interval_sec: int = 5
    lease_ttl_sec: int = 15
    worker_poll_interval_sec: float = 0.25

    base_backoff_sec: float = 1.0
    max_backoff_sec: float = 60.0
    default_max_retries: int = 3
    default_job_timeout_sec: float | None = None
    job_retention_days: int | None = None
    enable_test_handlers: bool = False
    webhook_secret: str | None = None

    # Real-world report storage & SMTP settings
    reports_dir: str = os.path.join(os.getcwd(), "data", "reports")
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "scheduler@localhost"
    smtp_use_tls: bool = True

    @field_validator(
        "api_key",
        "default_job_timeout_sec",
        "job_retention_days",
        "webhook_secret",
        "smtp_host",
        "smtp_user",
        "smtp_password",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def should_echo_dev_auth(self) -> bool:
        if self.dev_auth_echo is not None:
            return self.dev_auth_echo
        return not bool(self.smtp_host)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
