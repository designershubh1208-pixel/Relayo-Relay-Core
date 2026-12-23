# Relayo Production Performance Test Report

## 1. Test Metadata & Environment

- **Tool Used:** Python `3.12.1` (`asyncio` + `httpx 0.28.1` via `tests/perf/run_perf_tests.py`; `k6` was not installed)
- **Timestamp:** `2026-12-23 07:33:36 UTC` (`2026-12-23 13:03:36 +0530`)
- **Target System:** Azure VM `relayo-vm` (`Standard B2als v2`: 2 vCPUs, 4 GiB RAM, 7 Docker containers behind Caddy TLS)
- **Target URL(s):**
  - `GET https://20.2.209.183.sslip.io/health` (checks API + PostgreSQL + Redis readiness)
  - Authenticated enqueue endpoint: **Skipped** (`RELAYO_API_KEY` environment variable was not set)
- **Total Requests Across Both Tests:** `18,649` (`18,649` HTTP `200`, `0` errors)

---

## 2. Test 1: Load Test (Normal Expected Traffic)

**Profile:** `20` concurrent virtual users over `60` seconds (`10s` steady ramp-up, `40s` hold at 20 VUs, `10s` steady ramp-down), hitting `https://20.2.209.183.sslip.io/health`.

### Summary Metrics

| Metric | Value |
| --- | --- |
| Target URL | `https://20.2.209.183.sslip.io/health` |
| Concurrency | `20` VUs |
| Actual Duration | `60.08 s` |
| Total Requests Sent | `8,250` |
| Successful (`2xx`) | `8,250` |
| Failed (`4xx`/`5xx`/timeouts) | `0` |
| Error Rate | `0.00%` |
| Throughput (RPS) | `137.32 req/s` |

### Latency Breakdown (ms)

| Min | Average | Median (p50) | p95 | p99 | Max |
| --- | --- | --- | --- | --- | --- |
| `107.72 ms` | `121.66 ms` | `116.51 ms` | `130.41 ms` | `269.75 ms` | `527.33 ms` |

### Raw Status-Code Distribution

- `200`: `8,250` (`100.00%`)
- Other (`4xx` / `5xx` / `timeout`): `0`

---

## 3. Test 2: Stress Test (Finding the Breaking Point)

**Profile:** Stepped concurrency stages (`10 -> 25 -> 50 -> 100` concurrent virtual users), holding each stage for `20` seconds (with a `2s` pause between stages) against `https://20.2.209.183.sslip.io/health`. Early-stop guardrails: error rate `> 10%` or `p95 > 5,000 ms`.

### Per-Stage Results

| Stage | Actual Duration | Total Reqs | 2xx | Failed | Error Rate | RPS | Min (ms) | Avg (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Status Codes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **10 VUs** | `20.09 s` | `1,528` | `1,528` | `0` | `0.00%` | `76.04` | `108.12` | `124.77` | `117.61` | `127.16` | `142.64` | `1,951.25` | `200`: 1,528 |
| **25 VUs** | `20.11 s` | `3,182` | `3,182` | `0` | `0.00%` | `158.23` | `110.12` | `139.68` | `119.43` | `134.12` | `158.96` | `4,615.34` | `200`: 3,182 |
| **50 VUs** | `20.14 s` | `4,381` | `4,381` | `0` | `0.00%` | `217.53` | `108.05` | `179.89` | `120.81` | `160.84` | `1,436.58` | `8,738.99` | `200`: 4,381 |
| **100 VUs** | `20.22 s` | `1,308` | `1,308` | `0` | `0.00%` | `64.69` | `107.16` | `877.37` | `164.04` | `6,646.98` | `15,242.65` | `17,478.21` | `200`: 1,308 |

### Test 2 Aggregate (Active Stage Time)

| Metric | Value |
| --- | --- |
| Target URL | `https://20.2.209.183.sslip.io/health` |
| Active Stage Duration | `80.56 s` (`4` stages completed) |
| Total Requests Sent | `10,399` |
| Successful (`2xx`) | `10,399` |
| Failed (`4xx`/`5xx`/timeouts) | `0` |
| Error Rate | `0.00%` |
| Aggregate RPS | `129.08 req/s` |
| Latency Breakdown | Min: `107.16 ms` · Avg: `247.22 ms` · p50: `120.59 ms` · p95: `206.91 ms` · p99: `4,616.90 ms` · Max: `17,478.21 ms` |
| Raw Status-Code Distribution | `200`: `10,399` (`100.00%`) |
| Stop Condition | Triggered at **100 VUs** stage (`p95 = 6,646.98 ms > 5,000 ms` threshold) |

---

## 4. Breaking Point / Saturation Point Analysis

- **Peak Sustainable Throughput & First Tail-Latency Spike (`50 VUs`):**
  Throughput scaled cleanly from `76.04 RPS` (10 VUs) to `158.23 RPS` (25 VUs) and peaked at **`217.53 RPS`** at **50 VUs**. At 50 VUs, median (`120.81 ms`) and p95 (`160.84 ms`) latencies stayed tight, but **p99 jumped ~9x** (from `158.96 ms` at 25 VUs to `1,436.58 ms` at 50 VUs, max `8,738.99 ms`), marking the onset of CPU/connection-queue saturation on the 2-vCPU VM. *(Note: a single `4,615.34 ms` max outlier also appeared at 25 VUs while p99 remained `158.96 ms`.)*
- **Breaking / Full Saturation Point (`100 VUs`):**
  At **100 VUs**, throughput collapsed by ~70% from `217.53 RPS` down to **`64.69 RPS`**, average latency rose nearly 5x to `877.37 ms`, **p95 crossed the 5-second guardrail at `6,646.98 ms`**, and **p99 reached `15,242.65 ms`** (max `17,478.21 ms`).

---

## 5. Plain-English Takeaway

For a compact 2-vCPU / 4 GiB VM running 7 Docker containers behind Caddy TLS, `relayo-vm` handled normal expected load very comfortably: **20 concurrent users sustained ~137 RPS for a full minute with zero errors and rock-steady ~117 ms median / ~130 ms p95 latency** (where ~108 ms is the baseline network round-trip). It continued scaling up to **50 concurrent users (~218 RPS peak)** with zero failures, showing only occasional tail-latency queuing at p99. At **100 concurrent users**, the 2 vCPUs and TLS/app/DB connection concurrency saturated—throughput dropped sharply and p95 jumped past 6.6 seconds—yet the stack still queued gracefully and returned **100% HTTP 200 OK with zero dropped requests or 5xx errors** across all 18,649 requests.
