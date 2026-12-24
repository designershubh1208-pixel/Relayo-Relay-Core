from __future__ import annotations

import os
from functools import lru_cache
from typing import Any
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_DISALLOWED_PLACEHOLDER_SECRETS = frozenset({
    "relayo-dev-pepper-change-in-production",
    "change-this-to-a-long-random-secret-in-azure",
    "changeme",
    "secret",
})
_NON_PRODUCTION_ENVS = frozenset({"development", "dev", "test", "local"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "production"
    database_url: str = "postgresql://scheduler:scheduler_pass@localhost:5432/task_scheduler"
    redis_url: str = "redis://localhost:6379/0"

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    api_key: str | None = None
    api_key_pepper: str | None = None
    session_secret: str | None = None
    otp_secret: str | None = None
    require_user_api_key: bool = True
    allow_unauthenticated_admin: bool = False
    rate_limit_per_min: int = 120
    allow_private_network_urls: bool = False
    otp_ttl_minutes: int = 10
    dev_auth_echo: bool = False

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
        "api_key_pepper",
        "session_secret",
        "otp_secret",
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
    def is_non_production(self) -> bool:
        return self.environment.strip().lower() in _NON_PRODUCTION_ENVS

    @property
    def should_echo_dev_auth(self) -> bool:
        return bool(self.dev_auth_echo and self.is_non_production)

    @property
    def allow_open_admin(self) -> bool:
        return bool(
            (not self.require_user_api_key)
            and self.allow_unauthenticated_admin
            and self.is_non_production
        )

    @staticmethod
    def _validate_secret_value(value: str | None, env_name: str, *, min_len: int = 1) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise RuntimeError(f"{env_name} must be configured and non-empty")
        if cleaned.lower() in _DISALLOWED_PLACEHOLDER_SECRETS:
            raise RuntimeError(f"{env_name} must not use a default placeholder value")
        if len(cleaned) < min_len:
            raise RuntimeError(f"{env_name} must be at least {min_len} characters in production")
        return cleaned

    def get_api_key_pepper(self) -> str:
        min_len = 1 if self.is_non_production else 16
        return self._validate_secret_value(self.api_key_pepper, "API_KEY_PEPPER", min_len=min_len)

    def get_session_secret(self) -> str:
        min_len = 1 if self.is_non_production else 16
        if self.session_secret is not None:
            return self._validate_secret_value(self.session_secret, "SESSION_SECRET", min_len=min_len)
        return self.get_api_key_pepper()

    def get_otp_secret(self) -> str:
        min_len = 1 if self.is_non_production else 16
        if self.otp_secret is not None:
            return self._validate_secret_value(self.otp_secret, "OTP_SECRET", min_len=min_len)
        return self.get_api_key_pepper()

    def validate_security_settings(self) -> None:
        if not self.is_non_production:
            if self.allow_unauthenticated_admin:
                raise RuntimeError("ALLOW_UNAUTHENTICATED_ADMIN cannot be enabled in production")
            if self.dev_auth_echo:
                raise RuntimeError("DEV_AUTH_ECHO cannot be enabled in production")
        self.get_api_key_pepper()
        self.get_session_secret()
        self.get_otp_secret()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
