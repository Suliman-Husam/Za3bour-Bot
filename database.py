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

    async def save_user_fact(self, guild_id: int, user_id: int, fact_key: str, fact_value: str, confidence: float = 0.8, source: str = "ai") -> bool:
        if self.pool is None or not fact_key or not fact_value: return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO user_facts (guild_id, user_id, fact_key, fact_value, confidence, source)
                    VALUES ($1,$2,$3,$4,$5,$6)
                    ON CONFLICT (guild_id, user_id, fact_key) DO UPDATE SET
                        fact_value = EXCLUDED.fact_value,
                        confidence = GREATEST(user_facts.confidence, EXCLUDED.confidence),
                        source = EXCLUDED.source, updated_at = NOW()
                    """,
                    guild_id, user_id, fact_key.strip().lower()[:60], fact_value.strip()[:300], confidence, source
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
