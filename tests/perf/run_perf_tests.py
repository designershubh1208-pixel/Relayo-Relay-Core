"""Non-destructive load and stress tests against Relayo production /health."""

from __future__ import annotations

import asyncio
import json
import math
import os
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import httpx

TARGET_BASE = "https://20.2.209.183.sslip.io"
HEALTH_URL = f"{TARGET_BASE}/health"
REPORT_PATH = Path(__file__).resolve().parent / "load_stress_report.md"


@dataclass
class RequestRecord:
    latency_ms: float
    status_key: str  # e.g. "200", "429", "502", "timeout", "connect_error", "error:<Type>"
    ok: bool


@dataclass
class PhaseSummary:
    name: str
    target_url: str
    concurrency: int
    planned_duration_s: float
    actual_duration_s: float
    total_requests: int
    success_2xx: int
    failed: int
    error_rate_pct: float
    rps: float
    min_ms: float
    avg_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    max_ms: float
    status_counts: dict[str, int] = field(default_factory=dict)
    stopped_early_reason: str | None = None


def percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = (p / 100.0) * (len(sorted_values) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac


def summarize_records(
    name: str,
    target_url: str,
    concurrency: int,
    planned_duration_s: float,
    actual_duration_s: float,
    records: list[RequestRecord],
    stopped_early_reason: str | None = None,
) -> PhaseSummary:
    total = len(records)
    success = sum(1 for r in records if r.ok)
    failed = total - success
    error_rate = (failed / total * 100.0) if total > 0 else 0.0
    rps = (total / actual_duration_s) if actual_duration_s > 0 else 0.0

    latencies = sorted(r.latency_ms for r in records)
    if latencies:
        min_ms = latencies[0]
        max_ms = latencies[-1]
        avg_ms = sum(latencies) / len(latencies)
        p50_ms = percentile(latencies, 50.0)
        p95_ms = percentile(latencies, 95.0)
        p99_ms = percentile(latencies, 99.0)
    else:
        min_ms = max_ms = avg_ms = p50_ms = p95_ms = p99_ms = 0.0

    counts = dict(sorted(Counter(r.status_key for r in records).items()))
    return PhaseSummary(
        name=name,
        target_url=target_url,
        concurrency=concurrency,
        planned_duration_s=planned_duration_s,
        actual_duration_s=actual_duration_s,
        total_requests=total,
        success_2xx=success,
        failed=failed,
        error_rate_pct=error_rate,
        rps=rps,
        min_ms=min_ms,
        avg_ms=avg_ms,
        p50_ms=p50_ms,
        p95_ms=p95_ms,
        p99_ms=p99_ms,
        max_ms=max_ms,
        status_counts=counts,
        stopped_early_reason=stopped_early_reason,
    )


async def vu_worker(
    vu_id: int,
    url: str,
    start_delay_s: float,
    stop_at_monotonic: float,
    records: list[RequestRecord],
    timeout_s: float = 10.0,
) -> None:
    if start_delay_s > 0:
        await asyncio.sleep(start_delay_s)

    timeout = httpx.Timeout(timeout_s, connect=timeout_s)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        while time.monotonic() < stop_at_monotonic:
            t0 = time.perf_counter()
            try:
                resp = await client.get(url)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                code = resp.status_code
                records.append(
                    RequestRecord(
                        latency_ms=elapsed_ms,
                        status_key=str(code),
                        ok=(200 <= code < 300),
                    )
                )
            except httpx.TimeoutException:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                records.append(
                    RequestRecord(
                        latency_ms=elapsed_ms,
                        status_key="timeout",
                        ok=False,
                    )
                )
            except httpx.ConnectError:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                records.append(
                    RequestRecord(
                        latency_ms=elapsed_ms,
                        status_key="connect_error",
                        ok=False,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                records.append(
                    RequestRecord(
                        latency_ms=elapsed_ms,
                        status_key=f"error:{type(exc).__name__}",
                        ok=False,
                    )
                )


async def run_load_test() -> PhaseSummary:
    """Test 1: 20 VUs over 60s (10s ramp-up, 40s hold, 10s ramp-down)."""
    vus = 20
    ramp_up_s = 10.0
    hold_s = 40.0
    ramp_down_s = 10.0
    total_s = ramp_up_s + hold_s + ramp_down_s

    records: list[RequestRecord] = []
    t_start = time.monotonic()

    tasks = []
    for i in range(vus):
        start_delay = i * (ramp_up_s / vus)
        stop_offset = ramp_up_s + hold_s + (i + 1) * (ramp_down_s / vus)
        tasks.append(
            asyncio.create_task(
                vu_worker(
                    vu_id=i,
                    url=HEALTH_URL,
                    start_delay_s=start_delay,
                    stop_at_monotonic=t_start + stop_offset,
                    records=records,
                )
            )
        )

    await asyncio.gather(*tasks)
    actual_duration = time.monotonic() - t_start
    return summarize_records(
        name="Test 1: Load Test (20 VUs, 10s ramp-up / 40s hold / 10s ramp-down)",
        target_url=HEALTH_URL,
        concurrency=vus,
        planned_duration_s=total_s,
        actual_duration_s=actual_duration,
        records=records,
    )


async def run_stress_stage(vus: int, hold_s: float = 20.0) -> PhaseSummary:
    records: list[RequestRecord] = []
    t_start = time.monotonic()
    stop_at = t_start + hold_s

    tasks = [
        asyncio.create_task(
            vu_worker(
                vu_id=i,
                url=HEALTH_URL,
                start_delay_s=0.0,
                stop_at_monotonic=stop_at,
                records=records,
            )
        )
        for i in range(vus)
    ]
    await asyncio.gather(*tasks)
    actual_duration = time.monotonic() - t_start
    return summarize_records(
        name=f"Stage: {vus} VUs ({int(hold_s)}s)",
        target_url=HEALTH_URL,
        concurrency=vus,
        planned_duration_s=hold_s,
        actual_duration_s=actual_duration,
        records=records,
    )


async def run_stress_test() -> tuple[list[PhaseSummary], PhaseSummary, str]:
    """Test 2: Step up concurrency 10 -> 25 -> 50 -> 100 VUs, 20s per stage."""
    stages = [10, 25, 50, 100]
    stage_hold_s = 20.0
    stage_summaries: list[PhaseSummary] = []
    all_records_meta: list[tuple[int, PhaseSummary]] = []
    stop_reason = "Completed all planned stages (10 -> 25 -> 50 -> 100 VUs) within thresholds."

    total_start = time.monotonic()
    for idx, vus in enumerate(stages):
        if idx > 0:
            await asyncio.sleep(2.0)  # brief settle between stages
        print(f"[Stress Test] Starting stage {vus} VUs for {int(stage_hold_s)}s...", flush=True)
        summary = await run_stress_stage(vus=vus, hold_s=stage_hold_s)
        print(
            f"[Stress Test] Stage {vus} VUs done: {summary.total_requests} reqs, "
            f"{summary.rps:.2f} RPS, err={summary.error_rate_pct:.2f}%, p95={summary.p95_ms:.1f} ms",
            flush=True,
        )

        reasons = []
        if summary.error_rate_pct > 10.0:
            reasons.append(f"error rate {summary.error_rate_pct:.2f}% > 10%")
        if summary.p95_ms > 5000.0:
            reasons.append(f"p95 latency {summary.p95_ms:.1f} ms > 5,000 ms")

        if reasons:
            summary.stopped_early_reason = "; ".join(reasons)
            stage_summaries.append(summary)
            stop_reason = f"Stopped early after {vus} VUs stage: {summary.stopped_early_reason}."
            break

        stage_summaries.append(summary)
        all_records_meta.append((vus, summary))

    total_actual_duration = sum(s.actual_duration_s for s in stage_summaries)
    # Note: overall stress summary aggregates counts and reports stage-weighted latency bounds
    total_reqs = sum(s.total_requests for s in stage_summaries)
    total_ok = sum(s.success_2xx for s in stage_summaries)
    total_fail = sum(s.failed for s in stage_summaries)
    combined_status: Counter[str] = Counter()
    for s in stage_summaries:
        combined_status.update(s.status_counts)

    overall = PhaseSummary(
        name="Test 2: Stress Test Aggregate (active stage time)",
        target_url=HEALTH_URL,
        concurrency=max(s.concurrency for s in stage_summaries),
        planned_duration_s=sum(s.planned_duration_s for s in stage_summaries),
        actual_duration_s=total_actual_duration,
        total_requests=total_reqs,
        success_2xx=total_ok,
        failed=total_fail,
        error_rate_pct=(total_fail / total_reqs * 100.0) if total_reqs else 0.0,
        rps=(total_reqs / total_actual_duration) if total_actual_duration else 0.0,
        min_ms=min(s.min_ms for s in stage_summaries),
        avg_ms=(
            sum(s.avg_ms * s.total_requests for s in stage_summaries) / total_reqs
            if total_reqs
            else 0.0
        ),
        p50_ms=0.0,  # calculated from raw latencies below if needed; replaced in main
        p95_ms=0.0,
        p99_ms=0.0,
        max_ms=max(s.max_ms for s in stage_summaries),
        status_counts=dict(sorted(combined_status.items())),
        stopped_early_reason=stop_reason,
    )
    _ = time.monotonic() - total_start
    return stage_summaries, overall, stop_reason


def format_status_dist(counts: dict[str, int]) -> str:
    if not counts:
        return "none"
    return ", ".join(f"`{k}`: {v}" for k, v in counts.items())


async def main() -> int:
    run_timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    run_timestamp_local = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    api_key_present = bool(os.environ.get("RELAYO_API_KEY", "").strip())

    print(f"Starting performance tests at {run_timestamp_utc}", flush=True)
    print(f"Target: {HEALTH_URL}", flush=True)
    print(f"RELAYO_API_KEY set: {api_key_present}", flush=True)

    # Quick single-request sanity check
    async with httpx.AsyncClient(timeout=10.0) as client:
        probe = await client.get(HEALTH_URL)
        print(f"Pre-flight GET /health -> {probe.status_code} {probe.text}", flush=True)
        if probe.status_code != 200:
            print("Aborting: target health endpoint did not return 200.", file=sys.stderr)
            return 1

    print("\n--- Running Test 1: Load Test (60s) ---", flush=True)
    load_summary = await run_load_test()
    print(
        f"[Load Test] Done: {load_summary.total_requests} reqs, "
        f"{load_summary.rps:.2f} RPS, err={load_summary.error_rate_pct:.2f}%, "
        f"p50={load_summary.p50_ms:.1f} ms, p95={load_summary.p95_ms:.1f} ms",
        flush=True,
    )

    print("\nCooling down 3s before Test 2...", flush=True)
    await asyncio.sleep(3.0)

    print("\n--- Running Test 2: Stress Test ---", flush=True)
    # Run stress test while keeping raw latencies per stage for exact aggregate percentiles
    stages = [10, 25, 50, 100]
    stage_hold_s = 20.0
    stage_summaries: list[PhaseSummary] = []
    all_stress_records: list[RequestRecord] = []
    stop_reason = "Completed all planned stages (10 -> 25 -> 50 -> 100 VUs) without exceeding 10% error rate or 5,000 ms p95 latency."

    for idx, vus in enumerate(stages):
        if idx > 0:
            await asyncio.sleep(2.0)
        print(f"[Stress Test] Stage {vus} VUs ({int(stage_hold_s)}s)...", flush=True)
        records: list[RequestRecord] = []
        t_start = time.monotonic()
        stop_at = t_start + stage_hold_s
        tasks = [
            asyncio.create_task(
                vu_worker(
                    vu_id=i,
                    url=HEALTH_URL,
                    start_delay_s=0.0,
                    stop_at_monotonic=stop_at,
                    records=records,
                )
            )
            for i in range(vus)
        ]
        await asyncio.gather(*tasks)
        actual_duration = time.monotonic() - t_start
        summary = summarize_records(
            name=f"{vus} VUs",
            target_url=HEALTH_URL,
            concurrency=vus,
            planned_duration_s=stage_hold_s,
            actual_duration_s=actual_duration,
            records=records,
        )
        all_stress_records.extend(records)

        reasons = []
        if summary.error_rate_pct > 10.0:
            reasons.append(f"error rate {summary.error_rate_pct:.2f}% > 10%")
        if summary.p95_ms > 5000.0:
            reasons.append(f"p95 latency {summary.p95_ms:.1f} ms > 5,000 ms")

        if reasons:
            summary.stopped_early_reason = "; ".join(reasons)
            stage_summaries.append(summary)
            stop_reason = f"Stopped early at {vus} VUs stage ({summary.stopped_early_reason})."
            print(f"[Stress Test] {stop_reason}", flush=True)
            break

        stage_summaries.append(summary)
        print(
            f"[Stress Test] Stage {vus} VUs done: {summary.total_requests} reqs, "
            f"{summary.rps:.2f} RPS, err={summary.error_rate_pct:.2f}%, "
            f"p50={summary.p50_ms:.1f} ms, p95={summary.p95_ms:.1f} ms, p99={summary.p99_ms:.1f} ms",
            flush=True,
        )

    stress_total_duration = sum(s.actual_duration_s for s in stage_summaries)
    stress_overall = summarize_records(
        name="Test 2 Aggregate (active stage time)",
        target_url=HEALTH_URL,
        concurrency=max(s.concurrency for s in stage_summaries),
        planned_duration_s=sum(s.planned_duration_s for s in stage_summaries),
        actual_duration_s=stress_total_duration,
        records=all_stress_records,
        stopped_early_reason=stop_reason,
    )

    # Save raw JSON summary alongside report for exact verification
    raw_out = Path(__file__).resolve().parent / "results.json"
    raw_out.write_text(
        json.dumps(
            {
                "timestamp_utc": run_timestamp_utc,
                "timestamp_local": run_timestamp_local,
                "tool": f"Python {sys.version.split()[0]} (asyncio + httpx {httpx.__version__})",
                "api_key_present": api_key_present,
                "load_test": load_summary.__dict__,
                "stress_stages": [s.__dict__ for s in stage_summaries],
                "stress_overall": stress_overall.__dict__,
                "stop_reason": stop_reason,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSaved raw results to {raw_out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
