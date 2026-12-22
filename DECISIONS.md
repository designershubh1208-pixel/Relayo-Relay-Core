# Architectural Decisions (`DECISIONS.md`)

## 1. Backend Runtime Selection: Python 3.12 + FastAPI + asyncio
- **Decision:** Use **Python 3.12** with **FastAPI**, **Uvicorn**, **asyncpg / SQLAlchemy 2.0 (async)**, and **redis.asyncio**.
- **Rationale:** Per `AGENT.md` §3, Go is used if `go` is installed, otherwise Python 3.11+ with FastAPI & asyncio. Environment inspection confirmed `go` is not installed, while Python 3.12.1 (`fastapi`, `uvicorn`, `SQLAlchemy`, `redis`, `pydantic`, `pytest`) and Node.js v22.14.0 are available.

## 2. Database & Migration Strategy: PostgreSQL 16 + SQL Migrations
- **Decision:** Use **PostgreSQL 16** as the durable source of truth with idempotent versioned SQL migrations (`backend/migrations/001_init.sql`) executed via a dedicated migration runner on startup (and CLI) using `asyncpg`.
- **Rationale:** Explicit SQL DDL makes `FOR UPDATE SKIP LOCKED`, partial indexes, `JSONB` columns, `CHECK` constraints, and `UNIQUE` constraints on `idempotency_key` completely transparent, auditable, and dependency-light.

## 3. Dual-Layer Queue & Scheduling Architecture (PostgreSQL + Redis 7)
- **Decision:**
  - **PostgreSQL** stores all durable job state, dependency edges (`job_dependencies`), dead-letter records (`dead_letter_jobs`), and worker heartbeat snapshots (`worker_heartbeats`).
  - **Redis 7** provides:
    1. **Sorted Sets (`ZSET`)** for delayed jobs (`sched:delayed`, score = `run_at` epoch seconds) and priority-ordered ready queue (`sched:ready`, score = `-(priority * 1e13) + created_seq` so higher priority pops first and FIFO ties break deterministically).
    2. **Worker Heartbeat Keys** (`worker:hb:{worker_id}` with TTL = `LEASE_TTL_SEC`, refreshed every `HEARTBEAT_INTERVAL_SEC`) and **Job Lease Keys** (`job:lease:{job_id}` with TTL = `LEASE_TTL_SEC`).
    3. **Redis Pub/Sub (`events:telemetry`)** for real-time job state transition events, worker health, and queue metrics streamed to the UI over SSE (`/api/v1/stream`).
- **Concurrency Safety Guarantee:** Workers pop candidate `job_id`s from Redis (or fall back to PostgreSQL polling) and **always** claim the job inside a PostgreSQL transaction using `SELECT ... FROM jobs WHERE id = $1 AND status = 'QUEUED' FOR UPDATE SKIP LOCKED` (or batch `FOR UPDATE SKIP LOCKED LIMIT 1`), updating `status = 'RUNNING'`, `locked_by`, `locked_at`, `lease_expires_at`, and `attempts = attempts + 1` atomically. Thus two workers can **never** execute the same job simultaneously even if Redis delivers a duplicate notification or during failover.

## 4. Explicit Job State Machine
- **States:** `PENDING`, `WAITING_FOR_DEPS`, `SCHEDULED`, `QUEUED`, `RUNNING`, `COMPLETED`, `RETRYING`, `DEAD_LETTER`.
- **Enforced Transitions:**
  - `PENDING -> WAITING_FOR_DEPS | SCHEDULED | QUEUED`
  - `WAITING_FOR_DEPS -> QUEUED | DEAD_LETTER` (if parent fails permanently and cascades, or `QUEUED` when all parents reach `COMPLETED`)
  - `SCHEDULED -> QUEUED` (when `run_at <= now`)
  - `QUEUED -> RUNNING` (atomic worker claim)
  - `RUNNING -> COMPLETED | RETRYING | DEAD_LETTER | QUEUED` (`QUEUED` only via lease reaper on worker crash when retries remain)
  - `RETRYING -> SCHEDULED | QUEUED | DEAD_LETTER`
  - `DEAD_LETTER -> QUEUED` (explicit manual replay via `POST /api/v1/dlq/{id}/replay`)
- Every state transition passes through a single pure domain validator `validate_transition(current, target)` so invalid transitions raise an explicit domain error.

## 5. Idempotency Semantics
- **Decision:** Enforce a `UNIQUE` index on `jobs(idempotency_key)` where `idempotency_key IS NOT NULL`. On `POST /api/v1/jobs`, if `idempotency_key` already exists, return HTTP `200 OK` with the existing job record and `"deduplicated": true` header/body flag without re-enqueueing. (Invalid payloads return `400`, missing resources `404`, DAG cycles `400`/`422`, state conflicts `409`).

## 6. Exponential Backoff with Full Jitter
- **Decision:** `delay = random.uniform(0, min(max_backoff_sec, base_backoff_sec * (2 ** attempt)))` (full jitter per AWS Architecture Blog recommendation), bounded by `MAX_BACKOFF_SEC` (default 60s) and `BASE_BACKOFF_SEC` (default 1.0s).

## 7. DAG Dependency Resolution & Cycle Detection
- **Decision:** On job submission with `depends_on: list[UUID]`:
  - Verify all referenced parent IDs exist (return `404` if missing).
  - Run cycle detection (DFS/Kahn traversal over `job_dependencies` + new edges) before committing; reject cycles with HTTP `400` (`CYCLE_DETECTED`).
  - If any parent is not yet `COMPLETED`, create the job in `WAITING_FOR_DEPS` with `pending_deps_count`. When a parent transitions to `COMPLETED`, an atomic transaction decrements `pending_deps_count` on children and transitions children reaching `0` to `QUEUED` (or `SCHEDULED` if `run_at` is in the future) and pushes them to Redis.

## 8. Structured JSON Logging & Graceful Shutdown
- **Decision:** All services (`api`, `scheduler`, `worker`) emit single-line JSON logs containing `timestamp`, `level`, `service`, `worker_id`, `job_id`, `attempt`, `latency_ms`, and `message`, and handle `SIGINT`/`SIGTERM` by stopping new job acquisition and waiting for in-flight jobs (or releasing leases cleanly on timeout).

## 9. Frontend Observability UI Stack
- **Decision:** React 18 + Vite + TypeScript + Tailwind CSS + Recharts (or Next.js App Router — using Vite + React + Tailwind + Recharts for fast build, lightweight Docker nginx/node serving, and zero SSR overhead for a real-time SSE dashboard). Wait: `AGENT.md` mentions `React / Next.js + Tailwind CSS + Recharts`; we'll scaffold a clean **Next.js (App Router) or Vite+React** app — actually Vite + React + Tailwind + Recharts (or Next.js) both work great; let's check if Next.js or Vite builds cleaner in Docker. Vite + React + TypeScript + Tailwind CSS + Recharts is super crisp, fast, and avoids SSR hydration mismatches with live SSE streams, OR Next.js static/standalone works too. Let's use **Next.js 15 (or 14) with App Router + Tailwind CSS + Recharts** if `create-next-app` / `npm install` is smooth, or Vite + React if simpler — both satisfy "React/Next.js + Tailwind CSS + Recharts". Using Next.js with `'use client'` dashboard components gives exact alignment with the prompt while keeping everything clean.
