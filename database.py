#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PostgreSQL (Neon) database layer for Za3bour.

- asyncpg connection pool
- Public interface preserved: get_user_profile, save_user_profile,
  update_user_profile_basic, delete_user_profile, search_user_by_name, migrate_from_json
- Memory v2 & Mood v2 tables: user_memories, user_interests, user_preferences,
  user_recent_topics, user_mood_state
- Safe additive migrations (IF NOT EXISTS, SET DEFAULT)
- Memory persistence: JSONB columns on user_profiles for games, interests,
  movie_preferences, known_topics, recent_topics, notes, problem_history,
  moderation_history.
- NEW (V3):
    * steam_links table (Discord <-> Steam persistent linking)
    * daily_mood_state table (per-user per-day mood roll state)
    * All additions are additive and non-destructive.
"""

import os
import json
import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone, date

import asyncpg

logger = logging.getLogger(__name__)


class UserProfileDB:
    """PostgreSQL manager for user profiles, memory, mood, and steam links."""

    _JSONB_FIELDS = (
        "games",
        "interests",
        "movie_preferences",
        "known_topics",
        "recent_topics",
        "notes",
        "problem_history",
        "moderation_history",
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
            )
            await self._init_tables()
            logger.info("✅ PostgreSQL pool initialized.")
        except Exception as e:
            logger.error(f"❌ Failed to connect to PostgreSQL: {type(e).__name__}")
            self.pool = None
            raise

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
        ddl = """
        CREATE TABLE IF NOT EXISTS user_profiles (
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            username TEXT,
            display_name TEXT,
            preferred_name TEXT,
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
        CREATE INDEX IF NOT EXISTS idx_user_profiles_username
            ON user_profiles (LOWER(username));
        CREATE INDEX IF NOT EXISTS idx_user_profiles_display_name
            ON user_profiles (LOWER(display_name));

        CREATE TABLE IF NOT EXISTS user_memories (
            id BIGSERIAL PRIMARY KEY,
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            category TEXT NOT NULL DEFAULT 'general',
            fact TEXT NOT NULL,
            confidence REAL NOT NULL DEFAULT 0.5,
            importance REAL NOT NULL DEFAULT 0.5,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            source TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_user_memories_user
            ON user_memories (guild_id, user_id, active);
        CREATE UNIQUE INDEX IF NOT EXISTS uniq_user_memories_fact
            ON user_memories (guild_id, user_id, LOWER(fact));

        CREATE TABLE IF NOT EXISTS user_interests (
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            interest TEXT NOT NULL,
            confidence REAL NOT NULL DEFAULT 0.5,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id, interest)
        );

        CREATE TABLE IF NOT EXISTS user_preferences (
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            pref_key TEXT NOT NULL,
            pref_value TEXT NOT NULL,
            confidence REAL NOT NULL DEFAULT 0.5,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id, pref_key)
        );

        CREATE TABLE IF NOT EXISTS user_recent_topics (
            id BIGSERIAL PRIMARY KEY,
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            topic TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_recent_topics_user
            ON user_recent_topics (guild_id, user_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS user_mood_state (
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            interaction_state TEXT NOT NULL DEFAULT 'neutral',
            recent_sentiment REAL NOT NULL DEFAULT 0.0,
            affinity REAL NOT NULL DEFAULT 0.0,
            last_updated TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id)
        );

        CREATE TABLE IF NOT EXISTS moderation_events (
            id BIGSERIAL PRIMARY KEY,
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            reason TEXT,
            duration_minutes INTEGER DEFAULT 0,
            severity INTEGER DEFAULT 0,
            action TEXT,
            executed BOOLEAN DEFAULT FALSE,
            error TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_moderation_user
            ON moderation_events (guild_id, user_id, timestamp DESC);

        -- NEW: Steam linking (Discord <-> Steam)
        CREATE TABLE IF NOT EXISTS steam_links (
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            steam_id TEXT NOT NULL,
            steam_persona TEXT,
            linked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_steam_links_steam
            ON steam_links (steam_id);

        -- NEW: Daily mood state per user (for daily probability rolls)
        CREATE TABLE IF NOT EXISTS daily_mood_state (
            guild_id BIGINT NOT NULL,
            user_id BIGINT NOT NULL,
            roll_date DATE NOT NULL,
            rolled_sick BOOLEAN NOT NULL DEFAULT FALSE,
            rolled_tired BOOLEAN NOT NULL DEFAULT FALSE,
            rolled_sad BOOLEAN NOT NULL DEFAULT FALSE,
            rolled_normal BOOLEAN NOT NULL DEFAULT FALSE,
            last_updated TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (guild_id, user_id, roll_date)
        );
        """
        async with self.pool.acquire() as conn:
            await conn.execute(ddl)
        logger.info("✅ Database schema ready.")

        await self._apply_safe_migrations()

    async def _apply_safe_migrations(self):
        """
        Additive-only migrations for schema drift.
        Per-statement try/except so one failure does not block others.
        Nothing here drops or truncates data.
        """
        if self.pool is None:
            return
        migrations = [
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS preferred_name TEXT",
            "ALTER TABLE user_profiles ALTER COLUMN first_seen SET DEFAULT NOW()",
            "ALTER TABLE user_profiles ALTER COLUMN last_seen SET DEFAULT NOW()",
            "ALTER TABLE user_profiles ALTER COLUMN interaction_count SET DEFAULT 0",
            "ALTER TABLE user_profiles ALTER COLUMN communication_style SET DEFAULT 'normal'",
            "ALTER TABLE user_profiles ALTER COLUMN summary SET DEFAULT ''",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS games JSONB NOT NULL DEFAULT '[]'::jsonb",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS interests JSONB NOT NULL DEFAULT '[]'::jsonb",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS movie_preferences JSONB NOT NULL DEFAULT '[]'::jsonb",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS known_topics JSONB NOT NULL DEFAULT '[]'::jsonb",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS recent_topics JSONB NOT NULL DEFAULT '[]'::jsonb",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS notes JSONB NOT NULL DEFAULT '[]'::jsonb",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS problem_history JSONB NOT NULL DEFAULT '[]'::jsonb",
            "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS moderation_history JSONB NOT NULL DEFAULT '[]'::jsonb",
        ]
        async with self.pool.acquire() as conn:
            for sql in migrations:
                try:
                    await conn.execute(sql)
                except Exception as e:
                    logger.warning(
                        f"safe migration skipped: {sql[:80]}... "
                        f"({type(e).__name__})"
                    )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _as_dt(value) -> datetime:
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value.replace('Z', '+00:00'))
            except Exception:
                return datetime.now(timezone.utc)
        return datetime.now(timezone.utc)

    @staticmethod
    def _parse_json_field(value, default):
        if value is None:
            return default
        if isinstance(value, (list, dict)):
            return value
        if isinstance(value, str):
            try:
                return json.loads(value)
            except Exception:
                return default
        return default

    @staticmethod
    def _to_jsonb(value) -> str:
        if value is None:
            return json.dumps([])
        try:
            return json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            return json.dumps([])

    # ------------------------------------------------------------------
    # Profile operations
    # ------------------------------------------------------------------
    async def get_user_profile(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        if self.pool is None:
            return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT * FROM user_profiles WHERE guild_id=$1 AND user_id=$2",
                    guild_id, user_id
                )
                if not row:
                    return None
                profile = dict(row)
                for f in self._JSONB_FIELDS:
                    profile[f] = self._parse_json_field(profile.get(f), [])
                return profile
        except Exception as e:
            logger.error(f"get_user_profile error: {type(e).__name__}")
            return None

    async def save_user_profile(self, guild_id: int, user_id: int, profile: Dict[str, Any]) -> bool:
        if self.pool is None:
            return False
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
                        (guild_id, user_id, username, display_name, preferred_name,
                         first_seen, last_seen, interaction_count,
                         communication_style, summary,
                         games, interests, movie_preferences, known_topics,
                         recent_topics, notes, problem_history, moderation_history)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,
                            $11::jsonb,$12::jsonb,$13::jsonb,$14::jsonb,
                            $15::jsonb,$16::jsonb,$17::jsonb,$18::jsonb)
                    ON CONFLICT (guild_id, user_id) DO UPDATE SET
                        username = EXCLUDED.username,
                        display_name = EXCLUDED.display_name,
                        preferred_name = COALESCE(EXCLUDED.preferred_name, user_profiles.preferred_name),
                        last_seen = EXCLUDED.last_seen,
                        interaction_count = EXCLUDED.interaction_count,
                        communication_style = EXCLUDED.communication_style,
                        summary = EXCLUDED.summary,
                        games = EXCLUDED.games,
                        interests = EXCLUDED.interests,
                        movie_preferences = EXCLUDED.movie_preferences,
                        known_topics = EXCLUDED.known_topics,
                        recent_topics = EXCLUDED.recent_topics,
                        notes = EXCLUDED.notes,
                        problem_history = EXCLUDED.problem_history,
                        moderation_history = EXCLUDED.moderation_history
                    """,
                    guild_id, user_id,
                    profile.get("username"),
                    profile.get("display_name"),
                    profile.get("preferred_name"),
                    self._as_dt(profile.get("first_seen")),
                    self._as_dt(profile.get("last_seen")),
                    int(profile.get("interaction_count", 0)),
                    profile.get("communication_style", "normal"),
                    profile.get("summary", ""),
                    games_json, interests_json, movie_prefs_json, known_topics_json,
                    recent_topics_json, notes_json, problem_history_json, moderation_history_json,
                )
                return True
        except Exception as e:
            logger.error(f"save_user_profile error: {type(e).__name__}")
            return False

    async def update_user_profile_basic(self, guild_id: int, user_id: int,
                                        username: str = None, display_name: str = None):
        if self.pool is None:
            return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO user_profiles
                        (guild_id, user_id, username, display_name,
                         first_seen, last_seen, interaction_count)
                    VALUES ($1,$2,$3,$4,NOW(),NOW(),1)
                    ON CONFLICT (guild_id, user_id) DO UPDATE SET
                        username = COALESCE(EXCLUDED.username, user_profiles.username),
                        display_name = COALESCE(EXCLUDED.display_name, user_profiles.display_name),
                        last_seen = NOW(),
                        interaction_count = user_profiles.interaction_count + 1
                    """,
                    guild_id, user_id, username, display_name,
                )
                return True
        except Exception as e:
            logger.error(f"update_user_profile_basic error: {type(e).__name__}")
            return False

    async def delete_user_profile(self, guild_id: int, user_id: int) -> bool:
        if self.pool is None:
            return False
        try:
            async with self.pool.acquire() as conn:
                async with conn.transaction():
                    for t in ("user_profiles", "user_memories", "user_interests",
                              "user_preferences", "user_recent_topics",
                              "user_mood_state", "moderation_events",
                              "steam_links", "daily_mood_state"):
                        await conn.execute(
                            f"DELETE FROM {t} WHERE guild_id=$1 AND user_id=$2",
                            guild_id, user_id
                        )
                return True
        except Exception as e:
            logger.error(f"delete_user_profile error: {type(e).__name__}")
            return False

    async def search_user_by_name(self, guild_id: int, name: str) -> Optional[Tuple[int, Dict[str, Any]]]:
        if self.pool is None or not name:
            return None
        nl = name.lower().strip()
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT * FROM user_profiles
                    WHERE guild_id=$1
                      AND (LOWER(username)=$2
                           OR LOWER(display_name)=$2
                           OR LOWER(preferred_name)=$2)
                    LIMIT 1
                    """,
                    guild_id, nl,
                )
                if not row:
                    return None
                profile = dict(row)
                for f in self._JSONB_FIELDS:
                    profile[f] = self._parse_json_field(profile.get(f), [])
                return (profile["user_id"], profile)
        except Exception as e:
            logger.error(f"search_user_by_name error: {type(e).__name__}")
            return None

    # ------------------------------------------------------------------
    # Memory v2
    # ------------------------------------------------------------------
    async def get_user_memories(self, guild_id: int, user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        if self.pool is None:
            return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT category, fact, confidence, importance, updated_at
                    FROM user_memories
                    WHERE guild_id=$1 AND user_id=$2 AND active=TRUE
                    ORDER BY importance DESC, updated_at DESC
                    LIMIT $3
                    """,
                    guild_id, user_id, limit,
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"get_user_memories error: {type(e).__name__}")
            return []

    async def save_user_memory(self, guild_id: int, user_id: int, category: str,
                               fact: str, confidence: float = 0.5,
                               importance: float = 0.5, source: str = "ai") -> bool:
        if self.pool is None or not fact:
            return False
        fact = fact.strip()[:500]
        if not fact:
            return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO user_memories
                        (guild_id, user_id, category, fact, confidence, importance, source, active)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,TRUE)
                    ON CONFLICT (guild_id, user_id, LOWER(fact)) DO UPDATE SET
                        category = EXCLUDED.category,
                        confidence = GREATEST(user_memories.confidence, EXCLUDED.confidence),
                        importance = GREATEST(user_memories.importance, EXCLUDED.importance),
                        source = EXCLUDED.source,
                        active = TRUE,
                        updated_at = NOW()
                    """,
                    guild_id, user_id, category, fact, confidence, importance, source,
                )
                return True
        except Exception as e:
            logger.error(f"save_user_memory error: {type(e).__name__}")
            return False

    async def deactivate_memory(self, guild_id: int, user_id: int, fact_substring: str) -> bool:
        if self.pool is None or not fact_substring:
            return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE user_memories SET active=FALSE, updated_at=NOW()
                    WHERE guild_id=$1 AND user_id=$2 AND active=TRUE
                      AND LOWER(fact) LIKE '%' || LOWER($3) || '%'
                    """,
                    guild_id, user_id, fact_substring,
                )
                return True
        except Exception as e:
            logger.error(f"deactivate_memory error: {type(e).__name__}")
            return False

    async def get_user_interests(self, guild_id: int, user_id: int, limit: int = 15) -> List[str]:
        if self.pool is None:
            return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT interest FROM user_interests
                    WHERE guild_id=$1 AND user_id=$2
                    ORDER BY confidence DESC, updated_at DESC
                    LIMIT $3
                    """,
                    guild_id, user_id, limit,
                )
                return [r["interest"] for r in rows]
        except Exception as e:
            logger.error(f"get_user_interests error: {type(e).__name__}")
            return []

    async def save_user_interest(self, guild_id: int, user_id: int,
                                 interest: str, confidence: float = 0.6) -> bool:
        if self.pool is None or not interest:
            return False
        interest = interest.strip().lower()[:80]
        if not interest:
            return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO user_interests (guild_id, user_id, interest, confidence)
                    VALUES ($1,$2,$3,$4)
                    ON CONFLICT (guild_id, user_id, interest) DO UPDATE SET
                        confidence = GREATEST(user_interests.confidence, EXCLUDED.confidence),
                        updated_at = NOW()
                    """,
                    guild_id, user_id, interest, confidence,
                )
                return True
        except Exception as e:
            logger.error(f"save_user_interest error: {type(e).__name__}")
            return False

    async def get_user_preferences(self, guild_id: int, user_id: int) -> Dict[str, str]:
        if self.pool is None:
            return {}
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT pref_key, pref_value FROM user_preferences
                    WHERE guild_id=$1 AND user_id=$2
                    ORDER BY confidence DESC, updated_at DESC
                    LIMIT 20
                    """,
                    guild_id, user_id,
                )
                return {r["pref_key"]: r["pref_value"] for r in rows}
        except Exception as e:
            logger.error(f"get_user_preferences error: {type(e).__name__}")
            return {}

    async def save_user_preference(self, guild_id: int, user_id: int,
                                   key: str, value: str,
                                   confidence: float = 0.6) -> bool:
        if self.pool is None or not key or not value:
            return False
        key = key.strip().lower()[:60]
        value = value.strip()[:200]
        if not key or not value:
            return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO user_preferences
                        (guild_id, user_id, pref_key, pref_value, confidence)
                    VALUES ($1,$2,$3,$4,$5)
                    ON CONFLICT (guild_id, user_id, pref_key) DO UPDATE SET
                        pref_value = EXCLUDED.pref_value,
                        confidence = GREATEST(user_preferences.confidence, EXCLUDED.confidence),
                        updated_at = NOW()
                    """,
                    guild_id, user_id, key, value, confidence,
                )
                return True
        except Exception as e:
            logger.error(f"save_user_preference error: {type(e).__name__}")
            return False

    async def get_recent_topics(self, guild_id: int, user_id: int, limit: int = 5) -> List[str]:
        if self.pool is None:
            return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT topic FROM user_recent_topics
                    WHERE guild_id=$1 AND user_id=$2
                    ORDER BY created_at DESC LIMIT $3
                    """,
                    guild_id, user_id, limit,
                )
                seen, out = set(), []
                for r in rows:
                    t = r["topic"]
                    if t not in seen:
                        seen.add(t)
                        out.append(t)
                return out
        except Exception as e:
            logger.error(f"get_recent_topics error: {type(e).__name__}")
            return []

    async def add_recent_topic(self, guild_id: int, user_id: int, topic: str) -> bool:
        if self.pool is None or not topic:
            return False
        topic = topic.strip().lower()[:60]
        if not topic:
            return False
        try:
            async with self.pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(
                        "INSERT INTO user_recent_topics (guild_id, user_id, topic) VALUES ($1,$2,$3)",
                        guild_id, user_id, topic,
                    )
                    await conn.execute(
                        """
                        DELETE FROM user_recent_topics
                        WHERE guild_id=$1 AND user_id=$2
                          AND id NOT IN (
                            SELECT id FROM user_recent_topics
                            WHERE guild_id=$1 AND user_id=$2
                            ORDER BY created_at DESC LIMIT 10
                          )
                        """,
                        guild_id, user_id,
                    )
                return True
        except Exception as e:
            logger.error(f"add_recent_topic error: {type(e).__name__}")
            return False

    # ------------------------------------------------------------------
    # Mood v2
    # ------------------------------------------------------------------
    async def get_user_mood_state(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        if self.pool is None:
            return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT * FROM user_mood_state WHERE guild_id=$1 AND user_id=$2",
                    guild_id, user_id,
                )
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"get_user_mood_state error: {type(e).__name__}")
            return None

    async def save_user_mood_state(self, guild_id: int, user_id: int,
                                   interaction_state: str,
                                   recent_sentiment: float = 0.0,
                                   affinity: float = 0.0) -> bool:
        if self.pool is None:
            return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO user_mood_state
                        (guild_id, user_id, interaction_state, recent_sentiment, affinity, last_updated)
                    VALUES ($1,$2,$3,$4,$5,NOW())
                    ON CONFLICT (guild_id, user_id) DO UPDATE SET
                        interaction_state = EXCLUDED.interaction_state,
                        recent_sentiment = EXCLUDED.recent_sentiment,
                        affinity = EXCLUDED.affinity,
                        last_updated = NOW()
                    """,
                    guild_id, user_id, interaction_state, recent_sentiment, affinity,
                )
                return True
        except Exception as e:
            logger.error(f"save_user_mood_state error: {type(e).__name__}")
            return False

    # ------------------------------------------------------------------
    # Daily mood state (NEW)
    # ------------------------------------------------------------------
    async def get_or_create_daily_mood_state(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        if self.pool is None:
            return None
        today = datetime.now(timezone.utc).date()
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT * FROM daily_mood_state
                    WHERE guild_id=$1 AND user_id=$2 AND roll_date=$3
                    """,
                    guild_id, user_id, today,
                )
                if row:
                    return dict(row)
                await conn.execute(
                    """
                    INSERT INTO daily_mood_state
                        (guild_id, user_id, roll_date)
                    VALUES ($1, $2, $3)
                    ON CONFLICT DO NOTHING
                    """,
                    guild_id, user_id, today,
                )
                row = await conn.fetchrow(
                    """
                    SELECT * FROM daily_mood_state
                    WHERE guild_id=$1 AND user_id=$2 AND roll_date=$3
                    """,
                    guild_id, user_id, today,
                )
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"get_or_create_daily_mood_state error: {type(e).__name__}")
            return None

    async def update_daily_mood_flag(self, guild_id: int, user_id: int, flag: str, value: bool = True) -> bool:
        if self.pool is None:
            return False
        allowed = {"rolled_sick", "rolled_tired", "rolled_sad", "rolled_normal"}
        if flag not in allowed:
            return False
        today = datetime.now(timezone.utc).date()
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    f"""
                    INSERT INTO daily_mood_state (guild_id, user_id, roll_date, {flag})
                    VALUES ($1, $2, $3, $4)
                    ON CONFLICT (guild_id, user_id, roll_date) DO UPDATE SET
                        {flag} = EXCLUDED.{flag},
                        last_updated = NOW()
                    """,
                    guild_id, user_id, today, bool(value),
                )
                return True
        except Exception as e:
            logger.error(f"update_daily_mood_flag error: {type(e).__name__}")
            return False

    # ------------------------------------------------------------------
    # Moderation events
    # ------------------------------------------------------------------
    async def append_moderation_event(self, guild_id: int, user_id: int, entry: Dict[str, Any]) -> bool:
        if self.pool is None:
            return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO moderation_events
                        (guild_id, user_id, timestamp, reason, duration_minutes,
                         severity, action, executed, error)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                    """,
                    guild_id, user_id,
                    self._as_dt(entry.get("timestamp")),
                    entry.get("reason"),
                    int(entry.get("duration", 0) or 0),
                    int(entry.get("severity", 0) or 0),
                    entry.get("action", "timeout"),
                    bool(entry.get("executed", False)),
                    entry.get("error"),
                )
                return True
        except Exception as e:
            logger.error(f"append_moderation_event error: {type(e).__name__}")
            return False

    async def get_moderation_events(self, guild_id: int, user_id: int, limit: int = 50) -> List[Dict[str, Any]]:
        if self.pool is None:
            return []
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT * FROM moderation_events
                    WHERE guild_id=$1 AND user_id=$2
                    ORDER BY timestamp DESC LIMIT $3
                    """,
                    guild_id, user_id, limit,
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"get_moderation_events error: {type(e).__name__}")
            return []

    # ------------------------------------------------------------------
    # Steam link operations (NEW)
    # ------------------------------------------------------------------
    async def get_steam_link(self, guild_id: int, user_id: int) -> Optional[str]:
        if self.pool is None:
            return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT steam_id FROM steam_links WHERE guild_id=$1 AND user_id=$2",
                    guild_id, user_id,
                )
                return row["steam_id"] if row else None
        except Exception as e:
            logger.error(f"get_steam_link error: {type(e).__name__}")
            return None

    async def get_steam_link_by_steam_id(self, steam_id: str) -> Optional[Tuple[int, int]]:
        if self.pool is None or not steam_id:
            return None
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT guild_id, user_id FROM steam_links WHERE steam_id=$1 LIMIT 1",
                    steam_id,
                )
                return (row["guild_id"], row["user_id"]) if row else None
        except Exception as e:
            logger.error(f"get_steam_link_by_steam_id error: {type(e).__name__}")
            return None

    async def save_steam_link(self, guild_id: int, user_id: int,
                              steam_id: str, steam_persona: str = None) -> bool:
        if self.pool is None or not steam_id:
            return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO steam_links
                        (guild_id, user_id, steam_id, steam_persona, linked_at)
                    VALUES ($1,$2,$3,$4,NOW())
                    ON CONFLICT (guild_id, user_id) DO UPDATE SET
                        steam_id = EXCLUDED.steam_id,
                        steam_persona = EXCLUDED.steam_persona,
                        linked_at = NOW()
                    """,
                    guild_id, user_id, str(steam_id), steam_persona,
                )
                return True
        except Exception as e:
            logger.error(f"save_steam_link error: {type(e).__name__}")
            return False

    async def delete_steam_link(self, guild_id: int, user_id: int) -> bool:
        if self.pool is None:
            return False
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    "DELETE FROM steam_links WHERE guild_id=$1 AND user_id=$2",
                    guild_id, user_id,
                )
                return True
        except Exception as e:
            logger.error(f"delete_steam_link error: {type(e).__name__}")
            return False

    # ------------------------------------------------------------------
    # JSON migration (best effort)
    # ------------------------------------------------------------------
    async def migrate_from_json(self, json_data: Dict[str, Dict]) -> int:
        if self.pool is None:
            logger.error("Cannot migrate: pool not initialized.")
            return 0
        migrated = 0
        for key, profile in json_data.items():
            try:
                parts = key.split(":")
                if len(parts) != 2:
                    continue
                gid, uid = int(parts[0]), int(parts[1])
                prof = {
                    "username": profile.get("username"),
                    "display_name": profile.get("display_name"),
                    "first_seen": profile.get("first_seen") or datetime.now(timezone.utc),
                    "last_seen": profile.get("last_seen") or datetime.now(timezone.utc),
                    "interaction_count": int(profile.get("interaction_count", 0) or 0),
                    "communication_style": profile.get("communication_style", "normal"),
                    "summary": profile.get("summary", "") or "",
                    "games": profile.get("games") or [],
                    "interests": profile.get("interests") or [],
                    "movie_preferences": profile.get("movie_preferences") or [],
                    "known_topics": profile.get("known_topics") or [],
                    "recent_topics": profile.get("recent_topics") or [],
                    "notes": profile.get("notes") or [],
                    "problem_history": profile.get("problem_history") or [],
                    "moderation_history": profile.get("moderation_history") or [],
                }
                ok = await self.save_user_profile(gid, uid, prof)
                if ok:
                    migrated += 1
                for game in (profile.get("games") or [])[:20]:
                    if isinstance(game, str) and 1 < len(game) < 80:
                        await self.save_user_preference(gid, uid, f"game:{game.lower()}", game, 0.5)
                for interest in (profile.get("interests") or [])[:20]:
                    if isinstance(interest, str) and 2 < len(interest) < 60:
                        await self.save_user_interest(gid, uid, interest, 0.5)
            except Exception as e:
                logger.error(f"Error migrating profile {key}: {type(e).__name__}")
        logger.info(f"✅ Migrated {migrated} profiles from JSON to PostgreSQL.")
        return migrated
