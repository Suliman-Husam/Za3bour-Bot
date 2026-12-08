#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure tests for fact versioning, corrections and episodic salience."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import memory_core as mc  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
