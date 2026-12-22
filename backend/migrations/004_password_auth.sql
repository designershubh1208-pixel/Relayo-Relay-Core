-- Migration 004: Self-contained password authentication (no external SMTP required)

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS password_hash TEXT;
