# Distributed Task Scheduler & Worker Engine

A fault-tolerant, horizontally scalable distributed background job scheduler, DAG orchestrator, and worker engine backed by **PostgreSQL 16** (`FOR UPDATE SKIP LOCKED`), **Redis 7** (Sorted Sets `ZSET`, TTL leases, Pub/Sub), **FastAPI**, and a live **Next.js + Tailwind CSS + Recharts** observability dashboard.

---

## Key Guarantees & Features

- **Atomic Job Claiming (`FOR UPDATE SKIP LOCKED`):** Multiple concurrent workers never claim or execute the same job simultaneously.
- **Explicit Job State Machine:** Strict domain-enforced transitions across `PENDING`, `WAITING_FOR_DEPS`, `SCHEDULED`, `QUEUED`, `RUNNING`, `COMPLETED`, `RETRYING`, and `DEAD_LETTER`.
- **Priority Queue & Delayed Scheduling:** Redis Sorted Sets (`sched:ready` with FIFO tie-breaking and `sched:delayed` for `run_at` / backoff timers) paired with durable PostgreSQL fallback polling.
- **Heartbeats & Lease Reclamation:** Workers emit heartbeats every 5s (TTL 15s) and renew active job leases; a reaper loop automatically reclaims expired leases from crashed workers and marks stale workers `DEAD`.
- **Exponential Backoff + Full Jitter & DLQ Replay:** Failed jobs retry with bounded exponential backoff (`uniform(0, min(max, base * 2^attempt))`) and route to `dead_letter_jobs` after `max_retries` with one-click `POST /api/v1/dlq/{id}/replay`.
- **DAG Dependency Engine:** Multi-parent `depends_on` resolution with cycle detection (DFS / Kahn's topological sort) on submission and atomic child unlocking when parents reach `COMPLETED`.
- **Strict Idempotency:** Partial unique index on `idempotency_key` deduplicates concurrent identical `POST /api/v1/jobs` requests (`200 OK` returning the existing job).
- **Real-Time Observability UI:** Live SSE stream (`/api/v1/stream`) driving throughput/queue charts, worker pool health, chaos lab launchers, DAG stage visualizer, and DLQ replay.

---

## Architecture

```mermaid
flowchart LR
    UI["Next.js Observability UI (:3000)"] -->|REST + SSE /api/v1/stream| API["FastAPI Server (:8000)"]
    API -->|ACID Write / Idempotency / DAG| PG[(PostgreSQL 16)]
    API -->|ZADD Priority & Delayed ZSET| RD[(Redis 7)]
    API -->|Subscribe events:telemetry| RD

    SCH["Scheduler & Reaper Loop"] -->|Promote Due + Reclaim Leases| PG
    SCH -->|ZPOP / ZADD + Metrics PubSub| RD

    W1["Worker 1 (concurrency=8)"] -->|FOR UPDATE SKIP LOCKED| PG
    W2["Worker 2 (concurrency=8)"] -->|FOR UPDATE SKIP LOCKED| PG
    W3["Worker 3 (concurrency=8)"] -->|FOR UPDATE SKIP LOCKED| PG

    W1 & W2 & W3 -->|ZPOPMIN + Heartbeat TTL 15s + PubSub| RD
```

### Job State Machine

```text
                 +------------------+
                 |     PENDING      |
                 +--------+---------+
                          |
       +------------------+------------------+
       v                  v                  v
WAITING_FOR_DEPS      SCHEDULED           QUEUED <--------------+
       |                  |                  |                  |
       +--------+---------+                  v                  |
                |                         RUNNING               |
                |                            |                  |
                |            +---------------+------------+     |
                |            v               v            v     |
                |        COMPLETED       RETRYING     DEAD_LETTER
                |                            |            |
                +----------------------------+------------+
                       (promoted / replayed -> QUEUED)
```

---

## Quick Start (One-Command Docker Compose)

Start all services (`postgres`, `db-backup`, `redis`, `api`, `scheduler`, `worker-1`, `worker-2`, `worker-3`, `ui`):

```bash
cp .env.example .env
docker compose up -d --build
```

Verify health & open the live dashboard:

- **Observability Dashboard:** [http://localhost:3000](http://localhost:3000)
- **API & Swagger Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check:** [http://localhost:8000/health](http://localhost:8000/health)

Stop all services:

```bash
docker compose down
```

### Off-VM PostgreSQL Backups

The `db-backup` service starts with the Compose stack, takes a backup immediately, and repeats every 24 hours. It writes a PostgreSQL custom-format dump (compressed by `pg_dump`), encrypts it with [age](https://age-encryption.org/), and uploads only the encrypted file to an S3-compatible bucket. Backups are uploaded under `postgres/` by default; failed runs are logged and retried at the next interval.

Create an age key pair on a trusted machine with `age-keygen`. Keep the private identity somewhere separate from the VM and backup bucket, and configure the public recipient and off-VM storage credentials in the deployment environment before starting the stack:

| Variable | Purpose |
| --- | --- |
| `BACKUP_S3_BUCKET` | Required bucket name in off-VM storage. |
| `BACKUP_AGE_RECIPIENT` | Required age public recipient (`age1...`) used to encrypt backups. |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Credentials allowed to upload to the bucket; use the storage provider's equivalent credentials for S3-compatible services. |
| `AWS_REGION` | Bucket region (defaults to `us-east-1`). |
| `BACKUP_S3_PREFIX` | Object key prefix (defaults to `postgres`). |
| `BACKUP_S3_ENDPOINT` | Optional S3-compatible endpoint URL. |
| `BACKUP_INTERVAL_SECONDS` | Backup interval in seconds (defaults to `86400`). |

The database connection uses the existing `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` values. Give the backup credentials upload-only access to the backup bucket, enable bucket versioning/lifecycle retention as appropriate, and monitor the `db-backup` container logs for failed uploads.

#### Restore and verify in a clean database container

Use the age private identity retained off-VM. The following restores an encrypted backup into a separate, empty PostgreSQL container without writing a plaintext dump to disk; it leaves the production database untouched. Set `BACKUP_FILE` to the downloaded `.dump.age` object and use the database name and user from the deployment.

```bash
set -euo pipefail
export POSTGRES_USER=scheduler
export POSTGRES_DB=task_scheduler
export RESTORE_POSTGRES_PASSWORD='temporary-restore-password'
export BACKUP_S3_BUCKET=offsite-backups
export BACKUP_OBJECT=postgres/task_scheduler-YYYYMMDDTHHMMSSZ.dump.age
export BACKUP_FILE=/secure/path/task_scheduler-YYYYMMDDTHHMMSSZ.dump.age
aws s3 cp "s3://${BACKUP_S3_BUCKET}/${BACKUP_OBJECT}" "$BACKUP_FILE"

RESTORE_CONTAINER="task-scheduler-restore-test-$$"
trap 'docker rm -f "$RESTORE_CONTAINER" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$RESTORE_CONTAINER" \
  -e POSTGRES_USER -e POSTGRES_DB -e POSTGRES_PASSWORD="$RESTORE_POSTGRES_PASSWORD" \
  postgres:16-alpine
until docker exec "$RESTORE_CONTAINER" pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"; do
  sleep 1
done

age --decrypt --identity /secure/path/backup-identity.txt "$BACKUP_FILE" |
  docker exec -i "$RESTORE_CONTAINER" pg_restore \
    --exit-on-error --no-owner --no-privileges \
    -U "$POSTGRES_USER" -d "$POSTGRES_DB"

docker exec "$RESTORE_CONTAINER" psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c '\dt' -c 'SELECT count(*) FROM jobs;'
```

For an S3-compatible endpoint, add `--endpoint-url "$BACKUP_S3_ENDPOINT"` to the download command. Use credentials with read access to the backup object on the restore machine. Confirm the expected tables and representative row counts before relying on a backup; the cleanup trap removes the temporary container on success or failure. Run this restore check periodically with a recent backup.

---

## REST API & SSE Usage Examples

### 1. Submit a Job (with Priority & Idempotency Key)

```bash
curl -X POST http://localhost:8000/api/v1/jobs \
  -H "Content-Type: application/json" \
  -d '{
    "job_type": "send_webhook",
    "payload": { "url": "https://hooks.example.com/orders", "delay_ms": 20 },
    "priority": 25,
    "max_retries": 3,
    "idempotency_key": "order-evt-1001"
  }'
```

- First request returns **`202 Accepted`**.
- Duplicate requests with the same `idempotency_key` return **`200 OK`** with `"deduplicated": true`.

### 2. Submit a Delayed Job

```bash
curl -X POST http://localhost:8000/api/v1/jobs \
  -H "Content-Type: application/json" \
  -d '{
    "job_type": "generate_report",
    "payload": { "report_name": "daily_kpi", "rows": 5000 },
    "delay_seconds": 10
  }'
```

### 3. Submit a Multi-Stage DAG Pipeline

```bash
curl -X POST http://localhost:8000/api/v1/dags \
  -H "Content-Type: application/json" \
  -d '{
    "nodes": [
      { "key": "extract", "job_type": "pipeline_step", "payload": { "step_name": "extract" } },
      { "key": "enrich", "job_type": "pipeline_step", "payload": { "step_name": "enrich" }, "depends_on": ["extract"] },
      { "key": "score", "job_type": "pipeline_step", "payload": { "step_name": "score" }, "depends_on": ["extract"] },
      { "key": "publish", "job_type": "generate_report", "payload": { "report_name": "final" }, "depends_on": ["enrich", "score"] }
    ]
  }'
```

Cyclic graphs are rejected with **`400 Bad Request`** (`CYCLE_DETECTED`).

### 4. Inspect Workers, DLQ & Replay

```bash
curl http://localhost:8000/api/v1/workers
curl http://localhost:8000/api/v1/dlq
curl -X POST http://localhost:8000/api/v1/dlq/<dlq-or-job-uuid>/replay
```

### 5. Subscribe to Live SSE Telemetry

```bash
curl -N http://localhost:8000/api/v1/stream
```

---

## Built-in Job & Chaos Handlers

| Handler | Purpose | Sample Payload |
| --- | --- | --- |
| `http_request` | Real outbound HTTP API call (`GET/POST/PUT/DELETE`) | `{"url": "https://api.example.com/sync", "method": "GET"}` |
| `send_webhook` | Real HTTP webhook delivery (set `"simulate": true` for offline test) | `{"url": "https://your-app.com/hook", "body": {"ok": true}}` |
| `send_email` | Real SMTP email delivery (`SMTP_HOST` / `SMTP_USER` / `SMTP_PASSWORD`) | `{"to": "ops@example.com", "subject": "Alert", "body": "..."}` |
| `generate_report` | Writes real downloadable CSV/JSON file (`/api/v1/reports/{filename}`) | `{"report_name": "daily", "rows": 500, "format": "csv"}` |
| `cpu_heavy_task` | Real CPU-bound PBKDF2 work offloaded via thread pool | `{"iterations": 150000, "rounds": 4}` |
| `pipeline_step` | DAG stage execution passing `parent_results` downstream | `{"step_name": "transform", "stage": 2}` |
| `flaky_api_call` | Chaos test: fails first `N` attempts, then succeeds | `{"fail_times": 2}` |
| `poison_pill_job` | Chaos test: always fails to exercise retry -> DLQ -> replay | `{"reason": "bad payload"}` |
| `sleep_heartbeat_test` | Chaos test: sleeps while worker renews lease heartbeat | `{"sleep_seconds": 12}` |

### Additional Production Capabilities
- **Recurring Cron & Interval Schedules:** `POST /api/v1/schedules`, `GET /api/v1/schedules`, `PATCH /api/v1/schedules/{id}/toggle`, `DELETE /api/v1/schedules/{id}` (supports `cron_expr` like `"*/5 * * * *"` or `interval_seconds`).
- **Per-Job Timeouts & Callbacks:** Pass `"timeout_sec": 30` and `"callback_url": "https://your-app.com/done"` on `POST /api/v1/jobs`.
- **Job Cancellation:** `POST /api/v1/jobs/{id}/cancel` cancels queued, scheduled, retrying, or waiting jobs.
- **Prometheus Metrics & Fail-Closed API Key Auth:** `GET /metrics` exports Prometheus gauges and requires admin authentication (`API_KEY` via `X-API-Key` / `Authorization: Bearer <key>`). Authentication fails closed by default (`REQUIRE_USER_API_KEY=true`, `ENVIRONMENT=production`). Configure `API_KEY_PEPPER` (and optionally `SESSION_SECRET`, `OTP_SECRET`) and `REDIS_PASSWORD` with strong random secrets (`>=16` chars in production). Use `--profile dev` with `docker-compose` if you need local Mailpit on `127.0.0.1:8025`, and `ENVIRONMENT=development` + `DEV_AUTH_ECHO=true` / `ALLOW_UNAUTHENTICATED_ADMIN=true` only for local dev.

---

## Benchmark Results

Measured locally against the full 8-container Docker Compose stack (`3` worker containers, `CONCURRENCY=8` each, PostgreSQL 16 + Redis 7) using [`scripts/benchmark.py`](scripts/benchmark.py):

| Run | Jobs | Concurrency | Submit Throughput | End-to-End Throughput | API Submit Latency (p50 / p95 / p99) | E2E Job Latency (p50 / p95 / p99) |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Cold / First Burst | 300 | 30 | 312.19 jobs/s | 144.77 jobs/s | 68.59 / 348.06 / 366.80 ms | 37.25 / 128.36 / 303.37 ms |
| Warm Sustained | 600 | 40 | 471.05 jobs/s | 166.56 jobs/s | 79.42 / 91.81 / 143.74 ms | 17.17 / 81.69 / 100.00 ms |

Run the benchmark yourself:

```bash
python scripts/benchmark.py --jobs 600 --concurrency 40
```

---

## Running Automated Tests

Ensure PostgreSQL and Redis are running (e.g. `docker compose up -d postgres redis`), then run:

```bash
pytest backend/tests -v
```

Test coverage includes:
- **Unit tests:** State machine transition validation, exponential backoff + full jitter bounds, DAG cycle detection & topological sort.
- **Phase 1 (MVP):** Migrations, `/health`, validation errors, end-to-end job completion.
- **Phase 2 (Reliability):** 6-worker concurrent claim race (`0` duplicate claims), lease expiration reclamation & stale worker marking, live heartbeat lease renewal, `flaky_api_call` retries, `poison_pill_job` DLQ capture & replay.
- **Phase 3 (Priority, Scheduling & DAG):** Priority ZSET ordering with FIFO tie-breaking, delayed `run_at` promotion, sequential & concurrent idempotency deduplication, Diamond DAG execution order, and cycle rejection.
- **Phase 4 (Streaming):** Metrics snapshot & live SSE `/api/v1/stream` delivery.

---

## Repository Structure

```text
.
├── DECISIONS.md
├── .env.example
├── docker-compose.yml
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/            # config, structured JSON logging, API/scheduler/worker entrypoints
│   ├── internal/       # state machine, backoff, DAG, Redis queue, DB repository, handlers, routes
│   ├── migrations/     # 001_init.sql
│   └── tests/          # unit & integration test suite
├── frontend/
│   ├── Dockerfile
│   └── src/            # Next.js 14 + Tailwind CSS + Recharts observability dashboard
└── scripts/
    └── benchmark.py    # throughput & p50/p95/p99 latency benchmark
```
