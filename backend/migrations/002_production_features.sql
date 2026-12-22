-- Migration 002: Real-world production features
-- Adds CANCELLED state, per-job timeout_sec, callback_url, and recurring_schedules table.

ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_status_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_status_check CHECK (
    status IN (
        'PENDING',
        'WAITING_FOR_DEPS',
        'SCHEDULED',
        'QUEUED',
        'RUNNING',
        'COMPLETED',
        'RETRYING',
        'DEAD_LETTER',
        'CANCELLED'
    )
);

ALTER TABLE jobs
    ADD COLUMN IF NOT EXISTS timeout_sec DOUBLE PRECISION CHECK (timeout_sec IS NULL OR timeout_sec > 0),
    ADD COLUMN IF NOT EXISTS callback_url TEXT;

CREATE TABLE IF NOT EXISTS recurring_schedules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    cron_expr TEXT,
    interval_seconds INTEGER CHECK (interval_seconds IS NULL OR interval_seconds >= 5),
    job_type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    priority INTEGER NOT NULL DEFAULT 5 CHECK (priority >= 0 AND priority <= 100),
    max_retries INTEGER NOT NULL DEFAULT 3 CHECK (max_retries >= 0 AND max_retries <= 50),
    timeout_sec DOUBLE PRECISION CHECK (timeout_sec IS NULL OR timeout_sec > 0),
    callback_url TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    last_run_at TIMESTAMPTZ,
    next_run_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (cron_expr IS NOT NULL OR interval_seconds IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_recurring_schedules_due
    ON recurring_schedules (next_run_at ASC)
    WHERE enabled = TRUE;
