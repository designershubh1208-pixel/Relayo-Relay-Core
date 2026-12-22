#!/usr/bin/env python3
"""Load and chaos benchmark script for the Distributed Task Scheduler & Worker Engine."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from datetime import datetime
from typing import Any

import httpx


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)


async def run_benchmark(base_url: str, total_jobs: int, concurrency: int) -> dict[str, Any]:
    async with httpx.AsyncClient(base_url=base_url, timeout=30.0, trust_env=False) as client:
        health = await client.get("/health")
        health.raise_for_status()

        sem = asyncio.Semaphore(concurrency)
        submitted_at: dict[str, float] = {}
        submit_latencies_ms: list[float] = []

        async def submit_one(i: int) -> str:
            async with sem:
                t0 = time.perf_counter()
                resp = await client.post(
                    "/api/v1/jobs",
                    json={
                        "job_type": "pipeline_step",
                        "payload": {"step_name": f"bench-{i}"},
                        "priority": (i % 20) + 1,
                    },
                )
                resp.raise_for_status()
                t1 = time.perf_counter()
                job = resp.json()
                submitted_at[job["id"]] = t0
                submit_latencies_ms.append((t1 - t0) * 1000.0)
                return str(job["id"])

        wall_start = time.perf_counter()
        job_ids = await asyncio.gather(*(submit_one(i) for i in range(total_jobs)))
        submit_done = time.perf_counter()

        pending = set(job_ids)
        e2e_latencies_ms: list[float] = []

        while pending:
            # Fetch completed jobs in pages
            checked_batch = list(pending)[:50]
            results = await asyncio.gather(
                *(client.get(f"/api/v1/jobs/{jid}") for jid in checked_batch)
            )
            now_perf = time.perf_counter()
            for res in results:
                res.raise_for_status()
                j = res.json()
                if j["status"] == "COMPLETED":
                    jid = j["id"]
                    pending.discard(jid)
                    if j.get("started_at") and j.get("completed_at") and j.get("created_at"):
                        created_dt = datetime.fromisoformat(j["created_at"])
                        completed_dt = datetime.fromisoformat(j["completed_at"])
                        e2e_latencies_ms.append(max(0.0, (completed_dt - created_dt).total_seconds() * 1000.0))
                    else:
                        e2e_latencies_ms.append((now_perf - submitted_at[jid]) * 1000.0)
                elif j["status"] == "DEAD_LETTER":
                    pending.discard(j["id"])
            if pending:
                await asyncio.sleep(0.1)

        wall_end = time.perf_counter()

        # DAG verification probe
        dag_resp = await client.post(
            "/api/v1/dags",
            json={
                "nodes": [
                    {"key": "bench-extract", "job_type": "pipeline_step", "payload": {"step_name": "extract"}},
                    {"key": "bench-transform", "job_type": "pipeline_step", "payload": {"step_name": "transform"}, "depends_on": ["bench-extract"]},
                    {"key": "bench-load", "job_type": "generate_report", "payload": {"report_name": "bench_dag"}, "depends_on": ["bench-transform"]},
                ]
            },
        )
        dag_resp.raise_for_status()
        dag_nodes = dag_resp.json()["nodes"]
        load_id = dag_nodes["bench-load"]["id"]
        dag_completed = False
        for _ in range(50):
            r = await client.get(f"/api/v1/jobs/{load_id}")
            if r.json()["status"] == "COMPLETED":
                dag_completed = True
                break
            await asyncio.sleep(0.1)

        workers_resp = await client.get("/api/v1/workers")
        workers_resp.raise_for_status()

    total_duration = wall_end - wall_start
    submit_duration = submit_done - wall_start
    e2e_sorted = sorted(e2e_latencies_ms)
    sub_sorted = sorted(submit_latencies_ms)

    return {
        "total_jobs": total_jobs,
        "client_concurrency": concurrency,
        "total_duration_sec": round(total_duration, 3),
        "submit_throughput_jobs_per_sec": round(total_jobs / submit_duration, 2),
        "e2e_throughput_jobs_per_sec": round(total_jobs / total_duration, 2),
        "api_submit_latency_ms": {
            "p50": round(percentile(sub_sorted, 50), 2),
            "p95": round(percentile(sub_sorted, 95), 2),
            "p99": round(percentile(sub_sorted, 99), 2),
        },
        "e2e_job_latency_ms": {
            "p50": round(percentile(e2e_sorted, 50), 2),
            "p95": round(percentile(e2e_sorted, 95), 2),
            "p99": round(percentile(e2e_sorted, 99), 2),
        },
        "dag_smoke_completed": dag_completed,
        "active_workers": sum(1 for w in workers_resp.json() if w["status"] == "ACTIVE"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Distributed Task Scheduler & Worker Engine")
    parser.add_argument("--url", default="http://localhost:8000", help="API base URL")
    parser.add_argument("--jobs", type=int, default=300, help="Number of benchmark jobs")
    parser.add_argument("--concurrency", type=int, default=30, help="Submission concurrency")
    args = parser.parse_args()

    result = asyncio.run(run_benchmark(args.url, args.jobs, args.concurrency))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
