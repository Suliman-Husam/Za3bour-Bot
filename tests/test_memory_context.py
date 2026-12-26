#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure tests for fact versioning, corrections and episodic salience."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import memory_core as mc  # noqa: E402
import relationship_core as rc  # noqa: E402


class FactVersioningTests(unittest.TestCase):
    def test_insert_then_supersede(self):
        plan = mc.plan_fact_write(None, "Barbie games", source="user_explicit")
        self.assertEqual((plan.action, plan.version), ("insert", 1))
        current = {
            "fact_value": "Barbie games", "status": "active",
            "version": 1, "source": "user_explicit",
        }
        plan = mc.plan_fact_write(current, "Horror games", source="user_correction")
        self.assertEqual(plan.action, "supersede")
        self.assertEqual(plan.version, 2)
        self.assertTrue(plan.archive_current)

    def test_same_value_touches_without_archive(self):
        current = {"fact_value": "Horror games", "status": "active", "version": 3, "source": "user"}
        plan = mc.plan_fact_write(current, "Horror games", source="user")
        self.assertEqual(plan.action, "touch")
        self.assertEqual(plan.version, 3)
        self.assertFalse(plan.archive_current)

    def test_ai_guess_cannot_overwrite_member_statement(self):
        current = {"fact_value": "أحمد", "status": "active", "version": 1, "source": "user_explicit"}
        plan = mc.plan_fact_write(current, "محمد", source="ai", confidence=0.7)
        self.assertEqual(plan.action, "ignore")
        self.assertEqual(plan.status, "active")
        self.assertEqual(plan.version, 1)

    def test_high_confidence_ai_may_supersede(self):
        current = {"fact_value": "أحمد", "status": "active", "version": 1, "source": "user_explicit"}
        plan = mc.plan_fact_write(current, "أحمد علي", source="ai", confidence=0.99)
        self.assertEqual(plan.action, "supersede")

    def test_retract_and_dispute_archive_current(self):
        current = {"fact_value": "أحمد", "status": "active", "version": 2, "source": "user"}
        retract = mc.plan_fact_write(current, "أحمد", incoming_status="retracted")
        self.assertEqual(retract.action, "retract")
        self.assertTrue(retract.archive_current)
        dispute = mc.plan_fact_write(current, "أحمد", incoming_status="disputed")
        self.assertEqual(dispute.action, "dispute")
        self.assertEqual(dispute.version, 3)


class CorrectionParsingTests(unittest.TestCase):
    def test_correction_kinds(self):
        self.assertEqual(mc.detect_correction_request("كانت مزحة").kind, "retract")
        intent = mc.detect_correction_request("لا، اسمي الصحيح محمد")
        self.assertTrue(intent.is_correction)
        self.assertEqual(intent.hint, "محمد")
        self.assertFalse(mc.detect_correction_request("شو أخبار اللعبة؟").is_correction)

    def test_remove_fact_items(self):
        self.assertEqual(
            mc.remove_fact_items("Barbie games, Horror games", ["توقفت عن ألعاب Barbie"]),
            "Horror games",
        )
        self.assertEqual(mc.remove_fact_items("Barbie games", ["ما بحبها"]), "Barbie games")

    def test_episode_salience_ranks_lively_windows_higher(self):
        quiet = mc.episode_salience(["مرحبا", "كيفك"], 1)
        lively = mc.episode_salience(
            ["هههه صار موقف طريف", "😂 والله موقف غريب", "فزت أخيراً"], 3
        )
        self.assertGreater(lively, quiet)
        self.assertEqual(mc.episode_salience(["احفظ هذا الموقف"], 1), 1.0)


class RelationshipCoreTests(unittest.TestCase):
    def test_labels_change_with_familiarity(self):
        self.assertEqual(rc.relationship_label({"familiarity": 0.05}), "عضو جديد")
        self.assertEqual(rc.relationship_label({"familiarity": 0.35}), "منعرف بعض من فترة")
        self.assertEqual(rc.relationship_label({"familiarity": 0.8}), "صاحب قديم")

    def test_events_are_bounded_and_do_not_mutate_input(self):
        state = {"familiarity": 0.99, "trust": 0.5, "affection": 0.5}
        updated = rc.apply_event(state, "praise")
        self.assertLessEqual(updated["familiarity"], 1.0)
        self.assertEqual(state["familiarity"], 0.99)

    def test_update_window_prevents_per_message_changes(self):
        now = datetime.now(timezone.utc)
        self.assertTrue(rc.should_update(None, now))
        self.assertFalse(rc.should_update(now, now))
        self.assertTrue(rc.should_update(now - timedelta(minutes=11), now))

    def test_context_respects_boundaries_and_hides_numbers(self):
        state = {
            "familiarity": 0.8, "trust": 0.7, "affection": 0.6,
            "boundaries": ["ما تحكي عن السياسة"],
        }
        text = rc.build_relationship_context(state)
        self.assertIn("ما تحكي عن السياسة", text)
        self.assertNotIn("0.8", text)
        self.assertNotIn("0.7", text)
        self.assertNotIn("0.6", text)


    def test_level_needs_more_than_message_count(self):
        low = rc.relationship_level({"familiarity": 0.1}, introductions=500, episodes=0, days_known=0)
        high = rc.relationship_level({"familiarity": 0.9}, introductions=10, episodes=10, days_known=90)
        self.assertLess(low["score"], high["score"])
        self.assertGreaterEqual(low["level"], 1)
        self.assertLessEqual(high["progress"], 1.0)
        self.assertEqual(low["name"], rc.LEVEL_NAMES[low["index"]])

    def test_relative_time(self):
        now = datetime.now(timezone.utc)
        self.assertEqual(rc.relative_time(now, now), "الآن")
        self.assertEqual(rc.relative_time(now - timedelta(minutes=5), now), "قبل 5 دقيقة")
        self.assertEqual(rc.relative_time(now - timedelta(hours=2), now), "قبل 2 ساعة")
        self.assertEqual(rc.relative_time(now - timedelta(days=1), now), "أمس")
        self.assertEqual(rc.relative_time(now - timedelta(days=3), now), "قبل 3 أيام")
        self.assertEqual(rc.relative_time(None, now), "غير معروف")


if __name__ == "__main__":
    unittest.main()
