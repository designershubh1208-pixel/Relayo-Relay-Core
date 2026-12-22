-- Migration 003: Multi-tenant users, email OTPs, REC-XXXXXXXXXXXX API keys, and tenant isolation

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    verified_at TIMESTAMPTZ,
    worker_slots INTEGER NOT NULL DEFAULT 3 CHECK (worker_slots >= 1 AND worker_slots <= 100),
    workers_started_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email_lower
    ON users (LOWER(email));

CREATE TABLE IF NOT EXISTS email_otps (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    otp_hash TEXT NOT NULL,
    pending_key_id UUID,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_email_otps_user_created
    ON email_otps (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    key_preview TEXT NOT NULL,
    activated_at TIMESTAMPTZ,
    last_used_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_api_keys_user_created
    ON api_keys (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_api_keys_active_hash
    ON api_keys (key_hash)
    WHERE revoked_at IS NULL AND activated_at IS NOT NULL;

ALTER TABLE jobs
    ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES users(id) ON DELETE CASCADE;

DROP INDEX IF EXISTS uq_jobs_idempotency_key;

CREATE UNIQUE INDEX IF NOT EXISTS uq_jobs_user_idempotency_key
    ON jobs (user_id, idempotency_key)
    WHERE user_id IS NOT NULL AND idempotency_key IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_jobs_global_idempotency_key
    ON jobs (idempotency_key)
    WHERE user_id IS NULL AND idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_user_status_priority
    ON jobs (user_id, status, priority DESC, created_seq ASC)
    WHERE status = 'QUEUED';

CREATE INDEX IF NOT EXISTS idx_jobs_user_running
    ON jobs (user_id)
    WHERE status = 'RUNNING';

ALTER TABLE recurring_schedules
    ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES users(id) ON DELETE CASCADE;

ALTER TABLE recurring_schedules
    DROP CONSTRAINT IF EXISTS recurring_schedules_name_key;

CREATE UNIQUE INDEX IF NOT EXISTS uq_schedules_user_name
    ON recurring_schedules (user_id, name)
    WHERE user_id IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_schedules_global_name
    ON recurring_schedules (name)
    WHERE user_id IS NULL;

ALTER TABLE dead_letter_jobs
    ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES users(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_dlq_user_failed
    ON dead_letter_jobs (user_id, failed_at DESC);
