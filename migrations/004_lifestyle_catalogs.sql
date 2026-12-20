-- ============================================================
-- Za3bour AI - migration 004: lifestyle catalogs & routine state
-- ============================================================
-- Additive and idempotent only: no DROP, no TRUNCATE, no DELETE.
-- database.py applies the same statements automatically at startup.

-- Unified content history: prevents repeating games/movies/shows.
CREATE TABLE IF NOT EXISTS lifestyle_history (
    id BIGSERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    activity_type TEXT NOT NULL,
    content_id TEXT NOT NULL,
    content_title TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'active'
);
CREATE INDEX IF NOT EXISTS idx_lifestyle_history_recent
    ON lifestyle_history (guild_id, activity_type, started_at DESC);

-- Persisted current routine state, restored after a restart.
CREATE TABLE IF NOT EXISTS lifestyle_state (
    guild_id BIGINT PRIMARY KEY,
    activity_type TEXT,
    activity_name TEXT,
    content_id TEXT,
    previous_type TEXT,
    previous_name TEXT,
    started_at TIMESTAMPTZ,
    next_at TIMESTAMPTZ,
    period TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
