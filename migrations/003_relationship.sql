-- ============================================================
-- Za3bour AI - migration 003: relationship state
-- ============================================================
-- Additive and idempotent only: no DROP, no TRUNCATE, no DELETE.
-- database.py applies the same statement automatically at startup.

CREATE TABLE IF NOT EXISTS relationship_state (
    guild_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    familiarity REAL NOT NULL DEFAULT 0.10,
    trust REAL NOT NULL DEFAULT 0.30,
    affection REAL NOT NULL DEFAULT 0.30,
    interaction_count INTEGER NOT NULL DEFAULT 0,
    shared_experiences INTEGER NOT NULL DEFAULT 0,
    boundaries JSONB NOT NULL DEFAULT '[]'::jsonb,
    communication_style TEXT NOT NULL DEFAULT 'auto',
    summary TEXT NOT NULL DEFAULT '',
    last_interaction_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (guild_id, user_id)
);
