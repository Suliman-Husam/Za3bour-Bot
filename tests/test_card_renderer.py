#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for card_renderer: template filling, auto-fit, fallbacks."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import card_renderer as cr  # noqa: E402


def make_template(path: Path, size=(800, 450)) -> None:
    image = Image.new("RGBA", size, (40, 20, 25, 255))
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 380, 60), outline=(200, 170, 100, 255), width=2)
    draw.rectangle((420, 80, 760, 200), outline=(200, 170, 100, 255), width=2)
    draw.ellipse((40, 220, 180, 360), outline=(200, 170, 100, 255), width=2)
    image.save(path)


def make_layout(template_path: Path) -> cr.CardLayout:
    return cr.CardLayout.from_dict({
        "template": str(template_path),
        "avatar": {"box": [0.05, 0.49, 0.225, 0.80], "shape": "circle"},
        "fields": {
            "header": {"box": [0.03, 0.05, 0.47, 0.13], "size": 28, "align": "left"},
            "name": {"box": [0.05, 0.52, 0.30, 0.60], "size": 30, "align": "center"},
            "memory": {"box": [0.53, 0.20, 0.95, 0.45], "size": 20, "max_lines": 4},
            "missing": {"box": [0.53, 0.50, 0.95, 0.60], "size": 18},
        },
    })


class CardRendererTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.template = self.base / "template.png"
        make_template(self.template)
        self.renderer = cr.CardRenderer(make_layout(self.template), self.base)

    def tearDown(self):
        self.temp.cleanup()

    def test_renders_png_with_template_dimensions(self):
        data = {
            "header": "ZA3BOUR AI // RELATIONSHIP CARD",
            "name": "Alex Mercer",
            "memory": "We spent hours discussing retro RPG lore and AI technology.",
        }
        output = self.renderer.render(data)
        self.assertIsNotNone(output)
        image = Image.open(io.BytesIO(output))
        self.assertEqual(image.size, (800, 450))
        self.assertEqual(image.format, "PNG")

    def test_long_text_is_truncated_not_crashing(self):
        output = self.renderer.render({"memory": "word " * 500})
        self.assertIsNotNone(output)
        Image.open(io.BytesIO(output)).verify()

    def test_missing_template_returns_none(self):
        layout = make_layout(self.base / "does_not_exist.png")
        renderer = cr.CardRenderer(layout, self.base)
        self.assertIsNone(renderer.render({"header": "x"}))

    def test_missing_field_is_skipped_without_placeholders(self):
        output = self.renderer.render({"header": "only header"})
        self.assertIsNotNone(output)

    def test_avatar_is_pasted_without_crash(self):
        avatar = Image.new("RGB", (128, 128), (200, 50, 50))
        buffer = io.BytesIO()
        avatar.save(buffer, format="PNG")
        output = self.renderer.render({"name": "With Avatar"}, buffer.getvalue())
        self.assertIsNotNone(output)

    def test_avatar_falls_back_to_an_initial(self):
        output = self.renderer.render({"name": "Sulim"}, avatar_label="S")
        self.assertIsNotNone(output)
        arabic = self.renderer.render({"name": "سليمان"}, avatar_label="س")
        if self.renderer.can_shape_arabic():
            self.assertIsNotNone(arabic)

    def test_arabic_is_shaped_or_honestly_falls_back(self):
        data = {"name": "زعبور", "memory": "صار موقف طريف اليوم"}
        output = self.renderer.render(data)
        if self.renderer.can_shape_arabic():
            self.assertIsNotNone(output)
        else:
            self.assertIsNone(output)

    def test_layout_loads_from_json(self):
        path = self.base / "layout.json"
        path.write_text(json.dumps({
            "template": "template.png",
            "fields": {"header": {"box": [0.1, 0.1, 0.9, 0.2], "size": 20}},
        }), encoding="utf-8")
        layout = cr.CardLayout.load(path)
        self.assertIn("header", layout.fields)
        self.assertEqual(layout.fields["header"].size, 20)

    def test_sanitize_removes_unsupported_glyphs(self):
        self.assertEqual(cr.sanitize_card_text("𝕊𝕦𝕝𝕚 🎮 سليمان"), "سليمان")
        self.assertEqual(cr.sanitize_card_text("<@123> مرحبا"), "مرحبا")
        self.assertEqual(cr.sanitize_card_text("CS2 • GTA 6"), "CS2 • GTA 6")

    def test_progress_bar_fill_respects_ratio(self):
        layout = cr.CardLayout.from_dict({
            "template": str(self.template),
            "bars": {
                "relationship_progress": {
                    "box": [0.1, 0.6, 0.9, 0.7],
                    "track_color": "#101010",
                    "fill_color": "#FF0000",
                    "fill_color_end": "#FF0000",
                }
            },
            "fields": {},
        })
        renderer = cr.CardRenderer(layout, self.base)
        empty = Image.open(io.BytesIO(renderer.render({"relationship_progress": 0.0})))
        full = Image.open(io.BytesIO(renderer.render({"relationship_progress": 1.0})))
        # Middle of the track (y=0.65): dark when empty, red when full.
        self.assertEqual(empty.getpixel((400, int(450 * 0.65))), (16, 16, 16))
        self.assertEqual(full.getpixel((400, int(450 * 0.65))), (255, 0, 0))

    def test_fill_only_bar_leaves_no_track_or_prefill(self):
        layout = cr.CardLayout.from_dict({
            "template": str(self.template),
            "bars": {
                "relationship_progress": {
                    "box": [0.1, 0.6, 0.9, 0.7],
                    "track_color": None,
                    "fill_color": "#FF0000",
                    "fill_color_end": "#FF0000",
                }
            },
            "fields": {},
        })
        renderer = cr.CardRenderer(layout, self.base)
        rendered = Image.open(io.BytesIO(renderer.render({"relationship_progress": 0.25})))
        # Beyond the fill tip the panel background (40,20,25) must show.
        self.assertEqual(rendered.getpixel((600, int(450 * 0.65))), (40, 20, 25))
        # Inside the fill the red gradient is drawn.
        self.assertEqual(rendered.getpixel((150, int(450 * 0.65))), (255, 0, 0))


if __name__ == "__main__":
    unittest.main()
