from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.internal.cron_utils import validate_cron_expression
from backend.internal.handlers import get_allowed_job_types, is_supported_job_type
from backend.internal.state_machine import JobStatus


class ErrorDetail(BaseModel):
    code: str
    message: str
    field: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class JobCreateRequest(BaseModel):
    job_type: str = Field(..., min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=5, ge=0, le=100)
    max_retries: int = Field(default=3, ge=0, le=50)
    run_at: datetime | None = None
    delay_seconds: float | None = Field(default=None, ge=0.0, le=86400.0 * 30)
    timeout_sec: float | None = Field(default=None, gt=0.0, le=86400.0)
    callback_url: str | None = Field(default=None, max_length=2000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=255)
    depends_on: list[UUID] = Field(default_factory=list)

    @field_validator("job_type")
    @classmethod
    def validate_job_type(cls, value: str) -> str:
        if not is_supported_job_type(value):
            allowed = ", ".join(get_allowed_job_types())
            raise ValueError(f"Unsupported job_type '{value}'. Allowed types: {allowed}")
        return value

    @field_validator("callback_url")
    @classmethod
    def validate_callback_url(cls, value: str | None) -> str | None:
        if value is not None and value.strip():
            v = value.strip()
            if not v.startswith(("http://", "https://")):
                raise ValueError("callback_url must start with http:// or https://")
            return v
        return None

    @field_validator("depends_on")
    @classmethod
    def deduplicate_deps(cls, value: list[UUID]) -> list[UUID]:
        seen: set[UUID] = set()
        deduped: list[UUID] = []
        for dep in value:
            if dep not in seen:
                seen.add(dep)
                deduped.append(dep)
        return deduped


class JobResponse(BaseModel):
    id: UUID
    job_type: str
    payload: dict[str, Any]
    status: JobStatus
    priority: int
    idempotency_key: str | None = None
    attempts: int
    max_retries: int
    timeout_sec: float | None = None
    callback_url: str | None = None
    run_at: datetime
    locked_by: str | None = None
    locked_at: datetime | None = None
    lease_expires_at: datetime | None = None
    last_error: str | None = None
    result: dict[str, Any] | None = None
    pending_deps_count: int
    depends_on: list[UUID] = Field(default_factory=list)
    children: list[UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    deduplicated: bool = False


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    limit: int
    offset: int


class WorkerResponse(BaseModel):
    worker_id: str
    status: str
    concurrency: int
    active_jobs: int
    processed_count: int
    failed_count: int
    metadata: dict[str, Any]
    last_heartbeat_at: datetime
    started_at: datetime
    is_alive_redis: bool = False


class DeadLetterJobResponse(BaseModel):
    id: UUID
    job_id: UUID
    job_type: str
    payload: dict[str, Any]
    error_message: str
    error_metadata: dict[str, Any]
    attempts: int
    failed_at: datetime
    replayed_at: datetime | None = None
    replay_count: int


class HealthResponse(BaseModel):
    status: str
    postgres: str
    redis: str
    timestamp: datetime


class DagNodeRequest(BaseModel):
    key: str = Field(..., min_length=1, max_length=100)
    job_type: str = Field(..., min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=5, ge=0, le=100)
    max_retries: int = Field(default=3, ge=0, le=50)
    delay_seconds: float | None = Field(default=None, ge=0.0, le=86400.0 * 30)
    timeout_sec: float | None = Field(default=None, gt=0.0, le=86400.0)
    depends_on: list[str] = Field(default_factory=list)

    @field_validator("job_type")
    @classmethod
    def validate_dag_job_type(cls, value: str) -> str:
        if not is_supported_job_type(value):
            allowed = ", ".join(get_allowed_job_types())
            raise ValueError(f"Unsupported job_type '{value}'. Allowed types: {allowed}")
        return value


class DagCreateRequest(BaseModel):
    nodes: list[DagNodeRequest] = Field(..., min_length=1, max_length=100)


class DagCreateResponse(BaseModel):
    nodes: dict[str, JobResponse]
    execution_order: list[str]


class ScheduleCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    cron_expr: str | None = Field(default=None, max_length=100)
    interval_seconds: int | None = Field(default=None, ge=5, le=86400 * 365)
    job_type: str = Field(..., min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=5, ge=0, le=100)
    max_retries: int = Field(default=3, ge=0, le=50)
    timeout_sec: float | None = Field(default=None, gt=0.0, le=86400.0)
    callback_url: str | None = Field(default=None, max_length=2000)
    enabled: bool = True

    @field_validator("job_type")
    @classmethod
    def validate_sched_job_type(cls, value: str) -> str:
        if not is_supported_job_type(value):
            allowed = ", ".join(get_allowed_job_types())
            raise ValueError(f"Unsupported job_type '{value}'. Allowed types: {allowed}")
        return value

    @model_validator(mode="after")
    def validate_schedule_timing(self) -> "ScheduleCreateRequest":
        if not self.cron_expr and not self.interval_seconds:
            raise ValueError("Provide either 'cron_expr' (e.g. '*/5 * * * *') or 'interval_seconds' (>= 5)")
        if self.cron_expr:
            validate_cron_expression(self.cron_expr)
        return self


class ScheduleResponse(BaseModel):
    id: UUID
    name: str
    cron_expr: str | None = None
    interval_seconds: int | None = None
    job_type: str
    payload: dict[str, Any]
    priority: int
    max_retries: int
    timeout_sec: float | None = None
    callback_url: str | None = None
    enabled: bool
    last_run_at: datetime | None = None
    next_run_at: datetime
    created_at: datetime
    updated_at: datetime


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Please provide a valid email address")
        return cleaned


class RegisterResponse(BaseModel):
    user_id: UUID
    name: str
    email: str
    key_preview: str | None = None
    delivery: str
    expires_in_minutes: int
    message: str
    verified: bool = False
    worker_slots: int = 3
    api_key: str | None = None
    session_token: str | None = None
    dev_otp: str | None = None
    dev_api_key: str | None = None


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_login_email(cls, value: str) -> str:
        return value.strip().lower()


class LoginResponse(BaseModel):
    user_id: UUID
    name: str
    email: str
    worker_slots: int
    workers_started_at: datetime | None = None
    session_token: str
    keys: list["ApiKeyItemResponse"] = Field(default_factory=list)


class VerifyOtpRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    otp: str = Field(..., min_length=6, max_length=6)

    @field_validator("email")
    @classmethod
    def normalize_verify_email(cls, value: str) -> str:
        return value.strip().lower()


class VerifyOtpResponse(BaseModel):
    verified: bool
    user_id: UUID
    name: str
    email: str
    key_preview: str | None = None
    worker_slots: int
    delivery: str = "verified"
    message: str = "Email verified! Open your Dashboard and generate a REC-... API key from API Keys when ready."
    session_token: str | None = None
    dev_api_key: str | None = None


class LoginOtpRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)

    @field_validator("email")
    @classmethod
    def validate_login_otp_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Please provide a valid email address")
        return cleaned


class LoginOtpResponse(BaseModel):
    user_id: UUID
    name: str
    email: str
    delivery: str
    expires_in_minutes: int
    message: str
    dev_otp: str | None = None


class VerifyLoginOtpRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    otp: str = Field(..., min_length=6, max_length=6)

    @field_validator("email")
    @classmethod
    def normalize_login_otp_email(cls, value: str) -> str:
        return value.strip().lower()


class AuthMeResponse(BaseModel):
    user_id: UUID | None = None
    name: str
    email: str | None = None
    key_preview: str | None = None
    worker_slots: int = 3
    workers_started_at: datetime | None = None
    active_keys_count: int = 0
    auth_type: str = "session"
    session_token: str | None = None


class VerifyKeyRequest(BaseModel):
    api_key: str | None = Field(default=None, min_length=8, max_length=64)


class VerifyKeyResponse(BaseModel):
    valid: bool
    user_id: UUID
    name: str
    email: str
    key_preview: str
    worker_slots: int
    workers_active: bool
    workers_started_at: datetime


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(default="Secondary API Key", min_length=1, max_length=100)


class ApiKeyItemResponse(BaseModel):
    id: UUID
    name: str
    key_preview: str
    activated_at: datetime | None = None
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class ApiKeyCreateResponse(ApiKeyItemResponse):
    raw_key: str
    message: str = "API key generated. Copy and save it now (shown once)."
