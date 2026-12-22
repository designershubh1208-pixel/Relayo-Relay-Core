from __future__ import annotations

import asyncio
import csv
import hashlib
import hmac
import json
import smtplib
import time
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

from backend.app.config import get_settings
from backend.internal.ssrf import safe_http_request


@dataclass(frozen=True)
class JobContext:
    job_id: str
    job_type: str
    payload: dict[str, Any]
    attempt: int
    worker_id: str
    parent_results: dict[str, Any] = field(default_factory=dict)


HandlerFn = Callable[[JobContext], Awaitable[dict[str, Any]]]


def sign_webhook_payload(raw_bytes: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def handle_send_webhook(ctx: JobContext) -> dict[str, Any]:
    url = str(ctx.payload.get("url", "")).strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"Invalid webhook URL '{url}': must start with http:// or https://")

    method = str(ctx.payload.get("method", "POST")).upper()
    headers = dict(ctx.payload.get("headers") or {})
    timeout = float(ctx.payload.get("timeout_sec", 10.0))
    body = ctx.payload.get("body", {"job_id": ctx.job_id, "parent_results": ctx.parent_results})

    raw_bytes = json.dumps(body, default=str).encode("utf-8")
    headers.setdefault("Content-Type", "application/json")
    secret = ctx.payload.get("secret") or get_settings().webhook_secret
    if secret:
        headers["X-Webhook-Signature"] = sign_webhook_payload(raw_bytes, str(secret))

    started = time.perf_counter()
    resp = await safe_http_request(
        method=method,
        url=url,
        timeout=timeout,
        allow_private=get_settings().allow_private_network_urls,
        follow_redirects=False,
        content=raw_bytes,
        headers=headers,
    )
    resp.raise_for_status()
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    return {
        "delivered": True,
        "url": url,
        "method": method,
        "status_code": resp.status_code,
        "latency_ms": latency_ms,
        "signed": bool(secret),
        "response_preview": resp.text[:500],
    }


async def handle_http_request(ctx: JobContext) -> dict[str, Any]:
    url = str(ctx.payload.get("url", "")).strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("Payload 'url' must start with http:// or https://")

    method = str(ctx.payload.get("method", "GET")).upper()
    headers = dict(ctx.payload.get("headers") or {})
    params = ctx.payload.get("params")
    json_body = ctx.payload.get("json") or ctx.payload.get("body")
    timeout = float(ctx.payload.get("timeout_sec", 15.0))
    expected_statuses = ctx.payload.get("expected_statuses")

    started = time.perf_counter()
    resp = await safe_http_request(
        method=method,
        url=url,
        timeout=timeout,
        allow_private=get_settings().allow_private_network_urls,
        follow_redirects=True,
        headers=headers,
        params=params,
        json=json_body if method in ("POST", "PUT", "PATCH", "DELETE") and json_body is not None else None,
    )
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

    if expected_statuses:
        if resp.status_code not in [int(s) for s in expected_statuses]:
            raise RuntimeError(f"HTTP {resp.status_code} not in expected_statuses {expected_statuses}: {resp.text[:300]}")
    else:
        resp.raise_for_status()

    parsed_json: Any = None
    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type.lower():
        try:
            parsed_json = resp.json()
        except ValueError:
            parsed_json = None

    return {
        "url": str(resp.url),
        "method": method,
        "status_code": resp.status_code,
        "latency_ms": latency_ms,
        "json": parsed_json,
        "body_preview": None if parsed_json is not None else resp.text[:1000],
    }


def _send_smtp_sync(
    *,
    host: str,
    port: int,
    user: str | None,
    password: str | None,
    use_tls: bool,
    sender: str,
    recipient: str,
    subject: str,
    body_text: str,
    html_body: str | None,
) -> None:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body_text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    with smtplib.SMTP(host, port, timeout=15) as server:
        if use_tls:
            server.starttls()
        if user and password:
            server.login(user, password)
        server.send_message(msg)


async def send_otp_email(
    *,
    to_email: str,
    user_name: str,
    otp_code: str,
    ttl_minutes: int = 10,
) -> bool:
    """Email #1: Send 6-digit verification OTP to the user's email address."""
    settings = get_settings()
    if not settings.smtp_host:
        return False

    subject = "Your Relayo Verification Code (OTP)"
    body_text = (
        f"Hi {user_name},\n\n"
        f"Your Relayo verification OTP is: {otp_code}\n\n"
        f"This code expires in {ttl_minutes} minutes.\n"
        f"Once verified, we will send a second email containing your unique Relay Core API key.\n"
    )
    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #20292e; max-width: 560px; margin: 0 auto; padding: 24px; border: 1px solid #dce1e3; border-radius: 12px;">
      <h2 style="margin: 0 0 12px; color: #111111;">Relayo</h2>
      <p style="margin: 0 0 16px; color: #56636b;">Hi {user_name}, enter this One-Time Password on the verification page to confirm your email address.</p>
      <div style="background: #f8faf9; border: 1px solid #dce1e3; border-radius: 10px; padding: 18px; margin-bottom: 16px; text-align: center;">
        <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.1em; color: #385b70;">Verification OTP</div>
        <div style="font-family: ui-monospace, monospace; font-size: 32px; font-weight: 700; letter-spacing: 0.2em; color: #111111; margin-top: 8px;">{otp_code}</div>
        <div style="font-size: 12px; color: #56636b; margin-top: 8px;">Expires in {ttl_minutes} minutes</div>
      </div>
      <p style="font-size: 12px; color: #56636b; margin: 0;">After OTP verification succeeds, we will email your unique REC-XXXXXXXXXXXX API key.</p>
    </div>
    """

    await asyncio.to_thread(
        _send_smtp_sync,
        host=settings.smtp_host,
        port=settings.smtp_port,
        user=settings.smtp_user,
        password=settings.smtp_password,
        use_tls=settings.smtp_use_tls,
        sender=settings.smtp_from,
        recipient=to_email,
        subject=subject,
        body_text=body_text,
        html_body=html_body,
    )
    return True


async def send_api_key_email(
    *,
    to_email: str,
    user_name: str,
    raw_api_key: str,
) -> bool:
    """Email #2: Send the newly generated REC-XXXXXXXXXXXX API key after OTP verification."""
    settings = get_settings()
    if not settings.smtp_host:
        return False

    subject = "Your Relayo Relay Core API Key"
    body_text = (
        f"Hi {user_name},\n\n"
        f"Your email is verified! Here is your unique Relay Core API Key:\n\n"
        f"{raw_api_key}\n\n"
        f"Next steps:\n"
        f"1. Paste this API key into the Relayo Control Plane popup and press Enter.\n"
        f"2. Relay Core will verify your key and activate your 3 dedicated worker slots.\n\n"
        f"Keep this key private—we only store its cryptographic hash.\n"
    )
    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #20292e; max-width: 560px; margin: 0 auto; padding: 24px; border: 1px solid #dce1e3; border-radius: 12px;">
      <h2 style="margin: 0 0 12px; color: #111111;">Relayo</h2>
      <p style="margin: 0 0 16px; color: #56636b;">Hi {user_name}, your email is verified. Use the API key below to connect your Control Plane and authenticate API requests.</p>
      <div style="background: #202b32; border-radius: 10px; padding: 18px; color: #e8eef0; margin-bottom: 16px;">
        <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.1em; color: #c5d3d9;">Your Relay Core API Key</div>
        <div style="font-family: ui-monospace, monospace; font-size: 18px; font-weight: 700; margin-top: 8px; word-break: break-all;">{raw_api_key}</div>
      </div>
      <p style="font-size: 12px; color: #56636b; margin: 0;">Paste this key into the Control Plane connection popup and press <strong>Enter</strong> to start your 3 dedicated workers.</p>
    </div>
    """

    await asyncio.to_thread(
        _send_smtp_sync,
        host=settings.smtp_host,
        port=settings.smtp_port,
        user=settings.smtp_user,
        password=settings.smtp_password,
        use_tls=settings.smtp_use_tls,
        sender=settings.smtp_from,
        recipient=to_email,
        subject=subject,
        body_text=body_text,
        html_body=html_body,
    )
    return True


async def handle_send_email(ctx: JobContext) -> dict[str, Any]:
    recipient = str(ctx.payload.get("to", "")).strip()
    subject = str(ctx.payload.get("subject", "")).strip()
    body_text = str(ctx.payload.get("body", ""))
    html_body = ctx.payload.get("html")

    if not recipient or "@" not in recipient:
        raise ValueError("Payload 'to' must be a valid email address")
    if not subject:
        raise ValueError("Payload 'subject' must not be empty")

    settings = get_settings()
    if not settings.smtp_host:
        raise RuntimeError(
            "SMTP_HOST is not configured. Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM in environment."
        )

    await asyncio.to_thread(
        _send_smtp_sync,
        host=settings.smtp_host,
        port=settings.smtp_port,
        user=settings.smtp_user,
        password=settings.smtp_password,
        use_tls=settings.smtp_use_tls,
        sender=str(ctx.payload.get("from", settings.smtp_from)),
        recipient=recipient,
        subject=subject,
        body_text=body_text,
        html_body=str(html_body) if html_body else None,
    )
    return {"sent": True, "to": recipient, "subject": subject}


def _write_report_file(
    *,
    reports_dir: Path,
    job_id: str,
    report_name: str,
    fmt: str,
    data_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in report_name)[:60] or "report"
    ext = "json" if fmt.lower() == "json" else "csv"
    filename = f"{safe_name}_{job_id[:8]}.{ext}"
    out_path = reports_dir / filename

    if ext == "json":
        content_bytes = json.dumps(data_rows, indent=2, default=str).encode("utf-8")
        out_path.write_bytes(content_bytes)
    else:
        fieldnames: list[str] = []
        seen: set[str] = set()
        for r in data_rows:
            for k in r.keys():
                if k not in seen:
                    seen.add(k)
                    fieldnames.append(k)
        with out_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames or ["empty"])
            writer.writeheader()
            for r in data_rows:
                writer.writerow(r)
        content_bytes = out_path.read_bytes()

    checksum = hashlib.sha256(content_bytes).hexdigest()
    return {
        "report_name": report_name,
        "format": ext,
        "filename": filename,
        "download_url": f"/api/v1/reports/{filename}",
        "rows_processed": len(data_rows),
        "bytes_written": len(content_bytes),
        "checksum": checksum,
    }


async def handle_generate_report(ctx: JobContext) -> dict[str, Any]:
    report_name = str(ctx.payload.get("report_name", "report"))
    fmt = str(ctx.payload.get("format", "csv"))
    records = ctx.payload.get("records")
    source_url = ctx.payload.get("source_url")

    data_rows: list[dict[str, Any]] | None = None
    if isinstance(records, list) and len(records) > 0:
        data_rows = [r if isinstance(r, dict) else {"value": r} for r in records]
    elif isinstance(source_url, str) and source_url.startswith(("http://", "https://")):
        timeout = float(ctx.payload.get("timeout_sec", 15.0))
        resp = await safe_http_request(
            method="GET",
            url=source_url,
            timeout=timeout,
            allow_private=get_settings().allow_private_network_urls,
            follow_redirects=True,
            headers=dict(ctx.payload.get("headers") or {}),
        )
        resp.raise_for_status()
        fetched = resp.json()
        if isinstance(fetched, list):
            data_rows = [r if isinstance(r, dict) else {"value": r} for r in fetched]
        elif isinstance(fetched, dict):
            nested = next((v for v in fetched.values() if isinstance(v, list)), None)
            data_rows = (
                [r if isinstance(r, dict) else {"value": r} for r in nested]
                if nested is not None
                else [fetched]
            )
    elif ctx.parent_results:
        data_rows = [
            {"parent_job_id": pid, **(res if isinstance(res, dict) else {"result": res})}
            for pid, res in ctx.parent_results.items()
        ]

    if not data_rows:
        raise ValueError(
            "generate_report requires non-empty 'records' list, 'source_url' returning JSON, or upstream DAG parent_results"
        )

    settings = get_settings()
    return await asyncio.to_thread(
        _write_report_file,
        reports_dir=Path(settings.reports_dir),
        job_id=ctx.job_id,
        report_name=report_name,
        fmt=fmt,
        data_rows=data_rows,
    )


def _cpu_burn_sync(iterations: int, rounds: int) -> dict[str, Any]:
    started = time.perf_counter()
    digest = b"task-scheduler-cpu-compute"
    for r in range(rounds):
        digest = hashlib.pbkdf2_hmac("sha256", digest, f"round-{r}".encode("utf-8"), iterations)
    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
    return {
        "iterations": iterations,
        "rounds": rounds,
        "cpu_time_ms": elapsed_ms,
        "digest_hex": digest.hex()[:32],
    }


async def handle_cpu_heavy_task(ctx: JobContext) -> dict[str, Any]:
    iterations = min(max(int(ctx.payload.get("iterations", 150_000)), 1_000), 2_000_000)
    rounds = min(max(int(ctx.payload.get("rounds", 4)), 1), 50)
    res = await asyncio.to_thread(_cpu_burn_sync, iterations, rounds)
    res["worker_id"] = ctx.worker_id
    return res


async def handle_pipeline_step(ctx: JobContext) -> dict[str, Any]:
    step_name = str(ctx.payload.get("step_name", "step"))
    url = ctx.payload.get("url")
    if isinstance(url, str) and url.startswith(("http://", "https://")):
        method = str(ctx.payload.get("method", "POST")).upper()
        timeout = float(ctx.payload.get("timeout_sec", 15.0))
        headers = dict(ctx.payload.get("headers") or {})
        body = {
            "job_id": ctx.job_id,
            "step_name": step_name,
            "payload": ctx.payload.get("data", {}),
            "parent_results": ctx.parent_results,
        }
        resp = await safe_http_request(
            method=method,
            url=url,
            timeout=timeout,
            allow_private=get_settings().allow_private_network_urls,
            follow_redirects=False,
            json=body,
            headers=headers,
        )
        resp.raise_for_status()
        out: Any = resp.json() if "application/json" in resp.headers.get("content-type", "").lower() else resp.text[:500]
        return {
            "step_name": step_name,
            "status_code": resp.status_code,
            "output": out,
            "worker_id": ctx.worker_id,
        }

    return {
        "step_name": step_name,
        "stage": ctx.payload.get("stage", 1),
        "parent_count": len(ctx.parent_results),
        "parent_keys": list(ctx.parent_results.keys()),
        "completed_at_epoch": round(time.time(), 4),
        "worker_id": ctx.worker_id,
    }


# Test-only handlers (only enabled when ENABLE_TEST_HANDLERS=true)
async def _test_flaky_api_call(ctx: JobContext) -> dict[str, Any]:
    fail_times = int(ctx.payload.get("fail_times", 2))
    if ctx.attempt <= fail_times:
        raise RuntimeError(f"Transient failure (attempt {ctx.attempt} <= fail_times {fail_times})")
    return {"status": "recovered", "succeeded_on_attempt": ctx.attempt, "fail_times": fail_times}


async def _test_poison_pill_job(ctx: JobContext) -> dict[str, Any]:
    reason = str(ctx.payload.get("reason", "Fatal test failure"))
    raise RuntimeError(f"Poison pill failure on attempt {ctx.attempt}: {reason}")


async def _test_sleep_heartbeat(ctx: JobContext) -> dict[str, Any]:
    sleep_seconds = float(ctx.payload.get("sleep_seconds", 5.0))
    started = time.monotonic()
    remaining = max(0.0, sleep_seconds)
    while remaining > 0:
        chunk = min(0.5, remaining)
        await asyncio.sleep(chunk)
        remaining -= chunk
    return {"slept_seconds": round(time.monotonic() - started, 3), "worker_id": ctx.worker_id}


PRODUCTION_HANDLER_REGISTRY: dict[str, HandlerFn] = {
    "send_webhook": handle_send_webhook,
    "http_request": handle_http_request,
    "send_email": handle_send_email,
    "generate_report": handle_generate_report,
    "cpu_heavy_task": handle_cpu_heavy_task,
    "pipeline_step": handle_pipeline_step,
}

TEST_HANDLER_REGISTRY: dict[str, HandlerFn] = {
    "flaky_api_call": _test_flaky_api_call,
    "poison_pill_job": _test_poison_pill_job,
    "sleep_heartbeat_test": _test_sleep_heartbeat,
}

SUPPORTED_JOB_TYPES: frozenset[str] = frozenset(PRODUCTION_HANDLER_REGISTRY.keys())


def is_supported_job_type(job_type: str) -> bool:
    if job_type in PRODUCTION_HANDLER_REGISTRY:
        return True
    if get_settings().enable_test_handlers and job_type in TEST_HANDLER_REGISTRY:
        return True
    return False


def get_allowed_job_types() -> list[str]:
    names = set(PRODUCTION_HANDLER_REGISTRY.keys())
    if get_settings().enable_test_handlers:
        names.update(TEST_HANDLER_REGISTRY.keys())
    return sorted(names)


async def execute_job_handler(ctx: JobContext) -> dict[str, Any]:
    handler = PRODUCTION_HANDLER_REGISTRY.get(ctx.job_type)
    if handler is None and get_settings().enable_test_handlers:
        handler = TEST_HANDLER_REGISTRY.get(ctx.job_type)
    if handler is None:
        raise ValueError(f"No handler registered for job_type '{ctx.job_type}'")
    return await handler(ctx)
