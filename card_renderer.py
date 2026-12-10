#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fill a pre-designed card template with text and an avatar.

The template is the only base image: this module never composes a new design.
Coordinates live in a JSON layout with normalized boxes (0..1), so the same
layout works at any resolution. No file is written to disk: output is PNG
bytes in memory.
"""

from __future__ import annotations

import io
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, features

_ARABIC_RANGE = re.compile(r"[\u0600-\u06ff]")
_DEFAULT_FONT_CANDIDATES = (
    "fonts/Cairo-Regular.ttf",
    "fonts/NotoNaskhArabic-Regular.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def hex_to_rgb(value: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    raw = (value or "#FFFFFF").lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    try:
        r, g, b = int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    except (ValueError, IndexError):
        r, g, b = 255, 255, 255
    return (r, g, b, alpha)


@dataclass(frozen=True)
class CardField:
    name: str
    box: Tuple[float, float, float, float]
    size: int = 32
    min_size: int = 12
    color: str = "#FFFFFF"
    align: str = "right"  # right | center | left
    max_lines: int = 2
    uppercase: bool = False
    shadow: bool = True

    @staticmethod
    def from_dict(name: str, data: dict) -> "CardField":
        box = data.get("box") or [0.05, 0.05, 0.95, 0.10]
        return CardField(
            name=name,
            box=tuple(float(v) for v in box[:4]),
            size=int(data.get("size", 32)),
            min_size=int(data.get("min_size", 12)),
            color=str(data.get("color", "#FFFFFF")),
            align=str(data.get("align", "right")),
            max_lines=int(data.get("max_lines", 2)),
            uppercase=bool(data.get("uppercase", False)),
            shadow=bool(data.get("shadow", True)),
        )


@dataclass
class CardLayout:
    template: str
    fields: Dict[str, CardField] = field(default_factory=dict)
    avatar: Optional[dict] = None

    @staticmethod
    def from_dict(data: dict) -> "CardLayout":
        fields = {
            name: CardField.from_dict(name, value)
            for name, value in (data.get("fields") or {}).items()
            if isinstance(value, dict)
        }
        return CardLayout(
            template=str(data.get("template", "cards/relationship_card.png")),
            fields=fields,
            avatar=data.get("avatar") if isinstance(data.get("avatar"), dict) else None,
        )

    @staticmethod
    def load(path: Path) -> "CardLayout":
        with open(path, "r", encoding="utf-8") as handle:
            return CardLayout.from_dict(json.load(handle))


class CardRenderer:
    """Template filler with auto-fit text and an optional circular avatar."""

    def __init__(self, layout: CardLayout, base_dir: Path,
                 font_path: Optional[str] = None):
        self.layout = layout
        self.base_dir = Path(base_dir)
        self.font_path = self._resolve_font(font_path)
        self.has_raqm = bool(features.check("raqm"))
        self._font_cache: Dict[int, ImageFont.FreeTypeFont] = {}
        self._template_cache: Optional[Image.Image] = None

    def _resolve_font(self, explicit: Optional[str]) -> Optional[str]:
        candidates = [explicit, os.getenv("CARD_FONT_PATH")] + list(_DEFAULT_FONT_CANDIDATES)
        for candidate in candidates:
            if not candidate:
                continue
            path = Path(candidate)
            if not path.is_absolute():
                path = self.base_dir / path
            if path.is_file():
                return str(path)
        return None

    def _font(self, size: int) -> ImageFont.ImageFont:
        size = max(8, int(size))
        if size in self._font_cache:
            return self._font_cache[size]
        if self.font_path:
            font = ImageFont.truetype(self.font_path, size)
        else:
            font = ImageFont.load_default()
        self._font_cache[size] = font
        return font

    def can_shape_arabic(self) -> bool:
        if self.has_raqm:
            return True
        try:
            import arabic_reshaper  # noqa: F401
            from bidi.algorithm import get_display  # noqa: F401
            return True
        except Exception:
            return False

    def _shape(self, text: str) -> Optional[str]:
        """Return drawable text, or None when Arabic cannot be shaped safely."""
        if not text:
            return text
        if not _ARABIC_RANGE.search(text):
            return text
        if self.has_raqm:
            return text  # Pillow shapes it when direction/lang are passed
        try:
            import arabic_reshaper
            from bidi.algorithm import get_display
        except Exception:
            return None
        return get_display(arabic_reshaper.reshape(text))

    def _draw_text(self, draw: ImageDraw.ImageDraw, xy: Tuple[int, int], text: str,
                   font: ImageFont.ImageFont, fill) -> None:
        kwargs = {}
        if self.has_raqm and _ARABIC_RANGE.search(text):
            kwargs = {"direction": "rtl", "language": "ar"}
        draw.text(xy, text, font=font, fill=fill, **kwargs)

    def _wrap(self, draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> List[str]:
        words = str(text).split()
        if not words:
            return []
        lines: List[str] = []
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            width = draw.textbbox((0, 0), candidate, font=font)[2]
            if width <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
        return lines

    def _fit(self, draw: ImageDraw.ImageDraw, text: str,
             field: CardField, width: int, height: int):
        """Largest font size that fits, with ellipsis as the last resort."""
        for size in range(field.size, field.min_size - 1, -2):
            font = self._font(size)
            lines = self._wrap(draw, text, font, width)
            if len(lines) > field.max_lines:
                continue
            heights = [draw.textbbox((0, 0), line, font=font)[3] for line in lines]
            if sum(heights) + 4 * max(0, len(lines) - 1) <= height:
                return font, lines
        font = self._font(field.min_size)
        lines = self._wrap(draw, text, font, width)[: field.max_lines]
        if lines:
            last = lines[-1]
            while last and draw.textbbox((0, 0), last + "…", font=font)[2] > width:
                last = last[:-1]
            lines[-1] = (last + "…") if last else "…"
        return font, lines

    def _template(self) -> Optional[Image.Image]:
        if self._template_cache is not None:
            return self._template_cache
        path = Path(self.layout.template)
        if not path.is_absolute():
            path = self.base_dir / path
        if not path.is_file():
            return None
        try:
            image = Image.open(path).convert("RGBA")
        except Exception:
            return None
        self._template_cache = image
        return image

    def _paste_avatar(self, canvas: Image.Image, avatar_bytes: Optional[bytes]) -> None:
        config = self.layout.avatar
        if not config or not avatar_bytes:
            return
        width, height = canvas.size
        box = config.get("box") or [0.05, 0.2, 0.25, 0.5]
        x0, y0, x1, y1 = (
            int(box[0] * width), int(box[1] * height),
            int(box[2] * width), int(box[3] * height),
        )
        size = max(8, min(x1 - x0, y1 - y0))
        try:
            avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
        except Exception:
            return
        avatar = avatar.resize((size, size), Image.LANCZOS)
        mask = Image.new("L", (size * 4, size * 4), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
        mask = mask.resize((size, size), Image.LANCZOS)
        canvas.paste(avatar, (x0 + ((x1 - x0) - size) // 2, y0 + ((y1 - y0) - size) // 2), mask)

    def render(self, data: Dict[str, str],
               avatar_bytes: Optional[bytes] = None) -> Optional[bytes]:
        """Return PNG bytes, or None when the template/font cannot render."""
        template = self._template()
        if template is None:
            return None
        canvas = template.copy()
        draw = ImageDraw.Draw(canvas)
        width, height = canvas.size
        self._paste_avatar(canvas, avatar_bytes)

        for name, field in self.layout.fields.items():
            value = data.get(name)
            if value is None or str(value).strip() == "":
                continue  # never render placeholder values
            text = str(value).strip()
            if field.uppercase:
                text = text.upper()
            shaped = self._shape(text)
            if shaped is None:
                return None  # Arabic cannot be shaped safely: caller falls back
            x0, y0, x1, y1 = (
                int(field.box[0] * width), int(field.box[1] * height),
                int(field.box[2] * width), int(field.box[3] * height),
            )
            box_width, box_height = max(1, x1 - x0), max(1, y1 - y0)
            font, lines = self._fit(draw, shaped, field, box_width, box_height)
            line_height = draw.textbbox((0, 0), "أجر", font=font)[3] + 4
            cursor_y = y0
            for line in lines:
                line_width = draw.textbbox((0, 0), line, font=font)[2]
                if field.align == "right":
                    cursor_x = x1 - line_width
                elif field.align == "center":
                    cursor_x = x0 + (box_width - line_width) // 2
                else:
                    cursor_x = x0
                if field.shadow:
                    self._draw_text(draw, (cursor_x + 2, cursor_y + 2), line, font, (0, 0, 0, 170))
                self._draw_text(draw, (cursor_x, cursor_y), line, font, hex_to_rgb(field.color))
                cursor_y += line_height
                if cursor_y > y1:
                    break

        output = io.BytesIO()
        canvas.convert("RGB").save(output, format="PNG", optimize=True)
        return output.getvalue()
