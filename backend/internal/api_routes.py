from __future__ import annotations

import asyncio
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse

from backend.app.config import get_settings
from backend.app.logging_utils import log_event
from backend.internal.auth_utils import (
    create_session_token,
    generate_otp_code,
    generate_rec_api_key,
    hash_api_key,
    hash_otp,
    hash_password,
    is_rec_api_key_format,
    verify_password,
    verify_session_token,
)
from backend.internal.dag import CycleDetectedError
from backend.internal.handlers import get_allowed_job_types, send_otp_email
from backend.internal.models import (
    ApiKeyCreateRequest,
    ApiKeyCreateResponse,
    ApiKeyItemResponse,
    AuthMeResponse,
    DagCreateRequest,
    DagCreateResponse,
    DeadLetterJobResponse,
    HealthResponse,
    JobCreateRequest,
    JobListResponse,
    JobResponse,
    LoginOtpRequest,
    LoginOtpResponse,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    RegisterResponse,
    ScheduleCreateRequest,
    ScheduleResponse,
    VerifyKeyRequest,
    VerifyKeyResponse,
    VerifyLoginOtpRequest,
    VerifyOtpRequest,
    VerifyOtpResponse,
    WorkerResponse,
)
from backend.internal.queue import TELEMETRY_CHANNEL, RedisQueue
from backend.internal.repository import (
    InvalidOtpError,
    JobNotFoundError,
    JobRepository,
    JobStateConflictError,
    ParentJobNotFoundError,
)
from backend.internal.ssrf import SSRFBlockedError, validate_outbound_url
from backend.internal.state_machine import JobStatus


router = APIRouter()
logger = logging.getLogger("api")


@dataclass(frozen=True)
class AuthContext:
    user_id: UUID | None = None
    key_id: UUID | None = None
    email: str | None = None
    name: str | None = None
    key_preview: str | None = None
    worker_slots: int = 3
    is_admin: bool = False


def get_repo(request: Request) -> JobRepository:
    return request.app.state.repo


def get_redis(request: Request) -> RedisQueue:
    return request.app.state.redis


def _extract_candidate_key(
    x_api_key: str | None,
    authorization: str | None,
    api_key_q: str | None,
) -> str | None:
    candidate = x_api_key or api_key_q
    if not candidate and authorization and authorization.lower().startswith("bearer "):
        candidate = authorization[7:].strip()
    return candidate.strip() if candidate else None


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
    api_key_q: str | None = Query(default=None, alias="api_key"),
) -> AuthContext:
    settings = get_settings()
    candidate = _extract_candidate_key(x_api_key, authorization, api_key_q)
    repo: JobRepository = request.app.state.repo
    redis_queue: RedisQueue | None = getattr(request.app.state, "redis", None)

    if candidate and candidate.startswith("sess_"):
        uid_str = verify_session_token(candidate, settings.get_session_secret())
        if not uid_str:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_SESSION", "message": "Invalid or expired session token", "field": "Authorization"},
            )
        user = await repo.get_user_by_id(UUID(uid_str))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "UNAUTHORIZED", "message": "Session user no longer exists"},
            )
        if redis_queue is not None:
            allowed, _remaining = await redis_queue.check_rate_limit(
                f"sess:{uid_str}",
                settings.rate_limit_per_min,
            )
            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={
                        "code": "RATE_LIMITED",
                        "message": f"Rate limit exceeded ({settings.rate_limit_per_min} req/min)",
                        "field": "Authorization",
                    },
                )
        return AuthContext(
            user_id=user["id"],
            email=user["email"],
            name=user["name"],
            worker_slots=int(user.get("worker_slots", 3)),
            is_admin=False,
        )

    if candidate and candidate.startswith("REC-"):
        if not is_rec_api_key_format(candidate):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_API_KEY", "message": "Malformed REC API key", "field": "X-API-Key"},
            )
        key_hash = hash_api_key(candidate, settings.get_api_key_pepper())
        auth = await repo.authenticate_api_key(key_hash)
        if auth is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "code": "UNAUTHORIZED",
                    "message": "Invalid, unverified, or revoked REC API key",
                    "field": "X-API-Key",
                },
            )
        if redis_queue is not None:
            allowed, _remaining = await redis_queue.check_rate_limit(
                f"key:{auth['key_id']}",
                settings.rate_limit_per_min,
            )
            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={
                        "code": "RATE_LIMITED",
                        "message": f"Rate limit exceeded ({settings.rate_limit_per_min} req/min)",
                        "field": "X-API-Key",
                    },
                )
        return AuthContext(
            user_id=auth["user_id"],
            key_id=auth["key_id"],
            email=auth["email"],
            name=auth["name"],
            key_preview=auth["key_preview"],
            worker_slots=int(auth.get("worker_slots", 3)),
            is_admin=False,
        )

    expected = settings.api_key
    if expected:
        if not candidate or not secrets.compare_digest(candidate, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "UNAUTHORIZED", "message": "Invalid or missing API key", "field": "X-API-Key"},
            )
        return AuthContext(user_id=None, is_admin=True)

    if settings.allow_open_admin:
        return AuthContext(user_id=None, is_admin=True)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "UNAUTHORIZED", "message": "API key or session token required", "field": "X-API-Key"},
    )


@router.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check(request: Request) -> HealthResponse:
    pg_ok = "down"
    redis_ok = "down"
    try:
        async with request.app.state.pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        pg_ok = "ok"
    except Exception:
        pg_ok = "error"

    try:
        if await request.app.state.redis.ping():
            redis_ok = "ok"
    except Exception:
        redis_ok = "error"

    overall = "ok" if pg_ok == "ok" and redis_ok == "ok" else "degraded"
    return HealthResponse(
        status=overall,
        postgres=pg_ok,
        redis=redis_ok,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/api/v1/capabilities", tags=["observability"])
async def get_capabilities() -> dict:
    settings = get_settings()
    return {
        "engine_version": "1.0.0",
        "engine_name": "Relay Core",
        "job_types": get_allowed_job_types(),
        "auth_enabled": not settings.allow_open_admin,
        "require_user_api_key": bool(settings.require_user_api_key),
        "multi_tenant": True,
        "key_prefix": "REC-",
        "default_worker_slots": 3,
        "smtp_configured": bool(settings.smtp_host),
        "webhook_signing_enabled": bool(settings.webhook_secret),
    }


@router.post("/api/v1/auth/register", response_model=RegisterResponse, tags=["auth"])
async def register_user(
    payload: RegisterRequest,
    repo: JobRepository = Depends(get_repo),
    redis_queue: RedisQueue = Depends(get_redis),
) -> RegisterResponse:
    settings = get_settings()
    clean_email = payload.email.strip().lower()
    allowed, _ = await redis_queue.check_rate_limit(f"reg:{clean_email}", 20)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "RATE_LIMITED", "message": "Too many registration attempts. Try again in 1 minute."},
        )

    if not settings.smtp_host and not settings.should_echo_dev_auth:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "EMAIL_DELIVERY_NOT_CONFIGURED",
                "message": "Email verification service is not configured",
            },
        )

    otp_code = generate_otp_code()
    otp_hash = hash_otp(payload.email, otp_code, settings.get_otp_secret())
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.otp_ttl_minutes)

    if payload.password is not None:
        pw_hash = hash_password(payload.password)
        try:
            user_row = await repo.register_user_with_password(
                name=payload.name,
                email=payload.email,
                password_hash=pw_hash,
                otp_hash=otp_hash,
                otp_expires_at=expires_at,
            )
        except JobStateConflictError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "EMAIL_EXISTS", "message": str(exc), "field": "email"},
            ) from exc
    else:
        try:
            user_row = await repo.register_user_with_otp(
                name=payload.name,
                email=payload.email,
                otp_hash=otp_hash,
                otp_expires_at=expires_at,
            )
        except JobStateConflictError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "EMAIL_EXISTS", "message": str(exc), "field": "email"},
            ) from exc

    sent_smtp = False
    if settings.smtp_host:
        try:
            sent_smtp = await send_otp_email(
                to_email=payload.email,
                user_name=payload.name,
                otp_code=otp_code,
                ttl_minutes=settings.otp_ttl_minutes,
            )
        except Exception as exc:
            log_event(logger, logging.ERROR, f"Failed to send OTP email: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={"code": "EMAIL_DELIVERY_FAILED", "message": "Failed to send OTP email"},
            ) from exc

    log_event(
        logger,
        logging.INFO,
        f"Sent OTP to {payload.email} (delivery={'smtp' if sent_smtp else 'dev_console'})",
    )

    echo_dev = settings.should_echo_dev_auth and not sent_smtp
    return RegisterResponse(
        user_id=user_row["id"],
        name=user_row["name"],
        email=user_row["email"],
        delivery="smtp" if sent_smtp else "dev_console",
        expires_in_minutes=settings.otp_ttl_minutes,
        verified=False,
        message=(
            f"A 6-digit verification OTP has been sent to {payload.email}."
            if sent_smtp
            else "SMTP is not configured locally; dev preview OTP returned for local testing."
        ),
        dev_otp=otp_code if echo_dev else None,
    )


@router.post("/api/v1/auth/login", response_model=LoginResponse, tags=["auth"])
async def login_user(
    payload: LoginRequest,
    repo: JobRepository = Depends(get_repo),
    redis_queue: RedisQueue = Depends(get_redis),
) -> LoginResponse:
    settings = get_settings()
    allowed, _ = await redis_queue.check_rate_limit(f"login:{payload.email.strip().lower()}", 20)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "RATE_LIMITED", "message": "Too many sign-in attempts. Try again in 1 minute."},
        )

    user = await repo.get_user_by_email(payload.email)
    if (
        user is None
        or user.get("verified_at") is None
        or not verify_password(payload.password, user.get("password_hash"))
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password", "field": "password"},
        )

    sess_token = create_session_token(str(user["id"]), settings.get_session_secret())
    keys = await repo.list_user_api_keys(user["id"])
    return LoginResponse(
        user_id=user["id"],
        name=user["name"],
        email=user["email"],
        worker_slots=int(user.get("worker_slots", 3)),
        workers_started_at=user.get("workers_started_at"),
        session_token=sess_token,
        keys=[ApiKeyItemResponse(**k) for k in keys],
    )


@router.post("/api/v1/auth/verify-otp", response_model=VerifyOtpResponse, tags=["auth"])
async def verify_otp(
    payload: VerifyOtpRequest,
    repo: JobRepository = Depends(get_repo),
    redis_queue: RedisQueue = Depends(get_redis),
) -> VerifyOtpResponse:
    settings = get_settings()
    allowed, _ = await redis_queue.check_rate_limit(f"verify_otp:{payload.email.strip().lower()}", 20)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "RATE_LIMITED", "message": "Too many OTP verification attempts. Try again in 1 minute."},
        )
    otp_hash = hash_otp(payload.email, payload.otp, settings.get_otp_secret())
    try:
        user_row = await repo.verify_email_otp(
            email=payload.email,
            otp_hash=otp_hash,
        )
    except InvalidOtpError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_OTP", "message": str(exc), "field": "otp"},
        ) from exc

    sess_token = create_session_token(str(user_row["id"]), settings.get_session_secret())
    return VerifyOtpResponse(
        verified=True,
        user_id=user_row["id"],
        name=user_row["name"],
        email=user_row["email"],
        key_preview=None,
        worker_slots=int(user_row.get("worker_slots", 3)),
        delivery="verified",
        message="Email verified! Open your Dashboard and generate a REC-... API key from API Keys when ready to use the workers.",
        session_token=sess_token,
        dev_api_key=None,
    )


@router.post("/api/v1/auth/login-otp", response_model=LoginOtpResponse, tags=["auth"])
async def request_login_otp(
    payload: LoginOtpRequest,
    repo: JobRepository = Depends(get_repo),
    redis_queue: RedisQueue = Depends(get_redis),
) -> LoginOtpResponse:
    settings = get_settings()
    allowed, _ = await redis_queue.check_rate_limit(f"login_otp:{payload.email.strip().lower()}", 20)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "RATE_LIMITED", "message": "Too many login OTP requests. Try again in 1 minute."},
        )

    if not settings.smtp_host and not settings.should_echo_dev_auth:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "EMAIL_DELIVERY_NOT_CONFIGURED",
                "message": "Email login service is not configured",
            },
        )

    user = await repo.get_user_by_email(payload.email)
    if user is None or user.get("verified_at") is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "USER_NOT_FOUND",
                "message": "No account found for this email. Please register first.",
                "field": "email",
            },
        )

    otp_code = generate_otp_code()
    otp_hash = hash_otp(payload.email, otp_code, settings.get_otp_secret())
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.otp_ttl_minutes)
    await repo.create_login_otp(
        user_id=user["id"],
        otp_hash=otp_hash,
        otp_expires_at=expires_at,
    )

    sent_smtp = False
    if settings.smtp_host:
        try:
            sent_smtp = await send_otp_email(
                to_email=user["email"],
                user_name=user["name"],
                otp_code=otp_code,
                ttl_minutes=settings.otp_ttl_minutes,
                is_login=True,
            )
        except Exception as exc:
            log_event(logger, logging.ERROR, f"Failed to send login OTP email: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={"code": "EMAIL_DELIVERY_FAILED", "message": "Failed to send login OTP email"},
            ) from exc

    echo_dev = settings.should_echo_dev_auth and not sent_smtp
    return LoginOtpResponse(
        user_id=user["id"],
        name=user["name"],
        email=user["email"],
        delivery="smtp" if sent_smtp else "dev_console",
        expires_in_minutes=settings.otp_ttl_minutes,
        message=(
            f"A 6-digit login OTP has been sent to {user['email']}."
            if sent_smtp
            else "SMTP is not configured locally; dev login OTP returned for local testing."
        ),
        dev_otp=otp_code if echo_dev else None,
    )


@router.post("/api/v1/auth/verify-login-otp", response_model=LoginResponse, tags=["auth"])
async def verify_login_otp(
    payload: VerifyLoginOtpRequest,
    repo: JobRepository = Depends(get_repo),
    redis_queue: RedisQueue = Depends(get_redis),
) -> LoginResponse:
    settings = get_settings()
    allowed, _ = await redis_queue.check_rate_limit(f"verify_login_otp:{payload.email.strip().lower()}", 20)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "RATE_LIMITED", "message": "Too many OTP verification attempts. Try again in 1 minute."},
        )
    otp_hash = hash_otp(payload.email, payload.otp, settings.get_otp_secret())
    try:
        user_row = await repo.verify_login_otp(email=payload.email, otp_hash=otp_hash)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": str(exc), "field": "email"},
        ) from exc
    except InvalidOtpError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_OTP", "message": str(exc), "field": "otp"},
        ) from exc

    sess_token = create_session_token(str(user_row["id"]), settings.get_session_secret())
    keys = await repo.list_user_api_keys(user_row["id"])
    return LoginResponse(
        user_id=user_row["id"],
        name=user_row["name"],
        email=user_row["email"],
        worker_slots=int(user_row.get("worker_slots", 3)),
        workers_started_at=user_row.get("workers_started_at"),
        session_token=sess_token,
        keys=[ApiKeyItemResponse(**k) for k in keys],
    )


@router.get("/api/v1/auth/me", response_model=AuthMeResponse, tags=["auth"])
async def get_auth_me(
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> AuthMeResponse:
    if auth.user_id is None:
        return AuthMeResponse(
            user_id=None,
            name="Local Admin",
            email=None,
            key_preview=None,
            worker_slots=auth.worker_slots,
            workers_started_at=None,
            active_keys_count=0,
            auth_type="admin",
        )
    user = await repo.get_user_by_id(auth.user_id)
    active_count = await repo.count_active_user_api_keys(auth.user_id)
    settings = get_settings()
    refreshed_token = (
        create_session_token(str(auth.user_id), settings.get_session_secret())
        if auth.key_id is None
        else None
    )
    return AuthMeResponse(
        user_id=auth.user_id,
        name=(user["name"] if user else auth.name) or "Developer",
        email=(user["email"] if user else auth.email),
        key_preview=auth.key_preview,
        worker_slots=int(user.get("worker_slots", auth.worker_slots) if user else auth.worker_slots),
        workers_started_at=user.get("workers_started_at") if user else None,
        active_keys_count=active_count,
        auth_type="api_key" if auth.key_id is not None else "session",
        session_token=refreshed_token,
    )


@router.post("/api/v1/auth/verify-key", response_model=VerifyKeyResponse, tags=["auth"])
async def verify_key_and_start_workers(
    payload: VerifyKeyRequest,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
    repo: JobRepository = Depends(get_repo),
) -> VerifyKeyResponse:
    settings = get_settings()
    candidate = payload.api_key or _extract_candidate_key(x_api_key, authorization, None)
    if not candidate or not is_rec_api_key_format(candidate):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_API_KEY",
                "message": "Provide a valid REC-XXXXXXXXXXXX API key",
                "field": "api_key",
            },
        )

    key_hash = hash_api_key(candidate, settings.get_api_key_pepper())
    auth = await repo.authenticate_api_key(key_hash)
    if auth is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "UNAUTHORIZED",
                "message": "API key is invalid, not yet OTP-verified, or revoked",
                "field": "api_key",
            },
        )

    user_row = await repo.activate_user_workers(auth["user_id"], key_hash=key_hash)
    return VerifyKeyResponse(
        valid=True,
        user_id=auth["user_id"],
        name=auth["name"],
        email=auth["email"],
        key_preview=auth["key_preview"],
        worker_slots=int(user_row["worker_slots"]),
        workers_active=True,
        workers_started_at=user_row["workers_started_at"],
    )


@router.get("/api/v1/keys", response_model=list[ApiKeyItemResponse], tags=["keys"])
async def list_api_keys(
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> list[ApiKeyItemResponse]:
    if auth.user_id is None:
        return []
    rows = await repo.list_user_api_keys(auth.user_id)
    return [ApiKeyItemResponse(**r) for r in rows]


@router.post("/api/v1/keys", response_model=ApiKeyCreateResponse, status_code=status.HTTP_201_CREATED, tags=["keys"])
async def create_api_key(
    payload: ApiKeyCreateRequest,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> ApiKeyCreateResponse:
    if auth.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "TENANT_KEY_REQUIRED", "message": "Authenticate with a user account to manage keys"},
        )
    settings = get_settings()
    raw_key, key_hash, key_preview = generate_rec_api_key(settings.get_api_key_pepper())
    row = await repo.create_user_api_key(
        user_id=auth.user_id,
        name=payload.name,
        key_hash=key_hash,
        key_preview=key_preview,
    )
    await repo.activate_user_workers(auth.user_id)
    return ApiKeyCreateResponse(
        **row,
        raw_key=raw_key,
        message="API key generated. Copy and save it now (shown once).",
    )


@router.post("/api/v1/keys/{key_id}/revoke", response_model=ApiKeyItemResponse, tags=["keys"])
async def revoke_api_key(
    key_id: UUID,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> ApiKeyItemResponse:
    if auth.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "TENANT_KEY_REQUIRED", "message": "Authenticate with a REC-... user key to revoke keys"},
        )
    try:
        row = await repo.revoke_user_api_key(user_id=auth.user_id, key_id=key_id)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "API_KEY_NOT_FOUND", "message": str(exc), "field": "key_id"},
        ) from exc
    return ApiKeyItemResponse(**row)


@router.delete("/api/v1/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["keys"])
async def delete_revoke_api_key(
    key_id: UUID,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> Response:
    await revoke_api_key(key_id=key_id, auth=auth, repo=repo)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/metrics", tags=["observability"])
async def prometheus_metrics(
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> PlainTextResponse:
    if not auth.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED", "message": "Admin credentials required for cluster metrics"},
        )
    snap = await repo.get_metrics_snapshot()
    lines = [
        "# HELP task_scheduler_jobs_total Number of jobs grouped by status",
        "# TYPE task_scheduler_jobs_total gauge",
    ]
    for st, cnt in snap["status_counts"].items():
        lines.append(f'task_scheduler_jobs_total{{status="{st}"}} {cnt}')
    lines.extend([
        "# HELP task_scheduler_queue_depth Number of queued jobs ready for claiming",
        "# TYPE task_scheduler_queue_depth gauge",
        f"task_scheduler_queue_depth {snap['queue_depth']}",
        "# HELP task_scheduler_workers_active Number of active workers",
        "# TYPE task_scheduler_workers_active gauge",
        f"task_scheduler_workers_active {snap['workers'].get('ACTIVE', 0)}",
        "# HELP task_scheduler_workers_dead Number of dead workers",
        "# TYPE task_scheduler_workers_dead gauge",
        f"task_scheduler_workers_dead {snap['workers'].get('DEAD', 0)}",
        "# HELP task_scheduler_throughput_per_sec Recent job completions per second",
        "# TYPE task_scheduler_throughput_per_sec gauge",
        f"task_scheduler_throughput_per_sec {snap['throughput_per_sec']}",
        "# HELP task_scheduler_dlq_total Number of jobs in dead-letter queue",
        "# TYPE task_scheduler_dlq_total gauge",
        f"task_scheduler_dlq_total {snap['dlq_count']}",
    ])
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")


async def _ensure_active_worker_key(auth: AuthContext, repo: JobRepository) -> None:
    """When authenticated via dashboard session (not an active REC key), require >=1 active API key to run workers."""
    if auth.user_id is not None and auth.key_id is None:
        if await repo.count_active_user_api_keys(auth.user_id) == 0:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "NO_ACTIVE_API_KEY",
                    "message": "No active REC-... API key. Generate a new API key in the API Keys tab to use the worker.",
                },
            )


@router.post("/api/v1/jobs", response_model=JobResponse, tags=["jobs"])
async def create_job(
    payload: JobCreateRequest,
    response: Response,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> JobResponse:
    await _ensure_active_worker_key(auth, repo)
    settings = get_settings()
    if payload.callback_url:
        try:
            await validate_outbound_url(payload.callback_url, allow_private=settings.allow_private_network_urls)
        except SSRFBlockedError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "SSRF_BLOCKED", "message": str(exc), "field": "callback_url"},
            ) from exc

    try:
        job_dict, deduplicated = await repo.create_job(payload, user_id=auth.user_id)
    except ParentJobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PARENT_JOB_NOT_FOUND", "message": str(exc), "field": "depends_on"},
        ) from exc
    except CycleDetectedError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CYCLE_DETECTED", "message": str(exc), "field": "depends_on"},
        ) from exc

    response.status_code = status.HTTP_200_OK if deduplicated else status.HTTP_202_ACCEPTED
    return JobResponse(**job_dict)


@router.post("/api/v1/jobs/{job_id}/cancel", response_model=JobResponse, tags=["jobs"])
async def cancel_job(
    job_id: UUID,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> JobResponse:
    try:
        job_dict = await repo.cancel_job(job_id, user_id=auth.user_id)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": str(exc), "field": "job_id"},
        ) from exc
    except JobStateConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "INVALID_JOB_STATE", "message": str(exc), "field": "status"},
        ) from exc
    return JobResponse(**job_dict)


@router.post("/api/v1/dags", response_model=DagCreateResponse, status_code=status.HTTP_202_ACCEPTED, tags=["dag"])
async def create_dag(
    payload: DagCreateRequest,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> DagCreateResponse:
    await _ensure_active_worker_key(auth, repo)
    try:
        nodes_map, order = await repo.create_dag(payload, user_id=auth.user_id)
    except ParentJobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PARENT_NODE_NOT_FOUND", "message": "DAG node depends_on an unknown key", "field": "nodes"},
        ) from exc
    except CycleDetectedError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CYCLE_DETECTED", "message": str(exc), "field": "nodes"},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_DAG", "message": str(exc), "field": "nodes"},
        ) from exc

    return DagCreateResponse(
        nodes={k: JobResponse(**v) for k, v in nodes_map.items()},
        execution_order=order,
    )


@router.get("/api/v1/jobs", response_model=JobListResponse, tags=["jobs"])
async def list_jobs(
    status_filter: JobStatus | None = Query(default=None, alias="status"),
    job_type: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> JobListResponse:
    items, total = await repo.list_jobs(
        status=status_filter.value if status_filter else None,
        job_type=job_type,
        search=search,
        user_id=auth.user_id,
        limit=limit,
        offset=offset,
    )
    return JobListResponse(
        items=[JobResponse(**item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/api/v1/jobs/{job_id}", response_model=JobResponse, tags=["jobs"])
async def get_job(
    job_id: UUID,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> JobResponse:
    try:
        job_dict = await repo.get_job(job_id, user_id=auth.user_id)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": str(exc), "field": "job_id"},
        ) from exc
    return JobResponse(**job_dict)


@router.get("/api/v1/reports/{filename}", tags=["reports"])
async def download_report(
    filename: str,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> FileResponse:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_FILENAME", "message": "Invalid report filename", "field": "filename"},
        )
    reports_root = Path(get_settings().reports_dir).resolve()
    target: Path | None = None

    if auth.user_id is not None:
        tenant_root = (reports_root / str(auth.user_id)).resolve()
        tenant_target = (tenant_root / filename).resolve()
        if tenant_target.parent == tenant_root and tenant_target.is_file():
            target = tenant_target
        else:
            legacy_target = (reports_root / filename).resolve()
            if (
                legacy_target.parent == reports_root
                and legacy_target.is_file()
                and await repo.user_owns_report(user_id=auth.user_id, filename=filename)
            ):
                target = legacy_target
    else:
        flat_target = (reports_root / filename).resolve()
        if flat_target.parent == reports_root and flat_target.is_file():
            target = flat_target

    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REPORT_NOT_FOUND", "message": f"Report '{filename}' not found", "field": "filename"},
        )
    media = "application/json" if filename.endswith(".json") else "text/csv"
    return FileResponse(path=str(target), filename=filename, media_type=media)


@router.get("/api/v1/schedules", response_model=list[ScheduleResponse], tags=["schedules"])
async def list_schedules(
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> list[ScheduleResponse]:
    rows = await repo.list_schedules(user_id=auth.user_id)
    return [ScheduleResponse(**r) for r in rows]


@router.post("/api/v1/schedules", response_model=ScheduleResponse, status_code=status.HTTP_201_CREATED, tags=["schedules"])
async def create_schedule(
    payload: ScheduleCreateRequest,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> ScheduleResponse:
    await _ensure_active_worker_key(auth, repo)
    settings = get_settings()
    if payload.callback_url:
        try:
            await validate_outbound_url(payload.callback_url, allow_private=settings.allow_private_network_urls)
        except SSRFBlockedError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "SSRF_BLOCKED", "message": str(exc), "field": "callback_url"},
            ) from exc

    try:
        row = await repo.create_schedule(payload, user_id=auth.user_id)
    except JobStateConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SCHEDULE_CONFLICT", "message": str(exc), "field": "name"},
        ) from exc
    return ScheduleResponse(**row)


@router.patch("/api/v1/schedules/{schedule_id}/toggle", response_model=ScheduleResponse, tags=["schedules"])
async def toggle_schedule(
    schedule_id: UUID,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> ScheduleResponse:
    try:
        row = await repo.toggle_schedule(schedule_id, user_id=auth.user_id)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SCHEDULE_NOT_FOUND", "message": str(exc), "field": "schedule_id"},
        ) from exc
    return ScheduleResponse(**row)


@router.delete("/api/v1/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["schedules"])
async def delete_schedule(
    schedule_id: UUID,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> Response:
    try:
        await repo.delete_schedule(schedule_id, user_id=auth.user_id)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SCHEDULE_NOT_FOUND", "message": str(exc), "field": "schedule_id"},
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/v1/workers", response_model=list[WorkerResponse], tags=["workers"])
async def list_workers(
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> list[WorkerResponse]:
    workers = await repo.list_workers(user_id=auth.user_id)
    return [WorkerResponse(**w) for w in workers]


@router.get("/api/v1/dlq", response_model=list[DeadLetterJobResponse], tags=["dlq"])
async def list_dlq(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> list[DeadLetterJobResponse]:
    entries = await repo.list_dlq(limit=limit, offset=offset, user_id=auth.user_id)
    return [DeadLetterJobResponse(**entry) for entry in entries]


@router.delete("/api/v1/dlq/{target_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["dlq"])
async def delete_dlq_entry(
    target_id: UUID,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> Response:
    try:
        await repo.delete_dlq_entry(target_id, user_id=auth.user_id)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DLQ_JOB_NOT_FOUND", "message": str(exc), "field": "id"},
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/api/v1/dlq/{target_id}/replay", response_model=JobResponse, tags=["dlq"])
async def replay_dlq_job(
    target_id: UUID,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> JobResponse:
    try:
        job_dict = await repo.replay_dlq_job(target_id, user_id=auth.user_id)
    except JobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DLQ_JOB_NOT_FOUND", "message": str(exc), "field": "id"},
        ) from exc
    except JobStateConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "INVALID_JOB_STATE", "message": str(exc), "field": "status"},
        ) from exc
    return JobResponse(**job_dict)


@router.get("/api/v1/metrics", tags=["observability"])
async def get_metrics(
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
) -> dict:
    return await repo.get_metrics_snapshot(user_id=auth.user_id)


@router.get("/api/v1/stream", tags=["observability"])
async def telemetry_stream(
    request: Request,
    auth: AuthContext = Depends(require_api_key),
    repo: JobRepository = Depends(get_repo),
    redis_queue: RedisQueue = Depends(get_redis),
) -> StreamingResponse:
    tenant_uid = str(auth.user_id) if auth.user_id is not None else None

    async def event_generator():
        pubsub = redis_queue.client.pubsub()
        await pubsub.subscribe(TELEMETRY_CHANNEL)
        try:
            initial = await repo.get_metrics_snapshot(user_id=auth.user_id)
            yield f"event: metrics_snapshot\ndata: {json.dumps(initial, default=str)}\n\n"

            last_snapshot = asyncio.get_running_loop().time()
            while True:
                if await request.is_disconnected():
                    break

                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.5)
                if message and message.get("data"):
                    raw = message["data"]
                    try:
                        parsed = json.loads(raw)
                        evt_type = parsed.get("type", "telemetry")
                        evt_uid = (parsed.get("data") or {}).get("user_id")
                        if tenant_uid is None or evt_uid == tenant_uid:
                            yield f"event: {evt_type}\ndata: {json.dumps(parsed, default=str)}\n\n"
                    except json.JSONDecodeError:
                        if tenant_uid is None:
                            yield f"data: {raw}\n\n"

                now = asyncio.get_running_loop().time()
                if now - last_snapshot >= 1.5:
                    last_snapshot = now
                    snapshot = await repo.get_metrics_snapshot(user_id=auth.user_id)
                    yield f"event: metrics_snapshot\ndata: {json.dumps(snapshot, default=str)}\n\n"
        finally:
            await pubsub.unsubscribe(TELEMETRY_CHANNEL)
            await pubsub.aclose()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
