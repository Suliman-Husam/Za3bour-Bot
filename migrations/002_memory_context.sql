-- ============================================================
-- Za3bour AI - migration 002: memory & context engineering
-- ============================================================
-- Additive and idempotent only: no DROP, no TRUNCATE, no DELETE.
-- database.py applies the same statements automatically at startup.
-- This file exists for manual application (Neon SQL editor / psql).

-- ------------------------------------------------------------
-- 1. Diary idempotency (one post per guild per 12h slot)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS diary_posts (
    guild_id BIGINT NOT NULL,
    slot_key TEXT NOT NULL,
    message_id BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (guild_id, slot_key)
);

-- ------------------------------------------------------------
-- 2. Fact versioning / correction protocol
-- ------------------------------------------------------------
ALTER TABLE user_facts ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'general';
ALTER TABLE user_facts ADD COLUMN IF NOT EXISTS importance REAL NOT NULL DEFAULT 0.5;
ALTER TABLE user_facts ADD COLUMN IF NOT EXISTS source_message_id BIGINT;
ALTER TABLE user_facts ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE user_facts ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';
ALTER TABLE user_facts ADD COLUMN IF NOT EXISTS superseded_at TIMESTAMPTZ;

-- Append-only archive of every previous fact version.
CREATE TABLE IF NOT EXISTS user_fact_history (
    id BIGSERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    fact_key TEXT NOT NULL,
    fact_value TEXT NOT NULL,
    confidence REAL,
    source TEXT,
    share_scope TEXT,
    status TEXT,
    version INTEGER,
    reason TEXT,
    source_message_id BIGINT,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_user_fact_history_user
    ON user_fact_history (guild_id, user_id, fact_key, recorded_at DESC);

-- ------------------------------------------------------------
-- 3. Episodic memory ledger (summarized events, not transcripts)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS memory_episodes (
    id BIGSERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    channel_id BIGINT,
    owner_user_id BIGINT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'conversation',
    title TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL,
    participants BIGINT[] NOT NULL DEFAULT '{}',
    source_message_ids BIGINT[] NOT NULL DEFAULT '{}',
    importance REAL NOT NULL DEFAULT 0.5,
    confidence REAL NOT NULL DEFAULT 0.7,
    visibility_scope TEXT NOT NULL DEFAULT 'participants',
    related_fact_keys TEXT[] NOT NULL DEFAULT '{}',
    related_episode_ids BIGINT[] NOT NULL DEFAULT '{}',
    content_hash TEXT NOT NULL UNIQUE,
    embedding VECTOR(768),
    event_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_accessed_at TIMESTAMPTZ,
    access_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_memory_episodes_guild
    ON memory_episodes (guild_id, event_timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_memory_episodes_participants
    ON memory_episodes USING GIN (participants);
CREATE INDEX IF NOT EXISTS idx_memory_episodes_embedding
    ON memory_episodes USING hnsw (embedding vector_cosine_ops);
