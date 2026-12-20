#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the lifestyle catalogs, routine helpers and mood panel."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import activity_core as ac  # noqa: E402
import lifestyle_catalog as catalog  # noqa: E402


class CatalogTests(unittest.TestCase):
    def test_exact_counts_and_uniqueness(self):
        self.assertEqual(len(catalog.GAMES), 100)
        self.assertEqual(len(catalog.MOVIES), 100)
        self.assertEqual(len(catalog.SHOWS), 200)
        for entries in (catalog.GAMES, catalog.MOVIES, catalog.SHOWS):
            self.assertEqual(catalog.unique_titles(entries), [])
            self.assertTrue(all(entry["id"] and entry["title"] for entry in entries))
            self.assertEqual(len({entry["id"] for entry in entries}), len(entries))

    def test_games_cover_story_and_competitive(self):
        categories = {game["category"] for game in catalog.GAMES}
        self.assertEqual(categories, {"story", "competitive"})
        self.assertGreater(sum(1 for g in catalog.GAMES if g["category"] == "story"), 0)
        self.assertGreater(sum(1 for g in catalog.GAMES if g["category"] == "competitive"), 0)
        self.assertTrue(all(game["genre"] for game in catalog.GAMES))


class MoodPanelTests(unittest.TestCase):
    def test_exactly_three_panel_shapes(self):
        playing = ac.mood_panel_content("happy", "gaming", "Red Dead Redemption 2")
        self.assertEqual(playing["title"], "🎮 Now Playing")
        self.assertIn("Red Dead Redemption 2", playing["description"])
        watching = ac.mood_panel_content("normal", "netflix", None, "Breaking Bad", "show")
        self.assertEqual(watching["title"], "🎬 Now Watching")
        self.assertIn("Breaking Bad", watching["description"])
        mood_only = ac.mood_panel_content("tired", None)
        self.assertIn("Tired", mood_only["title"])
        for panel in (playing, watching, mood_only):
            self.assertEqual(set(panel), {"title", "description", "image_key"})
            self.assertNotIn("confidence", panel["description"].lower())

    def test_presence_reflects_the_real_state(self):
        self.assertEqual(
            ac.presence_for_state("gaming", "Elden Ring", "normal"),
            {"kind": "playing", "name": "Elden Ring"},
        )
        self.assertEqual(
            ac.presence_for_state("netflix", "Breaking Bad", "normal", "show")["kind"],
            "watching",
        )
        self.assertEqual(ac.presence_for_state("rest", None, "tired")["name"], "Sleeping")
        self.assertEqual(ac.presence_for_state("rest", None, "sick")["name"], "Sick")
        self.assertEqual(ac.presence_for_state(None, None, "normal")["name"], "Relaxing")

    def test_daily_periods_and_rest_names(self):
        self.assertEqual(ac.lifestyle_period(8), "morning")
        self.assertEqual(ac.lifestyle_period(13), "afternoon")
        self.assertEqual(ac.lifestyle_period(18), "evening")
        self.assertEqual(ac.lifestyle_period(22), "night")
        self.assertEqual(ac.lifestyle_period(2), "late_night")
        self.assertEqual(ac.rest_activity_for("morning")[0], "Having Coffee")
        self.assertEqual(ac.rest_activity_for("late_night")[0], "Sleeping")

    def test_display_activity_distinguishes_show_and_movie(self):
        self.assertIn("Show", ac.display_activity("netflix", None, "Breaking Bad", "show"))
        self.assertIn("Movie", ac.display_activity("netflix", None, "Interstellar", "movie"))


if __name__ == "__main__":
    unittest.main()
