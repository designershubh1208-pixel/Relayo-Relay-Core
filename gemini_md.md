# GEMINI.md — Context & Coding Standards

## Architecture Philosophy
You are building a **robust, resume-grade Distributed Task Scheduler & Worker Engine**. Treat the backend as the centerpiece: every line of code should prioritize **correctness under concurrency, crash recovery, clean modular boundaries, and observability**.

## Coding Standards
- **Clean Modularity:** Separate HTTP/API handlers, domain state machine logic, DB repositories, queue adapters, scheduler loops, and worker executors.
- **Structured Logging:** Emit JSON logs with `timestamp`, `level`, `service`, `worker_id`, `job_id`, `attempt`, and `latency_ms`.
- **Graceful Shutdown:** Trap `SIGINT`/`SIGTERM` on API, scheduler, and workers so in-flight jobs finish or release leases cleanly.
- **Configuration via Environment:** Use `.env` / env vars (`DATABASE_URL`, `REDIS_URL`, `WORKER_ID`, `CONCURRENCY`, `LEASE_TTL_SEC`, `HEARTBEAT_INTERVAL_SEC`). Provide `.env.example`.
- **Strict Validation:** Validate all API payloads, return consistent JSON errors (`{ "error": { "code", "message", "field" } }`), and use proper HTTP status codes (`202`, `400`, `404`, `409`, `500`).
- **Testing:** Write unit tests for the state machine, backoff math, and DAG resolver; write integration tests for concurrent claiming, idempotency, retries, and DLQ replay.

## Autonomous Execution Rules
- **Do not ask the user for permission** to create files, install packages, run tests, edit schemas, or execute Docker/build commands.
- Work in a tight loop: **Design → Implement → Test → Verify → Fix if needed → Update Checklist → Next Phase**.
- Never leave placeholder `TODO` stubs for core backend logic (claiming, heartbeats, backoff, DAG, DLQ).
- Keep the final `README.md` portfolio-ready with an architecture diagram (ASCII/Mermaid), one-command run instructions, API examples, and real measured benchmark numbers.