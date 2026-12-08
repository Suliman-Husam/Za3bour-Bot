#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for context_core: budgeting, ranking, dedupe, metrics and cache."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import context_core as cc  # noqa: E402


class ContextCompilerTests(unittest.TestCase):
    def test_estimate_tokens_is_conservative_and_nonzero(self):
        self.assertEqual(cc.estimate_tokens(""), 0)
        self.assertGreaterEqual(cc.estimate_tokens("مرحبا"), 1)
        self.assertGreater(cc.estimate_tokens("a" * 300), cc.estimate_tokens("a" * 30))

    def test_protected_rules_survive_a_tiny_budget(self):
        compiler = cc.ContextCompiler(
            budget=cc.ContextBudget(context_window=200, reserved_output=50, safety_margin=0)
        )
        compiler.add(cc.ContextSection("rules", "R" * 90, protected=True, priority=100))
        compiler.add(cc.ContextSection("memory", "M" * 900, priority=99))
        compiled = compiler.compile()
        self.assertIn("rules", compiled.kept)
        self.assertIn("memory", compiled.dropped)
        self.assertEqual(compiled.metrics.truncations, 1)

    def test_duplicate_content_is_stored_once(self):
        compiler = cc.ContextCompiler()
        self.assertTrue(compiler.add(cc.ContextSection("a", "same text", priority=10)))
        self.assertFalse(compiler.add(cc.ContextSection("b", "same text", priority=20)))
        compiled = compiler.compile()
        self.assertEqual(compiled.kept, ["b"])
        self.assertEqual(compiled.text.count("same text"), 1)

    def test_relevant_section_wins_over_unrelated_one(self):
        compiler = cc.ContextCompiler(
            budget=cc.ContextBudget(context_window=150, reserved_output=0, safety_margin=0)
        )
        compiler.add(cc.ContextSection("unrelated", "U" * 300, priority=50, relevance=0.1))
        compiler.add(cc.ContextSection("relevant", "K" * 300, priority=50, relevance=1.0))
        compiled = compiler.compile()
        self.assertIn("relevant", compiled.kept)
        self.assertIn("unrelated", compiled.dropped)

    def test_metrics_never_contain_section_content(self):
        compiler = cc.ContextCompiler()
        compiler.add(cc.ContextSection("secret", "كلمة سر خاصة جدا", kind="facts"))
        compiled = compiler.compile()
        line = compiled.metrics.log_line()
        self.assertNotIn("كلمة سر خاصة جدا", line)
        self.assertIn("context_tokens=", line)
        self.assertEqual(compiled.metrics.sections_total, 1)

    def test_trim_keeps_system_and_newest_history(self):
        messages = [{"role": "system", "content": "S" * 30}]
        for index in range(10):
            messages.append({"role": "user", "content": f"message-{index}-" + "x" * 30})
        trimmed = cc.trim_messages_to_budget(messages, max_tokens=80)
        self.assertEqual(trimmed[0], messages[0])
        self.assertLess(len(trimmed), len(messages))
        self.assertEqual(trimmed[-1], messages[-1])


class ContextCacheTests(unittest.TestCase):
    def test_scope_prefix_invalidation(self):
        cache = cc.ContextCache(ttl_seconds=60)
        cache.set(("facts", 1, 2), "private-a")
        cache.set(("facts", 1, 3), "private-b")
        cache.set(("server", 1), "server")
        cache.invalidate(("facts", 1, 2))
        self.assertIsNone(cache.get(("facts", 1, 2)))
        self.assertEqual(cache.get(("facts", 1, 3)), "private-b")
        self.assertEqual(cache.get(("server", 1)), "server")

    def test_entries_expire(self):
        cache = cc.ContextCache(ttl_seconds=10)
        with mock.patch.object(cc.time, "monotonic", return_value=100.0):
            cache.set(("k",), "v")
            self.assertEqual(cache.get(("k",)), "v")
        with mock.patch.object(cc.time, "monotonic", return_value=111.0):
            self.assertIsNone(cache.get(("k",)))


if __name__ == "__main__":
    unittest.main()
