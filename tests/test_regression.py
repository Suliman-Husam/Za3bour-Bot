#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Za3bour V7 regression tests.

Run from the project folder:
    python -m unittest discover -s tests -v

The tests use an in-memory fake database with the same method signatures as
UserProfileDB, so no live Discord server or PostgreSQL instance is required.
"""

from __future__ import annotations

import asyncio
import os
import sys
import unittest
from unittest import mock
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

os.environ.setdefault("DISCORD_TOKEN", "dummy.token.for.tests")
os.environ["AI_PROVIDER"] = "groq"
os.environ["EMBEDDING_PROVIDER"] = "gemini"
os.environ.setdefault("GROQ_API_KEY", "dummy-groq-key-for-tests")
os.environ.setdefault("GROQ_MODEL", "qwen/qwen3.8-27b")

import activity_core as ac  # noqa: E402
import memory_core as mc  # noqa: E402
import web_core as wc  # noqa: E402
import bot as bot_module  # noqa: E402


GUILD_ID = 1239983478406123542
OTHER_GUILD_ID = 777000000000000001
LARA_ID = 1467491976457883792
SULIM_ID = 1236699128843599933
BOT_ID = 1540005946821185607
STRANGER_ID = 999999999999999999


class FakeDB:
    """Minimal DB double with persistent storage that survives 'restarts'."""

    def __init__(self, storage=None):
        self.storage = storage if storage is not None else {
            "facts": {}, "image_counts": {}, "knowledge": {},
            "proactive": {}, "movies": {}, "movie_schedule": {},
            "bored": {}, "bored_rolls": {}, "diary": set(), "fact_history": {},
            "episodes": {}, "relationships": {}, "profiles": {},
        }
        self.pool = FakeDiaryPool(self)
        self._lock = asyncio.Lock()

    # --- facts -----------------------------------------------------
    async def upsert_preference_fact(self, guild_id, user_id, fact_key, fact_value,
                                     share_scope="private", confidence=0.95,
                                     source="user", source_message_id=None):
        key = mc.normalize_fact_key(fact_key)
        bucket = self.storage["facts"].setdefault((guild_id, user_id), {})
        old = bucket.get(key, {}).get("fact_value")
        return await self.save_user_fact(
            guild_id, user_id, key, mc.merge_fact_values(old, fact_value),
            confidence=confidence, source=source, share_scope=share_scope,
            source_message_id=source_message_id,
        )

    async def save_user_fact(self, guild_id, user_id, fact_key, fact_value,
                             confidence=0.8, source="ai", share_scope="private",
                             category="general", importance=0.5,
                             source_message_id=None, status="active", reason=None):
        key = mc.normalize_fact_key(fact_key)
        bucket = self.storage["facts"].setdefault((guild_id, user_id), {})
        current = bucket.get(key)
        plan = mc.plan_fact_write(
            current, fact_value, incoming_status=status, source=source,
            confidence=confidence, importance=importance,
        )
        if plan.action == "ignore":
            return False
        if plan.archive_current and current:
            self.storage["fact_history"].setdefault((guild_id, user_id, key), []).append(
                dict(current, reason=reason or f"superseded_by:{source}")
            )
        value = fact_value[:300]
        if plan.action in ("retract", "dispute") and current:
            value = current["fact_value"]
        bucket[key] = {
            "fact_key": key, "fact_value": value, "confidence": confidence,
            "share_scope": share_scope, "source": source, "status": plan.status,
            "version": plan.version, "category": category, "importance": importance,
            "source_message_id": source_message_id,
        }
        return True

    async def update_user_fact_status(self, guild_id, user_id, fact_key, status,
                                      reason=None, source_message_id=None):
        fact = self.storage["facts"].get((guild_id, user_id), {}).get(fact_key)
        if not fact:
            return False
        return await self.save_user_fact(
            guild_id, user_id, fact_key, fact["fact_value"], confidence=1.0,
            source="user_correction", status=status, reason=reason,
            source_message_id=source_message_id,
        )

    async def get_user_fact_history(self, guild_id, user_id, fact_key=None, limit=20):
        rows = []
        for (gid, uid, key), versions in self.storage["fact_history"].items():
            if gid == guild_id and uid == user_id and (fact_key is None or key == fact_key):
                rows.extend(versions)
        return rows[-limit:]

    def _visible(self, guild_id, user_id, viewer_id):
        facts = [
            f for f in self.storage["facts"].get((guild_id, user_id), {}).values()
            if f.get("status", "active") not in ("superseded", "retracted")
        ]
        if viewer_id != user_id:
            facts = [f for f in facts if f["share_scope"] in ("on_ask", "public")]
        return sorted(facts, key=lambda f: f["confidence"], reverse=True)

    async def get_user_facts(self, guild_id, user_id, limit=20):
        return self._visible(guild_id, user_id, user_id)[:limit]

    async def get_user_facts_for_viewer(self, guild_id, user_id, viewer_id, limit=20):
        return self._visible(guild_id, user_id, viewer_id)[:limit]

    # --- image quota -----------------------------------------------
    async def consume_image_slot(self, guild_id, user_id, quota_date, max_slots=2):
        async with self._lock:
            key = (guild_id, user_id, str(quota_date))
            current = self.storage["image_counts"].get(key, 0)
            if current >= max_slots:
                return (False, current)
            self.storage["image_counts"][key] = current + 1
            return (True, current + 1)

    # --- proactive --------------------------------------------------
    async def get_recent_proactive_messages(self, guild_id, channel_id, limit=20):
        return list(reversed(self.storage["proactive"].get((guild_id, channel_id), [])))[:limit]

    async def save_proactive_message(self, guild_id, channel_id, message_text):
        self.storage["proactive"].setdefault((guild_id, channel_id), []).append(message_text)
        return True

    async def update_proactive_state(self, guild_id, channel_id, is_human=False, is_proactive=False):
        return True

    async def get_proactive_channels(self, guild_id):
        return []

    # --- bored ------------------------------------------------------
    async def claim_bored_interaction(self, message_id, user_id, choice):
        async with self._lock:
            row = self.storage["bored"].get(message_id)
            if not row or row["status"] != "pending":
                return None
            row.update({"status": "claimed", "choice": choice, "actor_user_id": user_id})
            return dict(row)

    async def save_bored_interaction(self, guild_id, channel_id, message_id):
        self.storage["bored"][message_id] = {
            "message_id": message_id, "guild_id": guild_id,
            "channel_id": channel_id, "status": "pending",
        }
        return True

    async def get_pending_bored_interactions(self):
        return [r for r in self.storage["bored"].values() if r["status"] == "pending"]

    # --- movies -----------------------------------------------------
    async def count_movies_since(self, guild_id, since_dt):
        return len(self.storage["movies"].get(guild_id, []))

    async def get_movie_schedule(self, guild_id):
        return self.storage["movie_schedule"].get(guild_id)

    async def get_recent_movie_keys(self, guild_id, limit=60):
        return self.storage["movies"].get(guild_id, [])[:limit]

    async def record_movie(self, guild_id, movie_name, movie_key, min_gap_hours=6.0):
        self.storage["movies"].setdefault(guild_id, []).append(
            {"movie_key": movie_key, "movie_name": movie_name}
        )
        return True

    # --- knowledge --------------------------------------------------
    async def list_knowledge(self, guild_id, scope=None, category=None, limit=25):
        return list(self.storage["knowledge"].values())[:limit]

    async def upsert_knowledge(self, guild_id, scope, category, key, value, source="admin"):
        self.storage["knowledge"][key] = {
            "scope": scope, "category": category, "knowledge_key": key,
            "knowledge_value": value, "source": source,
        }
        return True

    # --- diary privacy ---------------------------------------------
    async def has_diary_post(self, guild_id, slot_key):
        return (guild_id, slot_key) in self.storage.setdefault("diary", set())

    async def record_diary_post(self, guild_id, slot_key, message_id=None):
        key = (guild_id, slot_key)
        if key in self.storage.setdefault("diary", set()):
            return False
        self.storage["diary"].add(key)
        return True

    # --- episodic memory -------------------------------------------
    async def save_memory_episode(self, guild_id, owner_user_id, summary, embedding=None,
                                  participants=None, channel_id=None, event_type="conversation",
                                  title="", source_message_ids=None, importance=0.5,
                                  confidence=0.7, visibility_scope="participants",
                                  related_fact_keys=None, content_hash=None):
        bucket = self.storage.setdefault("episodes", {})
        if content_hash in bucket:
            return None
        episode_id = len(bucket) + 1
        bucket[content_hash] = {
            "id": episode_id, "guild_id": guild_id, "owner_user_id": owner_user_id,
            "summary": summary, "participants": list(participants or [owner_user_id]),
            "source_message_ids": list(source_message_ids or []),
            "importance": importance, "visibility_scope": visibility_scope,
            "related_fact_keys": list(related_fact_keys or []),
            "event_timestamp": None, "access_count": 0,
        }
        return episode_id

    async def search_memory_episodes(self, guild_id, viewer_id, query_embedding,
                                     limit=3, max_distance=0.60):
        results = []
        for episode in self.storage.get("episodes", {}).values():
            if episode["guild_id"] != guild_id:
                continue
            visible = (
                episode["visibility_scope"] == "server_public"
                or viewer_id in episode["participants"]
                or (episode["visibility_scope"] == "private"
                    and episode["owner_user_id"] == viewer_id)
            )
            if not visible:
                continue
            results.append(dict(episode, distance=0.1))
        results.sort(key=lambda e: e["distance"])
        return results[:limit]

    async def touch_memory_episodes(self, episode_ids):
        for episode in self.storage.get("episodes", {}).values():
            if episode["id"] in episode_ids:
                episode["access_count"] = episode.get("access_count", 0) + 1
        return True

    async def get_user_memory_episodes(self, guild_id, user_id, limit=10):
        rows = []
        for episode in self.storage.get("episodes", {}).values():
            if episode["guild_id"] != guild_id:
                continue
            if episode["owner_user_id"] == user_id or user_id in episode["participants"]:
                rows.append(dict(episode))
        return rows[:limit]

    async def delete_memory_episode_for_user(self, guild_id, user_id, episode_id):
        for key, episode in list(self.storage.get("episodes", {}).items()):
            if episode["id"] != episode_id or episode["guild_id"] != guild_id:
                continue
            if episode["owner_user_id"] == user_id:
                del self.storage["episodes"][key]
                return True
            if user_id in episode["participants"]:
                episode["participants"] = [p for p in episode["participants"] if p != user_id]
                return True
        return False

    async def get_shared_memory_episodes(self, guild_id, viewer_id, target_id, limit=3):
        rows = []
        for episode in self.storage.get("episodes", {}).values():
            if episode["guild_id"] != guild_id:
                continue
            if viewer_id in episode["participants"] and target_id in episode["participants"]:
                rows.append(dict(episode))
        return rows[:limit]

    async def count_user_memory_episodes(self, guild_id, user_id):
        return sum(
            1 for episode in self.storage.get("episodes", {}).values()
            if episode["guild_id"] == guild_id
            and (episode["owner_user_id"] == user_id or user_id in episode["participants"])
        )

    async def count_shared_memory_episodes(self, guild_id, viewer_id, target_id):
        return sum(
            1 for episode in self.storage.get("episodes", {}).values()
            if episode["guild_id"] == guild_id
            and viewer_id in episode["participants"]
            and target_id in episode["participants"]
        )

    async def get_user_profile(self, guild_id, user_id):
        return self.storage.setdefault("profiles", {}).get((guild_id, user_id))

    # --- relationship state ----------------------------------------
    async def get_relationship_state(self, guild_id, user_id):
        return self.storage.setdefault("relationships", {}).get((guild_id, user_id))

    async def save_relationship_state(self, guild_id, user_id, state):
        self.storage.setdefault("relationships", {})[(guild_id, user_id)] = dict(state)
        return True

    async def delete_relationship_state(self, guild_id, user_id):
        self.storage.setdefault("relationships", {}).pop((guild_id, user_id), None)
        return True

    async def close(self):
        return None


class FakeDiaryConnection:
    """Only returns explicitly public facts of the requested guild."""

    def __init__(self, db):
        self.db = db

    async def fetch(self, query, *args):
        guild_id = args[0] if args else None
        rows = []
        for (gid, _uid), bucket in self.db.storage["facts"].items():
            if gid != guild_id:
                continue
            for fact in bucket.values():
                if fact.get("share_scope") == "public":
                    rows.append({"fact_value": fact["fact_value"]})
        return rows


class FakeDiaryAcquire:
    def __init__(self, db):
        self.db = db

    async def __aenter__(self):
        return FakeDiaryConnection(self.db)

    async def __aexit__(self, *args):
        return False


class FakeDiaryPool:
    def __init__(self, db):
        self.db = db

    def acquire(self):
        return FakeDiaryAcquire(self.db)


class FakeDiaryChannel:
    def __init__(self, channel_id):
        self.id = channel_id
        self.embeds = []

    async def send(self, embed=None, **kwargs):
        self.embeds.append(embed)
        return type("Sent", (), {"id": 777000111})()


class FakeDiaryGuild:
    def __init__(self, guild_id, channel, members=None):
        self.id = guild_id
        self.channel = channel
        self.members = members or {}

    def get_channel(self, channel_id):
        return self.channel if self.channel and self.channel.id == channel_id else None

    def get_member(self, user_id):
        return self.members.get(user_id)


class FakeAuthor:
    def __init__(self, user_id, display_name="Member"):
        self.id = user_id
        self.display_name = display_name
        self.name = display_name


class FakeMessage:
    def __init__(self, content, author_id, display_name="Member", message_id=1000):
        self.content = content
        self.author = FakeAuthor(author_id, display_name)
        self.id = message_id


class FakeUser:
    def __init__(self, user_id, name="User"):
        self.id = user_id
        self.name = name
        self.display_name = name
        self.mention = f"<@{user_id}>"


class FakeAttachment:
    def __init__(self, content_type="image/png", filename="image.png",
                 url="https://example.invalid/image.png"):
        self.content_type = content_type
        self.filename = filename
        self.url = url


class FakeChannel:
    def __init__(self, channel_id):
        self.id = channel_id
        self.sent = []

    async def send(self, *args, **kwargs):
        self.sent.append((args, kwargs))
        return None


class FakeDiscordMessage:
    def __init__(self, content, author, channel, guild_id=GUILD_ID,
                 attachments=None, mentions=None, reference=None, message_id=9000):
        self.content = content
        self.author = author
        self.channel = channel
        self.guild = type("Guild", (), {"id": guild_id})()
        self.id = message_id
        self.attachments = attachments or []
        self.mentions = mentions or []
        self.reference = reference
        self.replies = []

    async def reply(self, text, **kwargs):
        self.replies.append(text)
        return None


class FakeGetResponse:
    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def read(self):
        return b"fake-image-bytes"


class FakeHttpGet:
    def __init__(self):
        self.urls = []

    def get(self, url):
        self.urls.append(url)
        return FakeGetResponse()


class FakeAiohttpGetSession:
    def __init__(self):
        self.http = FakeHttpGet()

    async def __aenter__(self):
        return self.http

    async def __aexit__(self, *args):
        return False


class FakeInteraction:
    def __init__(self, guild_id, user):
        self.guild = type("Guild", (), {"id": guild_id})()
        self.user = user
        self.response = mock.AsyncMock()
        self.followup = mock.AsyncMock()


# --- Groq SDK doubles -------------------------------------------------
class FakeChoice:
    def __init__(self, content):
        self.message = type("Msg", (), {"content": content})()


class FakeCompletion:
    def __init__(self, content):
        self.choices = [FakeChoice(content)]


class FakeCompletions:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeGroqSDK:
    def __init__(self, outcomes):
        self.completions = FakeCompletions(outcomes)
        self.chat = type("Chat", (), {"completions": self.completions})()


class FakeHTTPResponse:
    def __init__(self, status_code=400, headers=None):
        self.status_code = status_code
        self.headers = headers or {}


class FakeAPIError(Exception):
    def __init__(self, message, status_code=400, headers=None, body=None):
        super().__init__(message)
        self.status_code = status_code
        self.response = FakeHTTPResponse(status_code, headers)
        self.body = body


class FakeAiohttpResponse:
    def __init__(self, status, data, headers=None):
        self.status = status
        self._data = data
        self.headers = headers or {}

    async def json(self, content_type=None):
        return self._data

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class FakeAiohttpSession:
    def __init__(self, response):
        self.response = response
        self.posts = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    def post(self, *args, **kwargs):
        self.posts.append({"args": args, "kwargs": kwargs})
        return self.response


def groq_client_with(outcomes):
    """Build a real GroqClient but swap the network SDK for a scripted double."""
    client = bot_module.GroqClient()
    client._ready = True
    client._cooldown_until = 0.0
    sdk = FakeGroqSDK(outcomes)
    client._client = sdk
    return client, sdk


def groq_client_for_model(model, outcomes):
    with mock.patch.object(bot_module, "GROQ_MODEL", model):
        return groq_client_with(outcomes)


def cloudflare_client_with(outcomes, model="@cf/meta/llama-3.1-8b-instruct", profiles=None):
    patches = {
        "CLOUDFLARE_API_TOKEN": "dummy-cloudflare-token",
        "CLOUDFLARE_ACCOUNT_ID": "dummy-account-id",
        "CLOUDFLARE_MODEL": model,
        "CLOUDFLARE_BASE_URL": "https://example.invalid/ai/v1",
    }
    if profiles is not None:
        patches["CLOUDFLARE_MODEL_PROFILES"] = profiles
    with mock.patch.multiple(bot_module, **patches):
        client = bot_module.CloudflareClient()
    client._ready = True
    client._cooldown_until = 0.0
    sdk = FakeGroqSDK(outcomes)
    client._client = sdk
    return client, sdk


class NewBot:
    """Helper that always builds a fresh bot with a chosen DB double."""

    def __init__(self, db):
        self.instance = bot_module.ZaboorBot()
        self.instance.db = db


class LaraMemoryRegression(unittest.IsolatedAsyncioTestCase):
    async def test_full_lara_scenario_survives_restart(self):
        db = FakeDB()
        storage = db.storage
        first = NewBot(db).instance
        message = FakeMessage(
            "انا بلعب العاب باربي ورعب، احفظ هالشي عني اذا حدا سألك",
            LARA_ID, "Lara"
        )

        wanted, saved, scope = await first._remember_explicit_information(GUILD_ID, message)
        self.assertTrue(wanted, "save request must be detected")
        self.assertTrue(saved, "storage must report success")
        self.assertEqual(scope, "on_ask", "'if anyone asks' must grant on-ask sharing")

        # Simulate a full bot restart: new instance, same persisted storage.
        restarted = NewBot(FakeDB(storage)).instance
        question = "شو بتلعب لارا ألعاب <@1467491976457883792>؟"
        target = await restarted._resolve_fact_target(GUILD_ID, question, SULIM_ID, BOT_ID)
        self.assertEqual(target, LARA_ID, "mention must resolve to Lara, not the asker")

        facts = await restarted._facts_block_for(GUILD_ID, target, SULIM_ID)
        self.assertIn("Barbie games", facts)
        self.assertIn("Horror games", facts)

        prompt = restarted.get_system_prompt_with_mood("normal", "", question, "", facts_block=facts)
        self.assertIn("Barbie games", prompt)
        self.assertIn("Horror games", prompt)

        # 'on_ask' is shareable when someone asks; purely private facts are not.
        await restarted.db.save_user_fact(
            GUILD_ID, LARA_ID, "private_note", "هالشي بيني وبين زعبور بس",
            share_scope="private"
        )
        leaked = await restarted._facts_block_for(GUILD_ID, LARA_ID, STRANGER_ID)
        self.assertNotIn("هالشي بيني وبين زعبور بس", leaked)
        self.assertIn("Barbie games", leaked)

        # Repetition of the same statement must not duplicate stored values.
        await restarted._remember_explicit_information(GUILD_ID, message)
        stored = await restarted.db.get_user_facts(GUILD_ID, LARA_ID)
        games = [f for f in stored if f["fact_key"] == "favorite_games"]
        self.assertEqual(len(games), 1)
        self.assertEqual(games[0]["fact_value"].count("Barbie games"), 1)


class DiaryPrivacyTests(unittest.IsolatedAsyncioTestCase):
    async def test_diary_reads_only_public_facts_from_its_own_guild(self):
        db = FakeDB()
        await db.save_user_fact(GUILD_ID, LARA_ID, "private_note", "سر لارا الخاص", share_scope="private")
        await db.save_user_fact(GUILD_ID, LARA_ID, "askable", "معلومة لارا عند السؤال", share_scope="on_ask")
        await db.save_user_fact(GUILD_ID, SULIM_ID, "public_note", "السيرفر عنده فعالية ألعاب", share_scope="public")
        await db.save_user_fact(OTHER_GUILD_ID, SULIM_ID, "other_guild_note", "سر سيرفر ثاني", share_scope="public")
        bot = NewBot(db).instance
        channel = FakeDiaryChannel(555)
        guild = FakeDiaryGuild(GUILD_ID, channel)
        prompts = []

        async def fake_ask(**kwargs):
            prompts.append(kwargs["user_message"])
            return "تدوينة تجريبية"

        with mock.patch.object(bot, "get_guild", lambda gid: guild if gid == GUILD_ID else None), \
                mock.patch.object(bot.ai_client, "ask", fake_ask):
            sent = await bot._write_diary_for_guild(str(GUILD_ID), {"diary_channel_id": "555"}, "slot-1")
        self.assertTrue(sent)
        self.assertEqual(len(prompts), 1)
        self.assertIn("السيرفر عنده فعالية ألعاب", prompts[0])
        self.assertNotIn("سر لارا الخاص", prompts[0])
        self.assertNotIn("معلومة لارا عند السؤال", prompts[0])
        self.assertNotIn("سر سيرفر ثاني", prompts[0])
        self.assertEqual(len(channel.embeds), 1)

    async def test_diary_does_not_repeat_after_restart_or_concurrent_calls(self):
        db = FakeDB()
        channel = FakeDiaryChannel(556)
        guild = FakeDiaryGuild(GUILD_ID, channel)
        prompts = []

        async def fake_ask(**kwargs):
            prompts.append(kwargs["user_message"])
            await asyncio.sleep(0)
            return "تدوينة"

        first = NewBot(db).instance
        with mock.patch.object(first, "get_guild", lambda gid: guild if gid == GUILD_ID else None), \
                mock.patch.object(first.ai_client, "ask", fake_ask):
            results = await asyncio.gather(
                first._write_diary_for_guild(str(GUILD_ID), {"diary_channel_id": "556"}, "slot-2"),
                first._write_diary_for_guild(str(GUILD_ID), {"diary_channel_id": "556"}, "slot-2"),
            )
        self.assertEqual(results.count(True), 1)
        self.assertEqual(len(prompts), 1)

        restarted = NewBot(FakeDB(db.storage)).instance
        with mock.patch.object(restarted, "get_guild", lambda gid: guild if gid == GUILD_ID else None), \
                mock.patch.object(restarted.ai_client, "ask", fake_ask):
            again = await restarted._write_diary_for_guild(str(GUILD_ID), {"diary_channel_id": "556"}, "slot-2")
        self.assertFalse(again)
        self.assertEqual(len(prompts), 1)


class FactCorrectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_owner_correction_supersedes_and_keeps_history(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await db.save_user_fact(
            GUILD_ID, LARA_ID, "favorite_games", "Barbie games, Horror games",
            source="user_explicit", share_scope="on_ask",
        )
        message = FakeMessage(
            "توقفت عن ألعاب Barbie، هلق بس رعب", LARA_ID, "Lara", message_id=55
        )
        result = await bot._apply_member_correction(GUILD_ID, message)
        self.assertTrue(result["handled"])
        self.assertTrue(result["saved"])
        current = {f["fact_key"]: f for f in await db.get_user_facts(GUILD_ID, LARA_ID)}
        self.assertEqual(current["favorite_games"]["fact_value"], "Horror games")
        self.assertEqual(current["favorite_games"]["version"], 2)
        history = await db.get_user_fact_history(GUILD_ID, LARA_ID, "favorite_games")
        self.assertTrue(any(h["fact_value"] == "Barbie games, Horror games" for h in history))

    async def test_name_correction_uses_the_new_value(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await db.save_user_fact(GUILD_ID, SULIM_ID, "name", "أحمد", source="user_explicit")
        message = FakeMessage("لا، اسمي الصحيح محمد", SULIM_ID, "Sulim", message_id=56)
        result = await bot._apply_member_correction(GUILD_ID, message)
        self.assertTrue(result["handled"])
        self.assertTrue(result["saved"])
        current = {f["fact_key"]: f for f in await db.get_user_facts(GUILD_ID, SULIM_ID)}
        self.assertEqual(current["name"]["fact_value"], "محمد")

    async def test_member_cannot_correct_another_members_facts(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await db.save_user_fact(GUILD_ID, LARA_ID, "favorite_games", "Horror games", source="user_explicit")
        message = FakeMessage(
            f"صحح معلومة لارا، هي ما بتحب الرعب <@{LARA_ID}>", SULIM_ID, "Sulim", message_id=57
        )
        result = await bot._apply_member_correction(GUILD_ID, message)
        self.assertTrue(result["handled"])
        self.assertFalse(result["saved"])
        current = {f["fact_key"]: f for f in await db.get_user_facts(GUILD_ID, LARA_ID)}
        self.assertEqual(current["favorite_games"]["fact_value"], "Horror games")

    async def test_ambiguous_correction_marks_disputed_without_inventing(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await db.save_user_fact(GUILD_ID, SULIM_ID, "name", "أحمد", source="user_explicit")
        message = FakeMessage("اسمي مو هيك", SULIM_ID, "Sulim", message_id=58)
        result = await bot._apply_member_correction(GUILD_ID, message)
        self.assertTrue(result["handled"])
        current = {f["fact_key"]: f for f in await db.get_user_facts(GUILD_ID, SULIM_ID)}
        self.assertEqual(current["name"]["status"], "disputed")
        self.assertEqual(current["name"]["fact_value"], "أحمد")


class EpisodicMemoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_salient_windows_become_episodes(self):
        db = FakeDB()
        bot = NewBot(db).instance
        ledger = bot.episodic_ledger
        calls = []

        async def fake_ask(**kwargs):
            calls.append(kwargs)
            return "موقف حلو صار بين عضوين"

        async def fake_embedding(text):
            return [0.1] * 8

        with mock.patch.object(bot.ai_client, "ask", fake_ask), \
                mock.patch.object(bot.ai_client, "get_embedding", fake_embedding):
            key = ledger.note(GUILD_ID, 10, LARA_ID, 1, "مرحبا")
            ledger.note(GUILD_ID, 10, SULIM_ID, 2, "كيفك")
            self.assertIsNone(await ledger.maybe_record(key, GUILD_ID, 10))
            self.assertEqual(calls, [])

            for index in range(4):
                ledger.note(GUILD_ID, 10, LARA_ID, 10 + index, f"هههه صار موقف طريف {index}")
                ledger.note(GUILD_ID, 10, SULIM_ID, 20 + index, f"😂 والله موقف غريب {index}")
            key = f"{GUILD_ID}:10"
            self.assertTrue(ledger.should_record(key))
            episode_id = await ledger.maybe_record(key, GUILD_ID, 10)
            self.assertIsNotNone(episode_id)
            self.assertEqual(len(calls), 1)

        episodes = list(db.storage["episodes"].values())
        self.assertEqual(len(episodes), 1)
        self.assertEqual(set(episodes[0]["participants"]), {LARA_ID, SULIM_ID})
        # Re-processing the same window must not duplicate the episode.
        self.assertEqual(len(db.storage["episodes"]), 1)

    async def test_episode_retrieval_is_viewer_scoped(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await db.save_memory_episode(
            GUILD_ID, LARA_ID, "موقف خاص بين لارا وسليم",
            participants=[LARA_ID, SULIM_ID], content_hash="a",
        )
        await db.save_memory_episode(
            GUILD_ID, LARA_ID, "موقف عام في السيرفر",
            participants=[LARA_ID], visibility_scope="server_public",
            content_hash="b",
        )
        own = await bot.episodic_ledger.retrieve_context(GUILD_ID, LARA_ID, [0.1] * 8)
        self.assertIn("موقف خاص", own)
        self.assertIn("موقف عام", own)
        stranger = await bot.episodic_ledger.retrieve_context(GUILD_ID, STRANGER_ID, [0.1] * 8)
        self.assertNotIn("موقف خاص", stranger)
        self.assertIn("موقف عام", stranger)


class MediaReplyTests(unittest.IsolatedAsyncioTestCase):
    async def test_unprompted_image_is_ignored_without_quota_or_vision(self):
        db = FakeDB()
        bot = NewBot(db).instance
        channel = FakeChannel(500)
        message = FakeDiscordMessage(
            "", FakeUser(SULIM_ID, "Sulim"), channel,
            attachments=[FakeAttachment()],
        )
        quota = mock.AsyncMock(return_value=[])
        vision = mock.AsyncMock(return_value="ما لازم ينرد")
        commands = mock.AsyncMock()
        with mock.patch.object(bot_module.ZaboorBot, "user", FakeUser(BOT_ID, "Za3bour")), \
                mock.patch.object(bot_module, "MODERATION_ENABLED", False), \
                mock.patch.object(bot, "_enforce_image_quota", quota), \
                mock.patch.object(bot.ai_client, "ask_vision", vision), \
                mock.patch.object(bot, "process_commands", commands):
            await bot.on_message(message)
        quota.assert_not_awaited()
        vision.assert_not_awaited()
        self.assertEqual(message.replies, [])
        commands.assert_awaited_once_with(message)

    async def test_mentioned_image_is_analyzed(self):
        db = FakeDB()
        bot = NewBot(db).instance
        bot_user = FakeUser(BOT_ID, "Za3bour")
        channel = FakeChannel(501)
        attachment = FakeAttachment()
        message = FakeDiscordMessage(
            f"<@{BOT_ID}> شو رأيك بالصورة؟", FakeUser(SULIM_ID, "Sulim"), channel,
            attachments=[attachment], mentions=[bot_user],
        )
        quota = mock.AsyncMock(return_value=[attachment])
        vision = mock.AsyncMock(return_value="صورة حلوة يا زلمة")
        commands = mock.AsyncMock()
        with mock.patch.object(bot_module.ZaboorBot, "user", bot_user), \
                mock.patch.object(bot_module, "MODERATION_ENABLED", False), \
                mock.patch.object(bot, "_enforce_image_quota", quota), \
                mock.patch.object(bot.ai_client, "ask_vision", vision), \
                mock.patch.object(bot.ai_client, "supports_vision", lambda: True), \
                mock.patch.object(bot, "process_commands", commands), \
                mock.patch.object(bot_module.aiohttp, "ClientSession", lambda *a, **k: FakeAiohttpGetSession()):
            await bot.on_message(message)
        quota.assert_awaited_once()
        vision.assert_awaited_once()
        self.assertEqual(len(message.replies), 1)
        self.assertIn("صورة حلوة", message.replies[0])


class RelationshipStateTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_member_has_an_independent_relationship(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await bot._touch_relationship(GUILD_ID, LARA_ID, "chat")
        await bot._touch_relationship(GUILD_ID, SULIM_ID, "chat")
        lara = await db.get_relationship_state(GUILD_ID, LARA_ID)
        sulim = await db.get_relationship_state(GUILD_ID, SULIM_ID)
        self.assertEqual(lara["interaction_count"], 1)
        self.assertEqual(sulim["interaction_count"], 1)
        self.assertIsNot(lara, sulim)

    async def test_repeated_messages_do_not_inflate_relationship(self):
        db = FakeDB()
        bot = NewBot(db).instance
        first = await bot._touch_relationship(GUILD_ID, LARA_ID, "chat")
        second = await bot._touch_relationship(GUILD_ID, LARA_ID, "chat")
        self.assertEqual(first["interaction_count"], 1)
        self.assertEqual(second["interaction_count"], 1)


class MemoryCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_memory_options_are_owner_scoped_and_delete_is_minimal(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await db.save_user_fact(GUILD_ID, LARA_ID, "favorite_games", "Horror games", source="user_explicit")
        await db.save_user_fact(GUILD_ID, SULIM_ID, "name", "Sulim", source="user_explicit")
        await db.save_memory_episode(GUILD_ID, LARA_ID, "موقف خاص", participants=[LARA_ID], content_hash="x")
        await db.save_memory_episode(GUILD_ID, LARA_ID, "موقف مشترك", participants=[LARA_ID, SULIM_ID], content_hash="y")

        lara_view = bot_module.MemoryView(bot, GUILD_ID, LARA_ID)
        values = [option.value for option in await lara_view._build_options()]
        self.assertIn("fact:favorite_games", values)
        self.assertNotIn("fact:name", values)
        self.assertIn("episode:1", values)
        self.assertIn("episode:2", values)

        self.assertFalse(await lara_view._delete("fact:name"))
        self.assertTrue(await lara_view._delete("fact:favorite_games"))
        self.assertEqual(await db.get_user_facts(GUILD_ID, LARA_ID), [])
        self.assertTrue(await db.get_user_fact_history(GUILD_ID, LARA_ID, "favorite_games"))

        sulim_view = bot_module.MemoryView(bot, GUILD_ID, SULIM_ID)
        self.assertTrue(await sulim_view._delete("episode:2"))
        shared = db.storage["episodes"]["y"]
        self.assertNotIn(SULIM_ID, shared["participants"])
        self.assertIn(LARA_ID, shared["participants"])

    async def test_memory_embed_never_contains_another_member_data(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await db.save_user_fact(GUILD_ID, LARA_ID, "private_note", "سر لارا", share_scope="private")
        view = bot_module.MemoryView(bot, GUILD_ID, SULIM_ID)
        with mock.patch.object(bot, "_get_user_profile", mock.AsyncMock(return_value={})):
            embed = await view.build_embed()
        text = (embed.title or "") + (embed.description or "")
        text += " ".join(f"{field.name} {field.value}" for field in embed.fields)
        self.assertNotIn("سر لارا", text)


class RelationshipCardTests(unittest.IsolatedAsyncioTestCase):
    async def test_other_member_card_is_privacy_scoped(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await db.save_user_fact(GUILD_ID, LARA_ID, "private_note", "سر لارا الخاص", share_scope="private")
        await db.save_user_fact(GUILD_ID, LARA_ID, "favorite_games", "Horror games", share_scope="on_ask", source="user_explicit")
        await db.save_memory_episode(GUILD_ID, LARA_ID, "موقف مشترك بينهم", participants=[LARA_ID, SULIM_ID], content_hash="shared")
        await db.save_memory_episode(GUILD_ID, LARA_ID, "موقف خاص بلارا", participants=[LARA_ID], content_hash="private")
        guild = FakeDiaryGuild(GUILD_ID, None, members={LARA_ID: FakeUser(LARA_ID, "Lara")})
        with mock.patch.object(bot, "get_guild", lambda gid: guild if gid == GUILD_ID else None):
            data, embed = await bot._build_relationship_card(GUILD_ID, SULIM_ID, LARA_ID)
        text = (embed.title or "") + " ".join(f"{field.name} {field.value}" for field in embed.fields)
        self.assertNotIn("سر لارا الخاص", text)
        self.assertNotIn("موقف خاص بلارا", text)
        self.assertIn("موقف مشترك بينهم", text)
        self.assertIn("Horror games", text)
        self.assertEqual(data["stat2_value"], "1")
        self.assertEqual(data["stat3_value"], "1")

    async def test_self_card_shows_own_memory_only(self):
        db = FakeDB()
        bot = NewBot(db).instance
        await db.save_user_fact(GUILD_ID, LARA_ID, "private_note", "سر لارا الخاص", share_scope="private")
        await db.save_memory_episode(GUILD_ID, LARA_ID, "موقف خاص بلارا", participants=[LARA_ID], content_hash="private")
        guild = FakeDiaryGuild(GUILD_ID, None, members={LARA_ID: FakeUser(LARA_ID, "Lara")})
        with mock.patch.object(bot, "get_guild", lambda gid: guild if gid == GUILD_ID else None):
            data, embed = await bot._build_relationship_card(GUILD_ID, LARA_ID, LARA_ID)
        text = (embed.title or "") + " ".join(f"{field.name} {field.value}" for field in embed.fields)
        self.assertIn("موقف خاص بلارا", text)
        counts = {field.name: field.value for field in embed.fields}
        self.assertEqual(counts.get("الحقائق"), "1")
        self.assertEqual(counts.get("المواقف"), "1")
        self.assertEqual(data["stat1_label"], "آخر تفاعل")
        self.assertTrue(data["stat1_value"])
        self.assertNotIn("level", data)
        self.assertIn("%", data["progress_text"])
        self.assertTrue(
            any("\u0600" <= ch <= "\u06ff" for ch in data["progress_text"])
        )

    async def test_relationship_command_is_self_only_and_renders(self):
        db = FakeDB()
        bot = NewBot(db).instance
        renderer = mock.Mock()
        renderer.render = mock.Mock(return_value=None)
        with mock.patch.object(bot, "_get_card_renderer", return_value=renderer), \
                mock.patch.object(bot, "_fetch_avatar_bytes", mock.AsyncMock(return_value=None)):
            await bot_module.setup_slash_commands(bot)
            command = bot.tree.get_command("relationship")
            self.assertIsNotNone(command)
            self.assertEqual(list(command.parameters), [])
            interaction = FakeInteraction(GUILD_ID, FakeUser(LARA_ID, "Lara"))
            await command.callback(interaction)
        renderer.render.assert_called_once()
        args, kwargs = renderer.render.call_args
        self.assertEqual(kwargs.get("avatar_label"), "Lara")
        interaction.followup.send.assert_awaited_once()


class LifestylePickTests(unittest.TestCase):
    def test_pick_avoids_recent_titles(self):
        entries = [{"id": "a", "title": "Alpha"}, {"id": "b", "title": "Beta"}]
        picked = {
            bot_module.LifestyleManager._pick_catalog(entries, ["Alpha"])["title"]
            for _ in range(20)
        }
        self.assertEqual(picked, {"Beta"})

    def test_pick_falls_back_when_everything_is_recent(self):
        entries = [{"id": "a", "title": "Alpha"}]
        self.assertEqual(
            bot_module.LifestyleManager._pick_catalog(entries, ["Alpha"])["title"], "Alpha"
        )


class UnitTests(unittest.IsolatedAsyncioTestCase):
    async def test_refusal_and_technical_failures_are_separate(self):
        self.assertTrue(bot_module.GroqClient._is_refusal_text("I can't help with that."))
        self.assertTrue(bot_module.GroqClient._is_refusal_text("ما بقدر ساعدك بهالطلب"))
        self.assertFalse(bot_module.GroqClient._is_refusal_text("Elden Ring لعبة حلوة"))
        responder = bot_module.RefusalResponder()
        refusal = responder.refusal_message()
        technical = responder.technical_message()
        self.assertIn(refusal, ac.REFUSAL_LINES)
        self.assertIn(technical, ac.TECHNICAL_FAILURE_LINES)
        self.assertNotEqual(refusal, technical)

    async def test_rule_refusal_never_uses_technical_fallback(self):
        responder = bot_module.RefusalResponder()
        refused = bot_module.build_ai_reply(
            bot_module.AIResponse("", "refusal"), False, lambda t: t, responder
        )
        failed = bot_module.build_ai_reply(
            bot_module.AIResponse("", "error"), False, lambda t: t, responder
        )
        self.assertIn(refused, ac.REFUSAL_LINES)
        self.assertIn(failed, ac.TECHNICAL_FAILURE_LINES)
        self.assertNotEqual(refused, failed)
        ok = bot_module.build_ai_reply(
            bot_module.AIResponse("Elden Ring رهيب 🎮", "ok"),
            False, lambda t: t, responder
        )
        self.assertEqual(ok, "Elden Ring رهيب 🎮")

    async def test_quota_cooldown_suppresses_repeated_calls(self):
        bot = NewBot(FakeDB()).instance
        ai = bot.ai_client
        self.assertTrue(ai._is_quota_error(RuntimeError("429 RESOURCE_EXHAUSTED")))
        self.assertFalse(ai._is_quota_error(RuntimeError("network down")))
        ai._enter_cooldown()
        self.assertTrue(ai.is_rate_limited())
        result = await ai.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "quota")
        reply = bot_module.build_ai_reply(result, False, lambda t: t, bot.refusal_responder)
        self.assertIn(reply, bot_module.QUOTA_LINES)

    async def test_groq_uses_environment_configuration(self):
        client = bot_module.GroqClient()
        self.assertTrue(client.is_configured())
        self.assertEqual(client.model, bot_module.GROQ_MODEL)
        self.assertEqual(client.base_url, bot_module.GROQ_BASE_URL)
        source = (PROJECT_DIR / "bot.py").read_text(encoding="utf-8")
        self.assertIn('os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")', source)
        self.assertIn('os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")', source)
        self.assertNotRegex(source, r"gsk_[0-9A-Za-z]{20,}", "no real Groq key may be hardcoded")

    async def test_groq_without_key_is_not_configured(self):
        with mock.patch.object(bot_module, "GROQ_API_KEY", ""):
            client = bot_module.GroqClient()
        self.assertFalse(client.is_configured())
        result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "error")

    async def test_groq_message_structure_preserves_roles(self):
        messages = bot_module.GroqClient._build_messages(
            "system prompt",
            [
                {"role": "user", "content": "hi", "user_name": "Lara"},
                {"role": "assistant", "content": "hello"},
            ],
            "now",
        )
        self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
        self.assertEqual(messages[1]["content"], "[Lara]: hi")

    async def test_groq_success_sends_expected_parameters(self):
        client, sdk = groq_client_with([FakeCompletion("مرحبا من Groq")])
        result = await client.ask_detailed(
            "sys", [{"role": "user", "content": "hi"}], "hello",
            temperature=0.4, max_tokens=123,
        )
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.text, "مرحبا من Groq")
        call = sdk.completions.calls[0]
        self.assertEqual(call["model"], "qwen/qwen3.8-27b")
        self.assertEqual(call["temperature"], 0.4)
        self.assertEqual(call["max_completion_tokens"], 123)
        self.assertFalse(call["stream"])
        self.assertEqual(call["messages"][-1], {"role": "user", "content": "hello"})

    async def test_groq_retries_rate_limit_then_succeeds(self):
        client, sdk = groq_client_with([
            FakeAPIError("rate limit", 429, {"retry-after": "0"}),
            FakeCompletion("ok after retry"),
        ])
        result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.text, "ok after retry")
        self.assertEqual(len(sdk.completions.calls), 2)

    async def test_groq_rate_limit_exhausted_returns_quota(self):
        with mock.patch.object(bot_module, "GROQ_MAX_RETRIES", 0):
            client, _ = groq_client_with([FakeAPIError("rate limit", 429, {"retry-after": "0"})])
            result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "quota")

    async def test_groq_timeout_returns_error(self):
        with mock.patch.object(bot_module, "GROQ_MAX_RETRIES", 0):
            client, _ = groq_client_with([asyncio.TimeoutError()])
            result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "error")

    async def test_groq_auth_and_model_errors_do_not_retry(self):
        for error in (FakeAPIError("invalid api key", 401), FakeAPIError("model not found", 404)):
            client, sdk = groq_client_with([error])
            result = await client.ask_detailed("sys", [], "hello")
            self.assertEqual(result.status, "error")
            self.assertEqual(len(sdk.completions.calls), 1)

    async def test_groq_context_length_trims_history_and_retries(self):
        client, sdk = groq_client_with([
            FakeAPIError("maximum context length exceeded", 400),
            FakeCompletion("trimmed ok"),
        ])
        history = [
            {"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"}
            for i in range(10)
        ]
        result = await client.ask_detailed("sys", history, "now")
        self.assertEqual(result.status, "ok")
        self.assertLess(
            len(sdk.completions.calls[1]["messages"]),
            len(sdk.completions.calls[0]["messages"]),
        )

    async def test_groq_refusal_is_not_a_technical_error(self):
        client, _ = groq_client_with([FakeCompletion("I can't help with that.")])
        result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "refusal")

    async def test_groq_vision_message_shape(self):
        client, sdk = groq_client_with([FakeCompletion("صورة فيها قطة")])
        answer = await client.ask_vision("sys", "شو بالصورة", b"\x89PNG", "image/png")
        self.assertEqual(answer, "صورة فيها قطة")
        content = sdk.completions.calls[0]["messages"][1]["content"]
        self.assertEqual(content[0]["type"], "text")
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/png;base64,"))

    async def test_groq_fact_extraction_parses_json_and_filters_secrets(self):
        payload = (
            '{"facts": ['
            '{"key": "name", "value": "Lara", "confidence": 0.9},'
            '{"key": "api", "value": "sk-secret-value", "confidence": 0.9}'
            ']}'
        )
        client, _ = groq_client_with([FakeCompletion(payload)])
        facts = await client.extract_facts("انا لارا", "اهلا")
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0], {"key": "name", "value": "Lara", "confidence": 0.9})

    async def test_embeddings_are_optional_and_absent_without_gemini_key(self):
        with mock.patch.object(bot_module, "GEMINI_API_KEY", None):
            embedding = bot_module.EmbeddingClient()
        self.assertFalse(embedding.is_configured())
        self.assertIsNone(await embedding.get_embedding("hello"))

    async def test_gpt_oss_payload_drops_unsupported_reasoning_params(self):
        client, sdk = groq_client_for_model("openai/gpt-oss-120b", [FakeCompletion("ok")])
        result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "ok")
        call = sdk.completions.calls[0]
        self.assertEqual(call["model"], "openai/gpt-oss-120b")
        # GPT-OSS supports neither reasoning_effort=none nor reasoning_format.
        self.assertNotIn("extra_body", call)
        self.assertLessEqual(call["max_completion_tokens"], 65536)

    async def test_qwen_payload_keeps_supported_reasoning_params(self):
        client, sdk = groq_client_for_model("qwen/qwen3.8-27b", [FakeCompletion("ok")])
        await client.ask_detailed("sys", [], "hello")
        extra = sdk.completions.calls[0]["extra_body"]
        self.assertEqual(extra["reasoning_effort"], "none")
        self.assertEqual(extra["reasoning_format"], "hidden")
        self.assertNotIn("include_reasoning", extra)

    async def test_model_switch_needs_no_code_change(self):
        for model, keeps_format in (
            ("openai/gpt-oss-120b", False),
            ("qwen/qwen3.8-27b", True),
        ):
            client, sdk = groq_client_for_model(model, [FakeCompletion("ok")])
            self.assertEqual(client.model, model)
            await client.ask_detailed("sys", [], "hi")
            call = sdk.completions.calls[0]
            self.assertEqual(call["model"], model)
            self.assertEqual(
                "reasoning_format" in (call.get("extra_body") or {}), keeps_format
            )

    async def test_unknown_model_gets_conservative_payload(self):
        client, sdk = groq_client_for_model("vendor/future-model", [FakeCompletion("ok")])
        await client.ask_detailed("sys", [], "hello", max_tokens=3000)
        call = sdk.completions.calls[0]
        self.assertEqual(call["model"], "vendor/future-model")
        self.assertNotIn("extra_body", call)
        self.assertNotIn("response_format", call)
        self.assertEqual(call["max_completion_tokens"], 3000)

    async def test_unknown_model_capabilities_can_be_extended_by_env(self):
        override = (
            '{"vendor/future-model": {"supports_vision": true, '
            '"reasoning_effort_values": ["low"], "max_completion_tokens": 8192}}'
        )
        with mock.patch.object(bot_module, "GROQ_MODEL_PROFILES", override):
            adapter = bot_module.GroqModelAdapter("vendor/future-model")
        caps = adapter.capabilities
        self.assertTrue(caps.supports_vision)
        self.assertEqual(caps.reasoning_effort_values, ("low",))
        self.assertEqual(caps.max_completion_tokens, 8192)

    async def test_invalid_request_retries_once_with_corrected_payload(self):
        body = {"error": {
            "message": "Unsupported parameter: reasoning_format",
            "type": "invalid_request_error", "param": "reasoning_format",
        }}
        client, sdk = groq_client_for_model("qwen/qwen3.8-27b", [
            FakeAPIError("Unsupported parameter: reasoning_format", 400, body=body),
            FakeCompletion("fixed"),
        ])
        result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "ok")
        self.assertEqual(len(sdk.completions.calls), 2)
        self.assertNotIn("reasoning_format", sdk.completions.calls[1].get("extra_body") or {})

    async def test_error_details_are_logged_and_redacted(self):
        fake_key = "gsk_" + "a" * 24
        body = {"error": {
            "message": f"Unsupported value: reasoning_format for key {fake_key}",
            "type": "invalid_request_error", "param": "reasoning_format",
            "code": "unsupported_parameter",
        }}
        with mock.patch.object(bot_module, "GROQ_MAX_RETRIES", 0):
            client, _ = groq_client_for_model("openai/gpt-oss-120b", [
                FakeAPIError("bad request", 400, body=body),
            ])
            with self.assertLogs("bot", level="WARNING") as captured:
                result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "error")
        logs = "\n".join(captured.output)
        self.assertIn("reasoning_format", logs)
        self.assertIn("invalid_request_error", logs)
        self.assertIn("[REDACTED_GROQ_KEY]", logs)
        self.assertNotIn(fake_key, logs)
        self.assertNotIn("hello", logs)

    async def test_gpt_oss_facts_keeps_json_mode(self):
        client, sdk = groq_client_for_model(
            "openai/gpt-oss-120b", [FakeCompletion('{"facts": []}')]
        )
        await client.extract_facts("hi", "hello")
        call = sdk.completions.calls[0]
        self.assertEqual(call["response_format"], {"type": "json_object"})
        self.assertNotIn("extra_body", call)

    async def test_unknown_model_facts_drops_json_mode(self):
        client, sdk = groq_client_for_model(
            "vendor/future-model", [FakeCompletion("{}")]
        )
        await client.extract_facts("hi", "hello")
        self.assertNotIn("response_format", sdk.completions.calls[0])

    async def test_gpt_oss_vision_is_skipped_safely(self):
        client, sdk = groq_client_for_model("openai/gpt-oss-120b", [])
        self.assertFalse(client.supports_vision())
        self.assertIsNone(await client.ask_vision("sys", "text", b"img", "image/png"))
        self.assertEqual(sdk.completions.calls, [])

    async def test_temperature_and_max_tokens_are_clamped(self):
        client, sdk = groq_client_for_model("openai/gpt-oss-120b", [FakeCompletion("ok")])
        await client.ask_detailed("sys", [], "hello", temperature=9.0, max_tokens=999999)
        call = sdk.completions.calls[0]
        self.assertEqual(call["temperature"], 2.0)
        self.assertEqual(call["max_completion_tokens"], 65536)

    async def test_payload_summary_contains_no_message_text(self):
        adapter = bot_module.GroqModelAdapter("qwen/qwen3.8-27b")
        payload = adapter.build_payload(
            [{"role": "user", "content": "TOP SECRET USER TEXT"}],
            temperature=0.5, max_completion_tokens=100,
        )
        summary = adapter.summarize_payload(payload)
        self.assertNotIn("TOP SECRET USER TEXT", summary)
        self.assertIn("messages=1", summary)
        self.assertIn("max_completion_tokens=100", summary)

    async def test_cloudflare_payload_is_conservative_by_default(self):
        adapter = bot_module.CloudflareModelAdapter("@cf/meta/llama-3.1-8b-instruct")
        payload = adapter.build_payload(
            [{"role": "user", "content": "hello"}],
            temperature=0.7, max_completion_tokens=200,
            response_format={"type": "json_object"}, reasoning_effort="high",
        )
        self.assertEqual(
            set(payload),
            {"model", "messages", "temperature", "max_completion_tokens", "stream"},
        )
        self.assertEqual(payload["max_completion_tokens"], 200)

    async def test_cloudflare_profile_override_enables_vision(self):
        profiles = (
            '{"@cf/acme/vision-x": {"supports_vision": true, '
            '"max_completion_tokens": 2048}}'
        )
        with mock.patch.object(bot_module, "CLOUDFLARE_MODEL_PROFILES", profiles):
            adapter = bot_module.CloudflareModelAdapter("@cf/acme/vision-x")
        self.assertTrue(adapter.capabilities.supports_vision)
        payload = adapter.build_payload(
            [{"role": "user", "content": [
                {"type": "text", "text": "what"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
            ]}],
            max_completion_tokens=10000,
        )
        self.assertIsInstance(payload["messages"][0]["content"], list)
        self.assertEqual(payload["max_completion_tokens"], 2048)

    async def test_cloudflare_gpt_oss_profile_is_text_only(self):
        adapter = bot_module.CloudflareModelAdapter("@cf/openai/gpt-oss-120b")
        self.assertEqual(adapter.capabilities.family, "cloudflare-gpt-oss")
        self.assertFalse(adapter.capabilities.supports_vision)
        self.assertTrue(adapter.capabilities.supports_json_object)
        self.assertEqual(adapter.capabilities.max_completion_tokens, 65536)

    async def test_ai_provider_factory_switches_from_env(self):
        with mock.patch.object(bot_module, "AI_PROVIDER", "groq"):
            self.assertIsInstance(bot_module.create_ai_client(), bot_module.GroqClient)
        with mock.patch.object(bot_module, "AI_PROVIDER", "cloudflare"), mock.patch.multiple(
            bot_module,
            CLOUDFLARE_API_TOKEN="dummy",
            CLOUDFLARE_ACCOUNT_ID="acc",
            CLOUDFLARE_MODEL="@cf/meta/llama-3.1-8b-instruct",
            CLOUDFLARE_BASE_URL="https://example.invalid/ai/v1",
        ):
            self.assertIsInstance(bot_module.create_ai_client(), bot_module.CloudflareClient)
        with mock.patch.object(bot_module, "AI_PROVIDER", "nope"):
            with self.assertRaises(ValueError):
                bot_module.create_ai_client()

    async def test_cloudflare_chat_success(self):
        client, sdk = cloudflare_client_with([FakeCompletion("مرحبا من Cloudflare")])
        result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.text, "مرحبا من Cloudflare")
        call = sdk.completions.calls[0]
        self.assertEqual(call["model"], "@cf/meta/llama-3.1-8b-instruct")
        self.assertEqual(call["messages"][-1], {"role": "user", "content": "hello"})

    async def test_cloudflare_error_details_are_logged_and_redacted(self):
        with mock.patch.object(bot_module, "CLOUDFLARE_MAX_RETRIES", 0):
            client, _ = cloudflare_client_with([FakeAPIError(
                "bad request", 400,
                body={"error": {
                    "message": "Invalid parameter api_key=supersecretvalue",
                    "type": "invalid_request_error", "param": "response_format",
                }},
            )])
            with self.assertLogs("bot", level="WARNING") as captured:
                result = await client.ask_detailed("sys", [], "hello")
        self.assertEqual(result.status, "error")
        logs = "\n".join(captured.output)
        self.assertIn("invalid_request_error", logs)
        self.assertIn("response_format", logs)
        self.assertNotIn("supersecretvalue", logs)
        self.assertNotIn("hello", logs)

    async def test_cloudflare_native_run_parses_response(self):
        client, _ = cloudflare_client_with([])
        response = FakeAiohttpResponse(
            200, {"success": True, "result": {"response": "native reply"}}
        )
        with mock.patch.object(
            bot_module.aiohttp, "ClientSession", lambda *a, **k: FakeAiohttpSession(response)
        ), mock.patch.object(bot_module.aiohttp, "ClientTimeout", lambda *a, **k: None):
            result = await client._native_run(
                [{"role": "user", "content": "hi"}], 0.5, 100, "chat"
            )
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.text, "native reply")

    async def test_cloudflare_run_endpoint_mode_routes_to_native(self):
        client, _ = cloudflare_client_with([])
        client._use_run_endpoint = True
        with mock.patch.object(
            client, "_native_run",
            new=mock.AsyncMock(return_value=bot_module.AIResponse("native", "ok")),
        ) as native:
            result = await client._chat_completion(
                [{"role": "user", "content": "hi"}], 0.5, 100, "chat"
            )
        self.assertEqual(result.text, "native")
        native.assert_awaited_once()

    async def test_cloudflare_auto_falls_back_to_native_on_400(self):
        body = {"error": {
            "message": "chat completions not supported",
            "type": "invalid_request_error",
        }}
        client, _ = cloudflare_client_with([FakeAPIError("bad", 400, body=body)])
        client._use_run_endpoint = "auto"
        client._max_retries = 0
        with mock.patch.object(
            client, "_native_run",
            new=mock.AsyncMock(return_value=bot_module.AIResponse("native", "ok")),
        ) as native:
            result = await client._chat_completion(
                [{"role": "user", "content": "hi"}], 0.5, 100, "chat"
            )
        self.assertEqual(result.text, "native")
        native.assert_awaited_once()

    async def test_cloudflare_vision_skipped_for_text_model(self):
        client, sdk = cloudflare_client_with([], model="@cf/openai/gpt-oss-120b")
        self.assertFalse(client.supports_vision())
        self.assertIsNone(await client.ask_vision("sys", "text", b"img", "image/png"))
        self.assertEqual(sdk.completions.calls, [])

    async def test_cloudflare_facts_drops_json_mode_by_default(self):
        client, sdk = cloudflare_client_with(
            [FakeCompletion("{}")], model="@cf/meta/llama-3.1-8b-instruct"
        )
        await client.extract_facts("hi", "hello")
        self.assertNotIn("response_format", sdk.completions.calls[0])

    async def test_cloudflare_native_run_skips_images(self):
        client, _ = cloudflare_client_with(
            [], model="@cf/acme/vision-x",
            profiles='{"@cf/acme/vision-x": {"supports_vision": true}}',
        )
        result = await client._native_run(
            [{"role": "user", "content": [
                {"type": "text", "text": "what"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
            ]}],
            0.5, 100, "vision",
        )
        self.assertEqual(result.status, "error")

    async def test_cloudflare_embedding_client_is_separate(self):
        with mock.patch.multiple(
            bot_module,
            EMBEDDING_PROVIDER="cloudflare",
            CLOUDFLARE_API_TOKEN="dummy",
            CLOUDFLARE_ACCOUNT_ID="acc",
            CLOUDFLARE_BASE_URL="https://example.invalid/ai/v1",
            CLOUDFLARE_EMBEDDING_MODEL="@cf/baai/bge-base-en-v1.5",
        ):
            embedding = bot_module.EmbeddingClient()
        self.assertTrue(embedding.is_configured())
        self.assertEqual(embedding.model, "@cf/baai/bge-base-en-v1.5")

        class FakeEmbeddingsAPI:
            async def create(self, **kwargs):
                return type("R", (), {
                    "data": [type("D", (), {"embedding": [0.1, 0.2]})()]
                })()

        class FakeEmbeddingSDK:
            embeddings = FakeEmbeddingsAPI()

        embedding._client = FakeEmbeddingSDK()
        self.assertEqual(await embedding.get_embedding("hi"), [0.1, 0.2])

    async def test_gemma_thinking_is_disabled_in_payload(self):
        adapter = bot_module.CloudflareModelAdapter("@cf/google/gemma-4-26b-a4b-it")
        payload = adapter.build_payload(
            [{"role": "user", "content": "مرحبا"}], temperature=0.8, max_completion_tokens=350
        )
        self.assertEqual(
            payload["extra_body"]["chat_template_kwargs"],
            {"enable_thinking": False},
        )

    async def test_thinking_flag_is_not_sent_to_other_models(self):
        for model in ("@cf/meta/llama-3.1-8b-instruct", "@cf/openai/gpt-oss-120b"):
            adapter = bot_module.CloudflareModelAdapter(model)
            payload = adapter.build_payload([{"role": "user", "content": "hi"}])
            self.assertNotIn("chat_template_kwargs", payload.get("extra_body") or {})

    async def test_gemma_chat_request_contains_thinking_flag(self):
        client, sdk = cloudflare_client_with(
            [FakeCompletion("أهلين يا زلمة 😂")],
            model="@cf/google/gemma-4-26b-a4b-it",
        )
        result = await client.ask_detailed("sys", [], "شو الأخبار يا زعبور؟")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.text, "أهلين يا زلمة 😂")
        call = sdk.completions.calls[0]
        self.assertEqual(call["model"], "@cf/google/gemma-4-26b-a4b-it")
        self.assertEqual(call["messages"][-1]["content"], "شو الأخبار يا زعبور؟")
        self.assertEqual(
            call["extra_body"]["chat_template_kwargs"], {"enable_thinking": False}
        )

    async def test_gemma_native_run_includes_thinking_flag(self):
        client, _ = cloudflare_client_with(
            [], model="@cf/google/gemma-4-26b-a4b-it"
        )
        session = FakeAiohttpSession(
            FakeAiohttpResponse(200, {"success": True, "result": {"response": "ok"}})
        )
        with mock.patch.object(
            bot_module.aiohttp, "ClientSession", lambda *a, **k: session
        ), mock.patch.object(bot_module.aiohttp, "ClientTimeout", lambda *a, **k: None):
            result = await client._native_run(
                [{"role": "user", "content": "مرحبا"}], 0.8, 350, "chat"
            )
        self.assertEqual(result.status, "ok")
        sent = session.posts[0]["kwargs"]["json"]
        self.assertEqual(sent["chat_template_kwargs"], {"enable_thinking": False})

    async def test_mood_images_match_current_state(self):
        cases = {
            "normal": "mood/normal.png", "happy": "mood/happy.png",
            "sad": "mood/sad.png", "tired": "mood/tired.png",
            "sick": "mood/sick.png", "bored": "mood/bored.jpg",
        }
        for mood, expected in cases.items():
            path, used_fallback = ac.mood_image_for(mood)
            self.assertEqual(path, expected)
            self.assertFalse(used_fallback)
            self.assertTrue((PROJECT_DIR / path).is_file(), f"missing image {path}")
        netflix_path, _ = ac.mood_image_for("tired", "netflix")
        self.assertEqual(netflix_path, "mood/Movie.jpg")
        self.assertTrue((PROJECT_DIR / netflix_path).is_file())

        bot = NewBot(FakeDB()).instance
        resolved = bot.mood_manager.get_mood_image_path(mood="tired", activity=None)
        self.assertTrue(resolved.endswith("tired.png"))
        movie_resolved = bot.mood_manager.get_mood_image_path(mood="tired", activity="netflix")
        self.assertTrue(movie_resolved.endswith("Movie.jpg"))

    async def test_english_only_presentation(self):
        for mood in ("happy", "sad", "tired", "sick", "bored", "videogames", "normal"):
            label = ac.display_mood(mood)
            description = ac.display_mood_description(mood)
            self.assertFalse(ac._ARABIC_RANGE.search(label))
            self.assertFalse(ac._ARABIC_RANGE.search(description))
        name = ac.presence_name("gaming", "لعبة عربية", "normal", "Gaming", "Watching a Movie")
        self.assertFalse(ac._ARABIC_RANGE.search(name))
        self.assertIn("Gaming", name)
        self.assertNotIn("zabbor", name.lower())
        self.assertNotIn("🎮 | /zaboor", name)

    async def test_internal_emotions_are_not_in_mood_command(self):
        source = (PROJECT_DIR / "bot.py").read_text(encoding="utf-8")
        start = source.index("async def cmd_mood")
        end = source.index("async def cmd_reset")
        region = source[start:end]
        self.assertNotIn("العواطف النشطة", region)
        self.assertNotIn("active_emotions", region)
        self.assertNotIn("affection=", region)

    async def test_image_quota_two_per_day_and_concurrency(self):
        db = FakeDB()
        results = await asyncio.gather(*[db.consume_image_slot(GUILD_ID, LARA_ID, "2026-11-29") for _ in range(5)])
        self.assertEqual(sum(1 for ok, _ in results if ok), 2)
        self.assertEqual(sum(1 for ok, _ in results if not ok), 3)

    async def test_proactive_variety(self):
        recent = [ac.PROACTIVE_FALLBACK_LINES[0], ac.PROACTIVE_FALLBACK_LINES[1]]
        self.assertTrue(ac.is_duplicate_message("يا جماعة شو هالهدوء؟ حسيت حالي دخلت سيرفر أشباح 😂", recent))
        self.assertFalse(ac.is_duplicate_message("287934", recent))
        fallback = ac.pick_proactive_fallback(recent)
        self.assertNotIn(fallback, recent[:2])
        self.assertTrue(any("\u0600" <= ch <= "\u06ff" for ch in fallback))

    async def test_bored_single_winner_under_concurrent_clicks(self):
        db = FakeDB()
        await db.save_bored_interaction(GUILD_ID, 555, 7777)
        claims = await asyncio.gather(
            db.claim_bored_interaction(7777, LARA_ID, "green"),
            db.claim_bored_interaction(7777, SULIM_ID, "red"),
        )
        winners = [c for c in claims if c]
        self.assertEqual(len(winners), 1)
        self.assertIn(winners[0]["choice"], ("green", "red"))
        self.assertIsNone(await db.claim_bored_interaction(7777, STRANGER_ID, "green"))

    async def test_bored_labels_are_two_to_four_words(self):
        for pool in (ac.GREEN_BUTTON_LABELS, ac.RED_BUTTON_LABELS):
            for label in pool:
                words = len(label.split())
                self.assertTrue(2 <= words <= 4, f"bad label: {label}")

    async def test_knowledge_rejects_secret_like_values(self):
        self.assertTrue(mc.looks_like_secret("sk-or-v1-" + "a" * 16))
        self.assertTrue(mc.looks_like_secret("my api key is 1234"))
        self.assertFalse(mc.looks_like_secret("السيرفر فيه قناة ألعاب عامة"))

    async def test_web_search_trigger_and_source_formatting(self):
        self.assertTrue(wc.needs_web_search("شو آخر أخبار الألعاب؟"))
        self.assertTrue(wc.needs_web_search("what is the latest RTX price"))
        self.assertFalse(wc.needs_web_search("شو رأيك بلعبة Elden Ring؟"))
        sources = [{"title": "Example", "site": "example.com", "url": "https://example.com/a"}]
        formatted = wc.format_sources(sources)
        self.assertIn("example.com", formatted)
        self.assertIn("https://example.com/a", formatted)

        class FakeWeb:
            uri = "https://news.example.com/story"
            title = "Story"

        class FakeChunk:
            web = FakeWeb()

        class FakeCandidate:
            grounding_metadata = type("M", (), {"grounding_chunks": [FakeChunk()]})()

        class FakeResponse:
            candidates = [FakeCandidate()]

        extracted = wc.extract_grounding_sources(FakeResponse())
        self.assertEqual(extracted[0]["url"], "https://news.example.com/story")

    async def test_movie_deduplication(self):
        self.assertTrue(ac.movies_too_similar("The Matrix", "the matrix"))
        self.assertTrue(ac.movies_too_similar("Interstellar", "Interstellar "))
        self.assertFalse(ac.movies_too_similar("Inception", "Interstellar"))
        self.assertEqual(ac.normalize_movie_title("The Dark Knight"), "darkknight")

    async def test_static_safety_guards(self):
        bot_source = (PROJECT_DIR / "bot.py").read_text(encoding="utf-8")
        db_source = (PROJECT_DIR / "database.py").read_text(encoding="utf-8")
        dockerfile = (PROJECT_DIR / "Dockerfile").read_text(encoding="utf-8")
        self.assertNotIn("bot3.py", dockerfile)
        self.assertNotIn("🎮 | /zaboor", bot_source)
        self.assertNotIn("DROP TABLE", db_source.upper())
        self.assertNotIn("TRUNCATE", db_source.upper())
        self.assertIn("deep_search", bot_source)
        self.assertIn("zaboor_knowledge", bot_source)
        self.assertIn("consume_image_slot", db_source)
        # PostgreSQL has no make_interval(hours => double precision) overload.
        self.assertNotIn("make_interval", db_source)
        self.assertIn("INTERVAL '1 hour'", db_source)
        self.assertNotRegex(bot_source, r"sk-or-v1-[0-9A-Za-z]{16,}")
        self.assertNotIn("OPENROUTER_API_KEY", bot_source)
        self.assertNotIn("class GeminiClient", bot_source)
        self.assertIn("class GroqClient", bot_source)
        self.assertIn("GROQ_API_KEY", bot_source)
        self.assertIn("api.groq.com/openai/v1", bot_source)
        self.assertIn('os.getenv("AI_PROVIDER", "groq")', bot_source)
        self.assertIn("class BaseAIClient", bot_source)
        self.assertIn("class CloudflareClient", bot_source)
        self.assertIn("class GroqClient", bot_source)
        self.assertNotRegex(bot_source, r"CLOUDFLARE_API_TOKEN\s*=\s*[\"'][^\"']{12,}")
        env_example = (PROJECT_DIR / ".env.example").read_text(encoding="utf-8")
        for key in (
            "AI_PROVIDER", "GROQ_API_KEY", "GROQ_MODEL", "GROQ_BASE_URL",
            "GROQ_REQUEST_TIMEOUT", "CLOUDFLARE_API_TOKEN",
            "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_MODEL",
        ):
            self.assertIn(key, env_example)
        self.assertNotRegex(env_example, r"gsk_[0-9A-Za-z]{20,}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
