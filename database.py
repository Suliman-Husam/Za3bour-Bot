#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PostgreSQL (Neon) database layer for Za3bour.
V6 changes (RAG, Vision, Proactive, Lifestyle):
  - Enabled pgvector extension (safe).
  - Added conversation_summaries table with vector(768) embeddings.
  - Added activity_log for AI lifestyle tracking.
  - Added proactive_channels & proactive_state for proactive engagement.
  - All existing tables and methods preserved intact.
"""

import os
import json
import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone, date

import asyncpg
from pgvector.asyncpg import register_vector

logger = logging.getLogger(__name__)


class UserProfileDB:
    """PostgreSQL manager for user profiles, memory, facts, mood, and daily state."""

    _JSONB_FIELDS = (
        "games", "interests", "movie_preferences", "known_topics",
        "recent_topics", "notes", "problem_history", "moderation_history",
    )

    def __init__(self):
        self.pool: Optional[asyncpg.Pool] = None
        self.database_url = os.getenv("DATABASE_URL")

    async def connect(self):
        if not self.database_url:
            logger.error("❌ DATABASE_URL missing; DB disabled.")
            self.pool = None
            return
        if self.pool is not None:
            return
        try:
            self.pool = await asyncpg.create_pool(
                dsn=self.database_url,
                min_size=1,
                max_size=10,
                command_timeout=30,
                init=self._init_connection
            )
            await self._init_tables()
            logger.info("✅ PostgreSQL pool initialized with pgvector support.")
        except Exception as e:
            logger.error(f"❌ Failed to connect to PostgreSQL: {type(e).__name__}")
            self.pool = None
            raise

    async def _init_connection(self, conn):
        try:
            await register_vector(conn)
        except Exception as e:
            logger.warning(f"pgvector registration warning: {e}")

    async def close(self):
        if self.pool is not None:
            try:
                await self.pool.close()
                logger.info("🔒 PostgreSQL pool closed.")
            except Exception as e:
                logger.error(f"Error closing pool: {type(e).__name__}")
            finally:
                self.pool = None

    async def _init_tables(self):
        if self.pool is None:
            return
        
        # Enable pgvector safely
        async with self.pool.acquire() as conn:
            try:
                await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                logger.info("✅ pgvector extension enabled/verified.")
            except Exception as e:
                logger.error(f"Failed to enable pgvector: {e}")

        ddl = """
        CREATE TABLE IF NOT EXISTS user_profiles (
            guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
            username TEXT, display_name TEXT, preferred_name TEXT,
            first_seen TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            last_seen TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            interaction_count INTEGER NOT NULL DEFAULT 0,
            communication_style TEXT NOT NULL DEFAULT 'normal',
            summary TEXT NOT NULL DEFAULT '',
            games JSONB NOT NULL DEFAULT '[]'::jsonb,
            interests JSONB NOT NULL DEFAULT '[]'::jsonb,
            movie_preferences JSONB NOT NULL DEFAULT '[]'::jsonb,
            known_topics JSONB NOT NULL DEFAULT '[]'::jsonb,
            recent_topics JSONB NOT NULL DEFAULT '[]'::jsonb,
            notes JSONB NOT NULL DEFAULT '[]'::jsonb,
            problem_history JSONB NOT NULL DEFAULT '[]'::jsonb,
            moderation_history JSONB NOT NULL DEFAULT '[]'::jsonb,
            PRIMARY KEY (guild_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_user_profiles_username ON user_profiles (LOWER(username));
        CREATE INDEX IF NOT EXISTS idx_user_profiles_display_name ON user_profiles (LOWER(display_name));

        CREATE TABLE IF NOT EXISTS user_memories (
            id BIGSERIAL PRIMARY KEY, guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
            category TEXT NOT NULL DEFAULT 'general', fact TEXT NOT NULL,
            confidence REAL NOT NULL DEFAULT 0.5, importance REAL NOT NULL DEFAULT 0.5,
            active BOOLEAN NOT NULL DEFAULT TRUE, source TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_user_memories_user ON user_memories (guild_id, user_id, active);
        CREATE UNIQUE INDEX IF NOT EXISTS uniq_user_memories_fact ON user_memories (guild_id, user_id, LOWER(fact));

        CREATE TABLE IF NOT EXISTS user_interests (
            guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL, interest TEXT NOT NULL,
            confidence REAL NOT NULL DEFAULT 0.5, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id, interest)
        );

        CREATE TABLE IF NOT EXISTS user_preferences (
            guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL, pref_key TEXT NOT NULL,
            pref_value TEXT NOT NULL, confidence REAL NOT NULL DEFAULT 0.5,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id, pref_key)
        );

        CREATE TABLE IF NOT EXISTS user_recent_topics (
            id BIGSERIAL PRIMARY KEY, guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
            topic TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_recent_topics_user ON user_recent_topics (guild_id, user_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS user_mood_state (
            guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
            interaction_state TEXT NOT NULL DEFAULT 'neutral',
            recent_sentiment REAL NOT NULL DEFAULT 0.0, affinity REAL NOT NULL DEFAULT 0.0,
            last_updated TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id)
        );

        CREATE TABLE IF NOT EXISTS moderation_events (
            id BIGSERIAL PRIMARY KEY, guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
            timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(), reason TEXT,
            duration_minutes INTEGER DEFAULT 0, severity INTEGER DEFAULT 0,
            action TEXT, executed BOOLEAN DEFAULT FALSE, error TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_moderation_user ON moderation_events (guild_id, user_id, timestamp DESC);

        CREATE TABLE IF NOT EXISTS daily_mood_state (
            guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL, roll_date DATE NOT NULL,
            rolled_sick BOOLEAN NOT NULL DEFAULT FALSE, rolled_tired BOOLEAN NOT NULL DEFAULT FALSE,
            rolled_sad BOOLEAN NOT NULL DEFAULT FALSE, rolled_normal BOOLEAN NOT NULL DEFAULT FALSE,
            last_updated TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id, roll_date)
        );

        CREATE TABLE IF NOT EXISTS user_facts (
            guild_id BIGINT NOT NULL, user_id BIGINT NOT NULL, fact_key TEXT NOT NULL,
            fact_value TEXT NOT NULL, confidence REAL NOT NULL DEFAULT 0.8,
            source TEXT DEFAULT 'ai', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id, fact_key)
        );
        CREATE INDEX IF NOT EXISTS idx_user_facts_user ON user_facts (guild_id, user_id);

        CREATE TABLE IF NOT EXISTS conversation_summaries (
            id BIGSERIAL PRIMARY KEY,
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            channel_id BIGINT NOT NULL,
            summary_text TEXT NOT NULL,
            embedding VECTOR(768),
            message_count INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_conv_summaries_user ON conversation_summaries (guild_id, user_id);
        CREATE INDEX IF NOT EXISTS idx_conv_summaries_embedding ON conversation_summaries USING hnsw (embedding vector_cosine_ops);

        CREATE TABLE IF NOT EXISTS activity_log (
            id BIGSERIAL PRIMARY KEY,
            guild_id BIGINT NOT NULL,
            activity_type TEXT NOT NULL,
            activity_name TEXT NOT NULL,
            started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            ended_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS idx_activity_log_guild ON activity_log (guild_id, started_at DESC);

        CREATE TABLE IF NOT EXISTS proactive_channels (
            guild_id BIGINT NOT NULL,
            channel_id BIGINT NOT NULL,
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, channel_id)
        );

        CREATE TABLE IF NOT EXISTS proactive_state (
            guild_id BIGINT NOT NULL,
            channel_id BIGINT NOT NULL,
            last_human_message_at TIMESTAMPTZ,
            last_proactive_at TIMESTAMPTZ,
            PRIMARY KEY (guild_id, channel_id)
        );

        -- V7: daily image quota (additive only)
        CREATE TABLE IF NOT EXISTS daily_image_counts (
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            quota_date DATE NOT NULL,
            image_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (guild_id, user_id, quota_date)
        );

        -- V7: curated knowledge managed by /zaboor_knowledge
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

        -- V7: proactive message fingerprints to prevent repetition
        CREATE TABLE IF NOT EXISTS proactive_history (
            id BIGSERIAL PRIMARY KEY,
            guild_id BIGINT NOT NULL,
            channel_id BIGINT NOT NULL,
            message_text TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_proactive_history_recent
            ON proactive_history (guild_id, channel_id, created_at DESC);

        -- V7: movie history / cadence (no reuse of a fixed in-code list)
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

        -- V7: one daily bored roll and at most one reaction per message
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
        """
        async with self.pool.acquire() as conn:
            await conn.execute(ddl)
        logger.info("✅ Database schema ready (incl. RAG, Lifestyle, Proactive).")
        await self._apply_safe_migrations()

    async def _apply_safe_migrations(self):
        if self.pool is None: return
        migrations = [
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS preferred_name TEXT",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS games JSONB NOT NULL DEFAULT '[]'::jsonb",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS interests JSONB NOT NULL DEFAULT '[]'::jsonb",
            # V7: sharing scope for remembered facts. Additive only.
            "ALTER TABLE user_facts ADD COLUMN IF NOT EXISTS share_scope TEXT NOT NULL DEFAULT 'private'",
        ]
        async with self.pool.acquire() as conn:
            for sql in migrations:
                try:
                    await conn.execute(sql)
                except Exception as e:
                    logger.warning(f"safe migration skipped: {type(e).__name__}")

    @staticmethod
    def _as_dt(value) -> datetime:
        if isinstance(value, datetime): return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        if isinstance(value, str):
            try: return datetime.fromisoformat(value.replace('Z', '+00:00'))
            except Exception: return datetime.now(timezone.utc)
        return datetime.now(timezone.utc)

    @staticmethod
    def _parse_json_field(value, default):
        if value is None: return default
        if isinstance(value, (list, dict)): return value
        if isinstance(value, str):
            try: return json.loads(value)
            except Exception: return default
        return default

    @staticmethod
    def _to_jsonb(value) -> str:
        if value is None: return json.dumps([])
        try: return json.dumps(value, ensure_ascii=False, default=str)
        except Exception: return json.dumps([])

    # ------------------------------------------------------------------
    # V6: RAG & Embeddings
    # ------------------------------------------------------------------
    async def save_conversation_summary(self, guild_id: int, user_id: int, channel_id: int, summary_text: str, embedding: List[float], message_count: int = 10):
        if self.pool is None or not embedding: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO conversation_summaries (guild_id, user_id, channel_id, summary_text, embedding, message_count)
                    VALUES ($1, $2, $3, $4, $5, $6)
                    """,
                    guild_id, user_id, channel_id, summary_text, embedding, message_count
                )
            return True
        except Exception as e:
            logger.error(f"save_conversation_summary error: {type(e).__name__}")
            return False

    async def search_similar_summaries(self, guild_id: int, user_id: int, query_embedding: List[float], limit: int = 3) -> List[Dict[str, Any]]:
        if self.pool is None or not query_embedding: return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT summary_text, created_at, (embedding <=> $1) as distance
                    FROM conversation_summaries
                    WHERE guild_id = $2 AND user_id = $3
                    ORDER BY embedding <=> $1
                    LIMIT $4
                    """,
                    query_embedding, guild_id, user_id, limit
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"search_similar_summaries error: {type(e).__name__}")
            return []

    # ------------------------------------------------------------------
    # V6: Lifestyle Activity Log
    # ------------------------------------------------------------------
    async def log_activity_start(self, guild_id: int, activity_type: str, activity_name: str):
        if self.pool is None: return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    INSERT INTO activity_log (guild_id, activity_type, activity_name)
                    VALUES ($1, $2, $3) RETURNING id
                    """,
                    guild_id, activity_type, activity_name
                )
                return row['id'] if row else None
        except Exception as e:
            logger.error(f"log_activity_start error: {type(e).__name__}")
            return None

    async def log_activity_end(self, activity_id: int):
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    "UPDATE activity_log SET ended_at = NOW() WHERE id = $1",
                    activity_id
                )
            return True
        except Exception as e:
            logger.error(f"log_activity_end error: {type(e).__name__}")
            return False

    async def get_recent_activities(self, guild_id: int, limit: int = 10) -> List[str]:
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    "SELECT activity_name FROM activity_log WHERE guild_id = $1 ORDER BY started_at DESC LIMIT $2",
                    guild_id, limit
                )
                return [r['activity_name'] for r in rows]
        except Exception as e:
            logger.error(f"get_recent_activities error: {type(e).__name__}")
            return []

    # ------------------------------------------------------------------
    # V6: Proactive Engagement
    # ------------------------------------------------------------------
    async def add_proactive_channel(self, guild_id: int, channel_id: int) -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    "INSERT INTO proactive_channels (guild_id, channel_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
                    guild_id, channel_id
                )
            return True
        except Exception as e:
            logger.error(f"add_proactive_channel error: {type(e).__name__}")
            return False

    async def remove_proactive_channel(self, guild_id: int, channel_id: int) -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    "DELETE FROM proactive_channels WHERE guild_id = $1 AND channel_id = $2",
                    guild_id, channel_id
                )
            return True
        except Exception as e:
            logger.error(f"remove_proactive_channel error: {type(e).__name__}")
            return False

    async def get_proactive_channels(self, guild_id: int) -> List[int]:
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    "SELECT channel_id FROM proactive_channels WHERE guild_id = $1 AND enabled = TRUE",
                    guild_id
                )
                return [r['channel_id'] for r in rows]
        except Exception as e:
            logger.error(f"get_proactive_channels error: {type(e).__name__}")
            return []

    async def update_proactive_state(self, guild_id: int, channel_id: int, is_human: bool = False, is_proactive: bool = False):
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                if is_human:
                    await conn.execute(
                        """
                        INSERT INTO proactive_state (guild_id, channel_id, last_human_message_at)
                        VALUES ($1, $2, NOW())
                        ON CONFLICT (guild_id, channel_id) DO UPDATE SET last_human_message_at = NOW()
                        """,
                        guild_id, channel_id
                    )
                elif is_proactive:
                    await conn.execute(
                        """
                        INSERT INTO proactive_state (guild_id, channel_id, last_proactive_at)
                        VALUES ($1, $2, NOW())
                        ON CONFLICT (guild_id, channel_id) DO UPDATE SET last_proactive_at = NOW()
                        """,
                        guild_id, channel_id
                    )
            return True
        except Exception as e:
            logger.error(f"update_proactive_state error: {type(e).__name__}")
            return False

    async def get_proactive_state(self, guild_id: int, channel_id: int) -> Optional[Dict[str, Any]]:
        if self.pool is None: return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT * FROM proactive_state WHERE guild_id = $1 AND channel_id = $2",
                    guild_id, channel_id
                )
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"get_proactive_state error: {type(e).__name__}")
            return None

    # ------------------------------------------------------------------
    # Existing methods (Preserved exactly)
    # ------------------------------------------------------------------
    async def get_user_profile(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        if self.pool is None: return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow("SELECT * FROM user_profiles WHERE guild_id=$1 AND user_id=$2", guild_id, user_id)
                if not row: return None
                profile = dict(row)
                for f in self._JSONB_FIELDS:
                    profile[f] = self._parse_json_field(profile.get(f), [])
                return profile
        except Exception as e:
            logger.error(f"get_user_profile error: {type(e).__name__}")
            return None

    async def save_user_profile(self, guild_id: int, user_id: int, profile: Dict[str, Any]) -> bool:
        if self.pool is None: return False
        try:
            games_json = self._to_jsonb(profile.get("games") or [])
            interests_json = self._to_jsonb(profile.get("interests") or [])
            movie_prefs_json = self._to_jsonb(profile.get("movie_preferences") or [])
            known_topics_json = self._to_jsonb(profile.get("known_topics") or [])
            recent_topics_json = self._to_jsonb(profile.get("recent_topics") or [])
            notes_json = self._to_jsonb(profile.get("notes") or [])
            problem_history_json = self._to_jsonb(profile.get("problem_history") or [])
            moderation_history_json = self._to_jsonb(profile.get("moderation_history") or [])

            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO user_profiles
                        (guild_id, user_id, username, display_name, preferred_name, first_seen, last_seen, interaction_count, communication_style, summary, games, interests, movie_preferences, known_topics, recent_topics, notes, problem_history, moderation_history)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11::jsonb,$12::jsonb,$13::jsonb,$14::jsonb,$15::jsonb,$16::jsonb,$17::jsonb,$18::jsonb)
                    ON CONFLICT (guild_id, user_id) DO UPDATE SET
                        username = EXCLUDED.username, display_name = EXCLUDED.display_name,
                        preferred_name = COALESCE(EXCLUDED.preferred_name, user_profiles.preferred_name),
                        last_seen = EXCLUDED.last_seen, interaction_count = EXCLUDED.interaction_count,
                        communication_style = EXCLUDED.communication_style, summary = EXCLUDED.summary,
                        games = EXCLUDED.games, interests = EXCLUDED.interests,
                        movie_preferences = EXCLUDED.movie_preferences, known_topics = EXCLUDED.known_topics,
                        recent_topics = EXCLUDED.recent_topics, notes = EXCLUDED.notes,
                        problem_history = EXCLUDED.problem_history, moderation_history = EXCLUDED.moderation_history
                    """,
                    guild_id, user_id, profile.get("username"), profile.get("display_name"), profile.get("preferred_name"),
                    self._as_dt(profile.get("first_seen")), self._as_dt(profile.get("last_seen")),
                    int(profile.get("interaction_count", 0)), profile.get("communication_style", "normal"), profile.get("summary", ""),
                    games_json, interests_json, movie_prefs_json, known_topics_json, recent_topics_json, notes_json, problem_history_json, moderation_history_json
                )
            return True
        except Exception as e:
            logger.error(f"save_user_profile error: {type(e).__name__}")
            return False

    async def update_user_profile_basic(self, guild_id: int, user_id: int, username: str = None, display_name: str = None):
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO user_profiles (guild_id, user_id, username, display_name, first_seen, last_seen, interaction_count)
                    VALUES ($1,$2,$3,$4,NOW(),NOW(),1)
                    ON CONFLICT (guild_id, user_id) DO UPDATE SET
                        username = COALESCE(EXCLUDED.username, user_profiles.username),
                        display_name = COALESCE(EXCLUDED.display_name, user_profiles.display_name),
                        last_seen = NOW(), interaction_count = user_profiles.interaction_count + 1
                    """,
                    guild_id, user_id, username, display_name
                )
            return True
        except Exception as e:
            logger.error(f"update_user_profile_basic error: {type(e).__name__}")
            return False

    async def delete_user_profile(self, guild_id: int, user_id: int) -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                async with conn.transaction():
                    for t in ("user_profiles", "user_memories", "user_interests", "user_preferences", "user_recent_topics", "user_mood_state", "moderation_events", "daily_mood_state", "user_facts", "conversation_summaries"):
                        await conn.execute(f"DELETE FROM {t} WHERE guild_id=$1 AND user_id=$2", guild_id, user_id)
            return True
        except Exception as e:
            logger.error(f"delete_user_profile error: {type(e).__name__}")
            return False

    async def search_user_by_name(self, guild_id: int, name: str) -> Optional[Tuple[int, Dict[str, Any]]]:
        if self.pool is None or not name: return None
        nl = name.lower().strip()
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT * FROM user_profiles WHERE guild_id=$1 AND (LOWER(username)=$2 OR LOWER(display_name)=$2 OR LOWER(preferred_name)=$2) LIMIT 1",
                    guild_id, nl
                )
                if not row: return None
                profile = dict(row)
                for f in self._JSONB_FIELDS:
                    profile[f] = self._parse_json_field(profile.get(f), [])
                return (profile["user_id"], profile)
        except Exception as e:
            logger.error(f"search_user_by_name error: {type(e).__name__}")
            return None

    async def save_user_fact(self, guild_id: int, user_id: int, fact_key: str, fact_value: str, confidence: float = 0.8, source: str = "ai", share_scope: str = "private") -> bool:
        if self.pool is None or not fact_key or not fact_value: return False
        scope = share_scope if share_scope in ("private", "on_ask", "public") else "private"
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO user_facts (guild_id, user_id, fact_key, fact_value, confidence, source, share_scope)
                    VALUES ($1,$2,$3,$4,$5,$6,$7)
                    ON CONFLICT (guild_id, user_id, fact_key) DO UPDATE SET
                        fact_value = EXCLUDED.fact_value,
                        confidence = GREATEST(user_facts.confidence, EXCLUDED.confidence),
                        source = EXCLUDED.source,
                        share_scope = EXCLUDED.share_scope,
                        updated_at = NOW()
                    """,
                    guild_id, user_id, fact_key.strip().lower()[:60], fact_value.strip()[:300], confidence, source, scope
                )
            return True
        except Exception as e:
            logger.error(f"save_user_fact error: {type(e).__name__}")
            return False

    async def get_user_facts(self, guild_id: int, user_id: int, limit: int = 30) -> List[Dict[str, Any]]:
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    "SELECT fact_key, fact_value, confidence, updated_at FROM user_facts WHERE guild_id=$1 AND user_id=$2 ORDER BY confidence DESC, updated_at DESC LIMIT $3",
                    guild_id, user_id, limit
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"get_user_facts error: {type(e).__name__}")
            return []

    async def get_user_memories(self, guild_id: int, user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    "SELECT category, fact, confidence, importance, updated_at FROM user_memories WHERE guild_id=$1 AND user_id=$2 AND active=TRUE ORDER BY importance DESC, updated_at DESC LIMIT $3",
                    guild_id, user_id, limit
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"get_user_memories error: {type(e).__name__}")
            return []

    async def get_or_create_daily_mood_state(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        if self.pool is None: return None
        today = datetime.now(timezone.utc).date()
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow("SELECT * FROM daily_mood_state WHERE guild_id=$1 AND user_id=$2 AND roll_date=$3", guild_id, user_id, today)
                if row: return dict(row)
                await conn.execute("INSERT INTO daily_mood_state (guild_id, user_id, roll_date) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING", guild_id, user_id, today)
                row = await conn.fetchrow("SELECT * FROM daily_mood_state WHERE guild_id=$1 AND user_id=$2 AND roll_date=$3", guild_id, user_id, today)
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"get_or_create_daily_mood_state error: {type(e).__name__}")
            return None

    async def update_daily_mood_flag(self, guild_id: int, user_id: int, flag: str, value: bool = True) -> bool:
        if self.pool is None: return False
        allowed = {"rolled_sick", "rolled_tired", "rolled_sad", "rolled_normal"}
        if flag not in allowed: return False
        today = datetime.now(timezone.utc).date()
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    f"INSERT INTO daily_mood_state (guild_id, user_id, roll_date, {flag}) VALUES ($1, $2, $3, $4) ON CONFLICT (guild_id, user_id, roll_date) DO UPDATE SET {flag} = EXCLUDED.{flag}, last_updated = NOW()",
                    guild_id, user_id, today, bool(value)
                )
            return True
        except Exception as e:
            logger.error(f"update_daily_mood_flag error: {type(e).__name__}")
            return False

    async def append_moderation_event(self, guild_id: int, user_id: int, entry: Dict[str, Any]) -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    "INSERT INTO moderation_events (guild_id, user_id, timestamp, reason, duration_minutes, severity, action, executed, error) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)",
                    guild_id, user_id, self._as_dt(entry.get("timestamp")), entry.get("reason"),
                    int(entry.get("duration", 0) or 0), int(entry.get("severity", 0) or 0),
                    entry.get("action", "timeout"), bool(entry.get("executed", False)), entry.get("error")
                )
            return True
        except Exception as e:
            logger.error(f"append_moderation_event error: {type(e).__name__}")
            return False

    async def migrate_from_json(self, json_data: Dict[str, Dict]) -> int:
        if self.pool is None: return 0
        migrated = 0
        for key, profile in json_data.items():
            try:
                parts = key.split(":")
                if len(parts) != 2: continue
                gid, uid = int(parts[0]), int(parts[1])
                prof = {k: profile.get(k) for k in ("username", "display_name", "games", "interests", "movie_preferences", "known_topics", "recent_topics", "notes", "problem_history", "moderation_history")}
                prof["first_seen"] = profile.get("first_seen") or datetime.now(timezone.utc)
                prof["last_seen"] = profile.get("last_seen") or datetime.now(timezone.utc)
                prof["interaction_count"] = int(profile.get("interaction_count", 0) or 0)
                prof["summary"] = profile.get("summary", "") or ""
                if await self.save_user_profile(gid, uid, prof): migrated += 1
            except Exception: pass
        return migrated

    # ------------------------------------------------------------------
    # V7: explicit memory, viewer-aware sharing and preference merging
    # ------------------------------------------------------------------
    async def get_user_facts_for_viewer(self, guild_id: int, user_id: int, viewer_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        """Only facts the owner allowed to share are visible to other members."""
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                if viewer_id == user_id:
                    rows = await conn.fetch(
                        "SELECT fact_key, fact_value, confidence, share_scope, updated_at FROM user_facts WHERE guild_id=$1 AND user_id=$2 ORDER BY confidence DESC, updated_at DESC LIMIT $3",
                        guild_id, user_id, limit
                    )
                else:
                    rows = await conn.fetch(
                        "SELECT fact_key, fact_value, confidence, share_scope, updated_at FROM user_facts WHERE guild_id=$1 AND user_id=$2 AND share_scope IN ('on_ask','public') ORDER BY confidence DESC, updated_at DESC LIMIT $3",
                        guild_id, user_id, limit
                    )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"get_user_facts_for_viewer error: {type(e).__name__}")
            return []

    async def upsert_preference_fact(self, guild_id: int, user_id: int, fact_key: str, fact_value: str, share_scope: str = "private", confidence: float = 0.95, source: str = "user") -> bool:
        """Merge a new preference into the existing fact instead of replacing it."""
        if self.pool is None or not fact_key or not fact_value: return False
        try:
            from memory_core import merge_fact_values, normalize_fact_key
            key = normalize_fact_key(fact_key)
            if not key:
                return False
            existing = await self.get_user_facts(guild_id, user_id, limit=50)
            old_value = next((f.get("fact_value") for f in existing if f.get("fact_key") == key), None)
            merged = merge_fact_values(old_value, fact_value)
            return await self.save_user_fact(guild_id, user_id, key, merged, confidence, source, share_scope)
        except Exception as e:
            logger.error(f"upsert_preference_fact error: {type(e).__name__}")
            return False

    # ------------------------------------------------------------------
    # V7: daily image quota (atomic upsert, race-safe)
    # ------------------------------------------------------------------
    async def consume_image_slot(self, guild_id: int, user_id: int, quota_date, max_slots: int = 2) -> Tuple[bool, int]:
        if self.pool is None: return (False, max_slots)
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    INSERT INTO daily_image_counts (guild_id, user_id, quota_date, image_count)
                    VALUES ($1, $2, $3, 1)
                    ON CONFLICT (guild_id, user_id, quota_date) DO UPDATE
                        SET image_count = daily_image_counts.image_count + 1
                        WHERE daily_image_counts.image_count < $4
                    RETURNING image_count
                    """,
                    guild_id, user_id, quota_date, max_slots
                )
                if row:
                    return (True, int(row["image_count"]))
                current = await conn.fetchrow(
                    "SELECT image_count FROM daily_image_counts WHERE guild_id=$1 AND user_id=$2 AND quota_date=$3",
                    guild_id, user_id, quota_date
                )
                return (False, int(current["image_count"]) if current else max_slots)
        except Exception as e:
            logger.error(f"consume_image_slot error: {type(e).__name__}")
            return (False, max_slots)

    async def get_image_count(self, guild_id: int, user_id: int, quota_date) -> int:
        if self.pool is None: return 0
        try:
            async with self.pool.acquire() as conn:
                value = await conn.fetchval(
                    "SELECT image_count FROM daily_image_counts WHERE guild_id=$1 AND user_id=$2 AND quota_date=$3",
                    guild_id, user_id, quota_date
                )
                return int(value or 0)
        except Exception as e:
            logger.error(f"get_image_count error: {type(e).__name__}")
            return 0

    # ------------------------------------------------------------------
    # V7: curated knowledge base
    # ------------------------------------------------------------------
    async def upsert_knowledge(self, guild_id: int, scope: str, category: str, knowledge_key: str, knowledge_value: str, source: str = "admin") -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO zaboor_knowledge (guild_id, scope, category, knowledge_key, knowledge_value, source)
                    VALUES ($1,$2,$3,$4,$5,$6)
                    ON CONFLICT (guild_id, scope, category, knowledge_key) DO UPDATE SET
                        knowledge_value = EXCLUDED.knowledge_value,
                        source = EXCLUDED.source, updated_at = NOW()
                    """,
                    guild_id, scope, category, knowledge_key.strip()[:120], knowledge_value.strip()[:1500], source[:200]
                )
            return True
        except Exception as e:
            logger.error(f"upsert_knowledge error: {type(e).__name__}")
            return False

    async def get_knowledge(self, guild_id: int, scope: str, category: str, knowledge_key: str) -> Optional[Dict[str, Any]]:
        if self.pool is None: return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT * FROM zaboor_knowledge WHERE guild_id=$1 AND scope=$2 AND category=$3 AND knowledge_key=$4",
                    guild_id, scope, category, knowledge_key.strip()[:120]
                )
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"get_knowledge error: {type(e).__name__}")
            return None

    async def search_knowledge(self, guild_id: int, query: str, limit: int = 12) -> List[Dict[str, Any]]:
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT scope, category, knowledge_key, knowledge_value, updated_at
                    FROM zaboor_knowledge
                    WHERE guild_id=$1 AND (
                        knowledge_key ILIKE '%' || $2 || '%'
                        OR knowledge_value ILIKE '%' || $2 || '%'
                        OR category ILIKE '%' || $2 || '%'
                    )
                    ORDER BY updated_at DESC LIMIT $3
                    """,
                    guild_id, (query or "").strip()[:120], limit
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"search_knowledge error: {type(e).__name__}")
            return []

    async def list_knowledge(self, guild_id: int, scope: Optional[str] = None, category: Optional[str] = None, limit: int = 25) -> List[Dict[str, Any]]:
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                if scope and category:
                    rows = await conn.fetch(
                        "SELECT scope, category, knowledge_key, knowledge_value, source, updated_at FROM zaboor_knowledge WHERE guild_id=$1 AND scope=$2 AND category=$3 ORDER BY updated_at DESC LIMIT $4",
                        guild_id, scope, category, limit
                    )
                elif scope:
                    rows = await conn.fetch(
                        "SELECT scope, category, knowledge_key, knowledge_value, source, updated_at FROM zaboor_knowledge WHERE guild_id=$1 AND scope=$2 ORDER BY updated_at DESC LIMIT $3",
                        guild_id, scope, limit
                    )
                else:
                    rows = await conn.fetch(
                        "SELECT scope, category, knowledge_key, knowledge_value, source, updated_at FROM zaboor_knowledge WHERE guild_id=$1 ORDER BY updated_at DESC LIMIT $2",
                        guild_id, limit
                    )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"list_knowledge error: {type(e).__name__}")
            return []

    async def delete_knowledge(self, guild_id: int, scope: str, category: str, knowledge_key: str) -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                result = await conn.execute(
                    "DELETE FROM zaboor_knowledge WHERE guild_id=$1 AND scope=$2 AND category=$3 AND knowledge_key=$4",
                    guild_id, scope, category, knowledge_key.strip()[:120]
                )
                return str(result).lower().endswith("1")
        except Exception as e:
            logger.error(f"delete_knowledge error: {type(e).__name__}")
            return False

    # ------------------------------------------------------------------
    # V7: proactive message fingerprints
    # ------------------------------------------------------------------
    async def save_proactive_message(self, guild_id: int, channel_id: int, message_text: str) -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    "INSERT INTO proactive_history (guild_id, channel_id, message_text) VALUES ($1,$2,$3)",
                    guild_id, channel_id, message_text[:1000]
                )
            return True
        except Exception as e:
            logger.error(f"save_proactive_message error: {type(e).__name__}")
            return False

    async def get_recent_proactive_messages(self, guild_id: int, channel_id: int, limit: int = 20) -> List[str]:
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    "SELECT message_text FROM proactive_history WHERE guild_id=$1 AND channel_id=$2 ORDER BY created_at DESC LIMIT $3",
                    guild_id, channel_id, limit
                )
                return [r["message_text"] for r in rows]
        except Exception as e:
            logger.error(f"get_recent_proactive_messages error: {type(e).__name__}")
            return []

    # ------------------------------------------------------------------
    # V7: movie history / cadence
    # ------------------------------------------------------------------
    async def get_movie_schedule(self, guild_id: int) -> Optional[Dict[str, Any]]:
        if self.pool is None: return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow("SELECT * FROM movie_schedule WHERE guild_id=$1", guild_id)
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"get_movie_schedule error: {type(e).__name__}")
            return None

    async def get_recent_movie_keys(self, guild_id: int, limit: int = 60) -> List[Dict[str, Any]]:
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    "SELECT movie_key, movie_name, watched_at FROM movie_history WHERE guild_id=$1 ORDER BY watched_at DESC LIMIT $2",
                    guild_id, limit
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"get_recent_movie_keys error: {type(e).__name__}")
            return []

    async def count_movies_since(self, guild_id: int, since_dt) -> int:
        if self.pool is None: return 0
        try:
            async with self.pool.acquire() as conn:
                value = await conn.fetchval(
                    "SELECT COUNT(*) FROM movie_history WHERE guild_id=$1 AND watched_at >= $2",
                    guild_id, since_dt
                )
                return int(value or 0)
        except Exception as e:
            logger.error(f"count_movies_since error: {type(e).__name__}")
            return 0

    async def record_movie(self, guild_id: int, movie_name: str, movie_key: str, min_gap_hours: float = 6.0) -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                async with conn.transaction():
                    schedule = await conn.fetchrow(
                        "SELECT next_allowed_at FROM movie_schedule WHERE guild_id=$1 FOR UPDATE", guild_id
                    )
                    if schedule and schedule["next_allowed_at"]:
                        now = datetime.now(timezone.utc)
                        next_at = self._as_dt(schedule["next_allowed_at"])
                        if now < next_at:
                            return False
                    await conn.execute(
                        """
                        INSERT INTO movie_history (guild_id, movie_key, movie_name)
                        VALUES ($1,$2,$3)
                        ON CONFLICT (guild_id, movie_key) DO UPDATE SET
                            movie_name = EXCLUDED.movie_name, watched_at = NOW()
                        """,
                        guild_id, movie_key[:200], movie_name[:300]
                    )
                    await conn.execute(
                        """
                        INSERT INTO movie_schedule (guild_id, last_watched_at, next_allowed_at)
                        VALUES ($1, NOW(), NOW() + make_interval(hours => $2::double precision))
                        ON CONFLICT (guild_id) DO UPDATE SET
                            last_watched_at = NOW(),
                            next_allowed_at = NOW() + make_interval(hours => $2::double precision)
                        """,
                        guild_id, float(min_gap_hours)
                    )
            return True
        except Exception as e:
            logger.error(f"record_movie error: {type(e).__name__}")
            return False

    # ------------------------------------------------------------------
    # V7: daily bored roll and single-winner interaction
    # ------------------------------------------------------------------
    async def get_or_create_bored_roll(self, guild_id: int, roll_date) -> Optional[Dict[str, Any]]:
        if self.pool is None: return None
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    "INSERT INTO bored_daily_roll (guild_id, roll_date) VALUES ($1,$2) ON CONFLICT DO NOTHING",
                    guild_id, roll_date
                )
                row = await conn.fetchrow(
                    "SELECT * FROM bored_daily_roll WHERE guild_id=$1 AND roll_date=$2", guild_id, roll_date
                )
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"get_or_create_bored_roll error: {type(e).__name__}")
            return None

    async def mark_bored_roll(self, guild_id: int, roll_date, attempted: bool = False, sent: bool = False, message_id: Optional[int] = None) -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE bored_daily_roll
                    SET attempted = $3, sent = $4, message_id = $5
                    WHERE guild_id=$1 AND roll_date=$2
                    """,
                    guild_id, roll_date, bool(attempted), bool(sent), message_id
                )
            return True
        except Exception as e:
            logger.error(f"mark_bored_roll error: {type(e).__name__}")
            return False

    async def save_bored_interaction(self, guild_id: int, channel_id: int, message_id: int) -> bool:
        if self.pool is None: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO bored_interactions (message_id, guild_id, channel_id, status)
                    VALUES ($1,$2,$3,'pending')
                    ON CONFLICT (message_id) DO UPDATE SET status='pending', choice=NULL, actor_user_id=NULL, claimed_at=NULL
                    """,
                    message_id, guild_id, channel_id
                )
            return True
        except Exception as e:
            logger.error(f"save_bored_interaction error: {type(e).__name__}")
            return False

    async def get_bored_interaction(self, message_id: int) -> Optional[Dict[str, Any]]:
        if self.pool is None: return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow("SELECT * FROM bored_interactions WHERE message_id=$1", message_id)
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"get_bored_interaction error: {type(e).__name__}")
            return None

    async def get_pending_bored_interactions(self) -> List[Dict[str, Any]]:
        if self.pool is None: return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    "SELECT * FROM bored_interactions WHERE status='pending' ORDER BY created_at DESC LIMIT 100"
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"get_pending_bored_interactions error: {type(e).__name__}")
            return []

    async def claim_bored_interaction(self, message_id: int, user_id: int, choice: str) -> Optional[Dict[str, Any]]:
        """Atomically accept exactly one reaction for a bored message."""
        if self.pool is None: return None
        if choice not in ("green", "red"): return None
        try:
            async with self.pool.acquire() as conn:
                async with conn.transaction():
                    row = await conn.fetchrow(
                        "SELECT * FROM bored_interactions WHERE message_id=$1 FOR UPDATE", message_id
                    )
                    if not row or row["status"] != "pending":
                        return None
                    await conn.execute(
                        """
                        UPDATE bored_interactions
                        SET status='claimed', choice=$2, actor_user_id=$3, claimed_at=NOW()
                        WHERE message_id=$1
                        """,
                        message_id, choice, user_id
                    )
                    return {"message_id": message_id, "choice": choice, "actor_user_id": user_id}
        except Exception as e:
            logger.error(f"claim_bored_interaction error: {type(e).__name__}")
            return None
