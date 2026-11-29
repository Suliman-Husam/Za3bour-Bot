-- Za3bour AI — V7 additive migration
-- Safe to run on an existing database: no DROP, no TRUNCATE, no bulk deletes.
-- database.py applies the same statements automatically at startup.

ALTER TABLE user_facts
    ADD COLUMN IF NOT EXISTS share_scope TEXT NOT NULL DEFAULT 'private';

CREATE TABLE IF NOT EXISTS daily_image_counts (
    guild_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    quota_date DATE NOT NULL,
    image_count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, user_id, quota_date)
);

CREATE TABLE IF NOT EXISTS zaboor_knowledge (
    id BIGSERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    scope TEXT NOT NULL DEFAULT 'server_public',
    category TEXT NOT NULL DEFAULT 'general',
    knowledge_key TEXT NOT NULL,
    knowledge_value TEXT NOT NULL,
    source TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (guild_id, scope, category, knowledge_key)
);
CREATE INDEX IF NOT EXISTS idx_zaboor_knowledge_lookup
    ON zaboor_knowledge (guild_id, scope, category);

CREATE TABLE IF NOT EXISTS proactive_history (
    id BIGSERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    channel_id BIGINT NOT NULL,
    message_text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_proactive_history_recent
    ON proactive_history (guild_id, channel_id, created_at DESC);

CREATE TABLE IF NOT EXISTS movie_history (
    id BIGSERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    movie_key TEXT NOT NULL,
    movie_name TEXT NOT NULL,
    watched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (guild_id, movie_key)
);
CREATE INDEX IF NOT EXISTS idx_movie_history_recent
    ON movie_history (guild_id, watched_at DESC);

CREATE TABLE IF NOT EXISTS movie_schedule (
    guild_id BIGINT PRIMARY KEY,
    last_watched_at TIMESTAMPTZ,
    next_allowed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS bored_daily_roll (
    guild_id BIGINT NOT NULL,
    roll_date DATE NOT NULL,
    attempted BOOLEAN NOT NULL DEFAULT FALSE,
    sent BOOLEAN NOT NULL DEFAULT FALSE,
    message_id BIGINT,
    PRIMARY KEY (guild_id, roll_date)
);

CREATE TABLE IF NOT EXISTS bored_interactions (
    message_id BIGINT PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    channel_id BIGINT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    choice TEXT,
    actor_user_id BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    claimed_at TIMESTAMPTZ
);
