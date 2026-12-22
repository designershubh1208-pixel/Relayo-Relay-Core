# AGENT.md — Autonomous Engineering Specification

## 1. Project Identity
- **Name:** Distributed Task Scheduler & Worker Engine (with Live Observability UI)
- **Goal:** Build a fault-tolerant, horizontally scalable background job scheduler and worker pool with DAG dependency resolution, exponential backoff retries, heartbeats/leases, Dead-Letter Queue (DLQ), and a real-time observability dashboard.
- **Primary Priority:** Backend reliability, concurrency safety, clean API design, and verifiable benchmarks FIRST. UI comes only after the backend passes all automated tests.

## 2. Autonomy & Permission Policy
- Operate **fully autonomously** from Phase 1 through Phase 5 without asking for confirmation or permission between steps.
- When encountering ambiguity, choose the simplest, cleanest, production-grade default and document the choice in `DECISIONS.md`.
- Run builds, migrations, unit/integration tests, and Docker Compose checks automatically after each phase.
- If a test or build fails, diagnose and fix the root cause in-place (max 3 self-repair attempts per issue before logging a clear note and continuing with a safe fallback).

## 3. Recommended Tech Stack (Backend-First)
- **Backend / API / Scheduler / Workers:** Go (preferred for goroutines & concurrency) OR Python (FastAPI) — pick Go if `go` is installed in the environment, otherwise default to Python 3.11+ with FastAPI & asyncio.
- **Primary Durable Database:** PostgreSQL 16 (ACID transactions, `FOR UPDATE SKIP LOCKED`, `JSONB` payloads).
- **Queue / Lease / PubSub:** Redis 7 (Sorted Sets `ZSET` for delayed/priority queues, TTL keys for heartbeats, Pub/Sub for live telemetry).
- **Frontend (Phase 4):** React / Next.js + Tailwind CSS + Recharts (real-time SSE/WebSocket updates).
- **Infrastructure:** Docker Compose (`api`, `scheduler`, `worker` ×3, `postgres`, `redis`, `ui`).

## 4. Non-Negotiable Backend Guarantees
1. **Atomic Job Claiming:** Two workers must never claim the same job simultaneously (`FOR UPDATE SKIP LOCKED` or atomic Redis Lua script).
2. **Idempotency:** Duplicate `POST /api/v1/jobs` requests with the same `idempotency_key` return the existing job without re-enqueueing.
3. **Explicit State Machine:** Only valid transitions allowed: `PENDING` → `WAITING_FOR_DEPS` | `SCHEDULED` | `QUEUED` → `RUNNING` → `COMPLETED` | `RETRYING` | `DEAD_LETTER`.
4. **Heartbeats & Lease Reclamation:** Workers refresh leases every 5s (TTL 15–30s). A reaper re-queues jobs from dead workers automatically.
5. **Exponential Backoff + Full Jitter:** $Delay = Base \times 2^{attempt} + Jitter$.
6. **Dead-Letter Queue (DLQ):** Jobs exceeding `max_retries` move to `DEAD_LETTER` with full error metadata and a `POST /api/v1/dlq/{id}/replay` endpoint.
7. **Built-in Demo & Chaos Handlers:**
   - `send_webhook`, `generate_report`, `pipeline_step` (DAG)
   - `flaky_api_call` (fails $N$ times then succeeds)
   - `poison_pill_job` (always fails → tests DLQ)
   - `sleep_heartbeat_test` (long sleep → tests lease/heartbeat recovery)

## 5. Repository Structure
```text
/
├── AGENT.md
├── GEMINI.md
├── DECISIONS.md
├── docker-compose.yml
├── backend/
│   ├── cmd/ (or app/)
│   ├── internal/ (api, scheduler, worker, db, queue, dag, handlers)
│   ├── migrations/
│   └── tests/
├── frontend/
├── scripts/ (load test & chaos demo scripts)
└── README.md
```

## 6. Verification Gate Before Moving Between Phases
- **Phase 1 (MVP):** Schema migration runs cleanly; API accepts job (`202`), worker executes, status becomes `COMPLETED`.
- **Phase 2 (Reliability):** Concurrent worker test confirms 0 duplicate claims; heartbeat reaper recovers a killed worker's job; `flaky_api_call` retries with backoff; `poison_pill_job` lands in DLQ.
- **Phase 3 (Priority & DAG):** High-priority jobs execute ahead of low-priority; DAG child waits until all parents reach `COMPLETED`; idempotency test passes.
- **Phase 4 (Observability UI):** Dashboard connects via SSE/WebSocket, shows live queue depth, worker health, DAG status, and DLQ replay button.
- **Phase 5 (Packaging & Docs):** `docker-compose up --build` starts cleanly; benchmark script outputs throughput/sec, $p50$, $p95$, $p99$ latency into `README.md`.