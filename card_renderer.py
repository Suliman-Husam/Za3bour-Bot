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
    "assets/IBM_Plex_Sans_Arabic/IBMPlexSansArabic-Regular.ttf",
    "assets/Amiri/Amiri-Regular.ttf",
    "fonts/Cairo-Regular.ttf",
    "fonts/NotoNaskhArabic-Regular.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
_DEFAULT_BOLD_FONT_CANDIDATES = (
    "assets/IBM_Plex_Sans_Arabic/IBMPlexSansArabic-Bold.ttf",
    "assets/IBM_Plex_Sans_Arabic/IBMPlexSansArabic-SemiBold.ttf",
    "assets/Amiri/Amiri-Bold.ttf",
    "fonts/Cairo-Bold.ttf",
    "C:/Windows/Fonts/tahomabd.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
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


# Characters the bundled Arabic font can actually draw. Emoji, mathematical
# "fancy" letters and other unsupported symbols are removed instead of being
# rendered as empty boxes.
_ALLOWED_CARD_TEXT = re.compile(
    r"[^A-Za-z0-9\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF"
    r"\s.,:;!?()\[\]\"'«»—–•@%+\-_/]"
)


def sanitize_card_text(text: str) -> str:
    """Drop characters that would render as tofu, and Discord mentions."""
    value = str(text or "")
    value = re.sub(r"<@!?\d+>", "", value)
    value = _ALLOWED_CARD_TEXT.sub("", value)
    return re.sub(r"\s+", " ", value).strip()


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
    weight: str = "regular"  # regular | bold
    stroke_width: int = 0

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
            weight=str(data.get("weight", "regular")),
            stroke_width=int(data.get("stroke_width", 0)),
        )


@dataclass(frozen=True)
class CardBar:
    name: str
    box: Tuple[float, float, float, float]
    track_color: Optional[str] = "#3A2328"
    fill_color: str = "#E8A45C"
    fill_color_end: Optional[str] = None
    radius: Optional[int] = None

    @staticmethod
    def from_dict(name: str, data: dict) -> "CardBar":
        box = data.get("box") or [0.1, 0.5, 0.9, 0.52]
        track = data.get("track_color", "#3A2328")
        return CardBar(
            name=name,
            box=tuple(float(v) for v in box[:4]),
            track_color=str(track) if track else None,
            fill_color=str(data.get("fill_color", "#E8A45C")),
            fill_color_end=data.get("fill_color_end"),
            radius=data.get("radius"),
        )


@dataclass(frozen=True)
class CardBackdrop:
    box: Tuple[float, float, float, float]
    fill: str = "#1A0D12"
    alpha: int = 140
    radius: Optional[int] = None

    @staticmethod
    def from_dict(data: dict) -> "CardBackdrop":
        box = data.get("box") or [0.1, 0.1, 0.9, 0.2]
        return CardBackdrop(
            box=tuple(float(v) for v in box[:4]),
            fill=str(data.get("fill", "#1A0D12")),
            alpha=int(data.get("alpha", 140)),
            radius=data.get("radius"),
        )


@dataclass
class CardLayout:
    template: str
    fields: Dict[str, CardField] = field(default_factory=dict)
    avatar: Optional[dict] = None
    bars: Dict[str, CardBar] = field(default_factory=dict)
    backdrops: List[CardBackdrop] = field(default_factory=list)

    @staticmethod
    def from_dict(data: dict) -> "CardLayout":
        fields = {
            name: CardField.from_dict(name, value)
            for name, value in (data.get("fields") or {}).items()
            if isinstance(value, dict)
        }
        bars = {
            name: CardBar.from_dict(name, value)
            for name, value in (data.get("bars") or {}).items()
            if isinstance(value, dict)
        }
        backdrops = [
            CardBackdrop.from_dict(value)
            for value in (data.get("backdrops") or [])
            if isinstance(value, dict)
        ]
        return CardLayout(
            template=str(data.get("template", "cards/relationship_card.png")),
            fields=fields,
            avatar=data.get("avatar") if isinstance(data.get("avatar"), dict) else None,
            bars=bars,
            backdrops=backdrops,
        )

    @staticmethod
    def load(path: Path) -> "CardLayout":
        with open(path, "r", encoding="utf-8") as handle:
            return CardLayout.from_dict(json.load(handle))


class CardRenderer:
    """Template filler with auto-fit text and an optional circular avatar."""

    def __init__(self, layout: CardLayout, base_dir: Path,
                 font_path: Optional[str] = None,
                 bold_font_path: Optional[str] = None):
        self.layout = layout
        self.base_dir = Path(base_dir)
        self.font_paths = {
            "regular": self._resolve_font(font_path, _DEFAULT_FONT_CANDIDATES),
            "bold": self._resolve_font(bold_font_path, _DEFAULT_BOLD_FONT_CANDIDATES),
        }
        self.has_raqm = bool(features.check("raqm"))
        self._font_cache: Dict[tuple, ImageFont.FreeTypeFont] = {}
        self._template_cache: Optional[Image.Image] = None

    def _resolve_font(self, explicit: Optional[str], candidates) -> Optional[str]:
        paths = [explicit, os.getenv("CARD_FONT_PATH")] + list(candidates)
        for candidate in paths:
            if not candidate:
                continue
            path = Path(candidate)
            if not path.is_absolute():
                path = self.base_dir / path
            if path.is_file():
                return str(path)
        return None

    def _font(self, size: int, weight: str = "regular") -> ImageFont.ImageFont:
        size = max(8, int(size))
        weight = weight if weight in self.font_paths else "regular"
        key = (size, weight)
        if key in self._font_cache:
            return self._font_cache[key]
        path = self.font_paths.get(weight) or self.font_paths.get("regular")
        if path:
            font = ImageFont.truetype(path, size)
        else:
            font = ImageFont.load_default()
        self._font_cache[key] = font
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
                   font: ImageFont.ImageFont, fill, stroke_width: int = 0) -> None:
        kwargs = {}
        if self.has_raqm and _ARABIC_RANGE.search(text):
            kwargs = {"direction": "rtl", "language": "ar"}
        if stroke_width:
            kwargs["stroke_width"] = int(stroke_width)
            kwargs["stroke_fill"] = (0, 0, 0, 210)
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

    @staticmethod
    def _line_height(font) -> int:
        """Typographic leading (1.28x) instead of the font's full bbox padding."""
        size = getattr(font, "size", None)
        if size:
            return max(1, int(size * 1.28))
        return 20

    def _fit(self, draw: ImageDraw.ImageDraw, text: str,
             field: CardField, width: int, height: int):
        """Largest font size that fits, with ellipsis as the last resort."""
        for size in range(field.size, field.min_size - 1, -2):
            font = self._font(size, field.weight)
            lines = self._wrap(draw, text, font, width)
            if len(lines) > field.max_lines:
                continue
            if self._line_height(font) * len(lines) <= height:
                return font, lines
        font = self._font(field.min_size, field.weight)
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

    def _paste_avatar(self, canvas: Image.Image, avatar_bytes: Optional[bytes],
                      label: str = "") -> None:
        config = self.layout.avatar
        if not config:
            return
        label = sanitize_card_text(label)
        width, height = canvas.size
        box = config.get("box") or [0.05, 0.2, 0.25, 0.5]
        x0, y0, x1, y1 = (
            int(box[0] * width), int(box[1] * height),
            int(box[2] * width), int(box[3] * height),
        )
        size = max(8, min(x1 - x0, y1 - y0))
        avatar = None
        if avatar_bytes:
            try:
                avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            except Exception:
                avatar = None
        if avatar is None:
            if not label or not str(label).strip():
                return
            # Fallback: a dark disc with the member's initial.
            scale = 4
            disc = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
            painter = ImageDraw.Draw(disc)
            painter.ellipse((0, 0, size * scale - 1, size * scale - 1), fill=(40, 20, 28, 255))
            font = self._font(int(size * 0.55), "bold")
            letter = str(label).strip()[:1]
            shaped_letter = self._shape(letter) or letter
            painter.text(
                (size * scale / 2, size * scale / 2), shaped_letter,
                font=font, fill=(242, 217, 160, 255), anchor="mm",
            )
            disc = disc.resize((size, size), Image.LANCZOS)
            canvas.paste(
                disc,
                (x0 + ((x1 - x0) - size) // 2, y0 + ((y1 - y0) - size) // 2),
                disc.split()[3],
            )
            return
        avatar = avatar.resize((size, size), Image.LANCZOS)
        mask = Image.new("L", (size * 4, size * 4), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
        mask = mask.resize((size, size), Image.LANCZOS)
        canvas.paste(avatar, (x0 + ((x1 - x0) - size) // 2, y0 + ((y1 - y0) - size) // 2), mask)

    def render(self, data: Dict[str, str],
               avatar_bytes: Optional[bytes] = None,
               avatar_label: str = "") -> Optional[bytes]:
        """Return PNG bytes, or None when the template/font cannot render."""
        template = self._template()
        if template is None:
            return None
        canvas = template.copy()
        width, height = canvas.size
        if self.layout.backdrops:
            overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            overlay_draw = ImageDraw.Draw(overlay)
            for backdrop in self.layout.backdrops:
                x0, y0, x1, y1 = (
                    int(backdrop.box[0] * width), int(backdrop.box[1] * height),
                    int(backdrop.box[2] * width), int(backdrop.box[3] * height),
                )
                radius = backdrop.radius if backdrop.radius is not None else 12
                overlay_draw.rounded_rectangle(
                    (x0, y0, x1, y1), radius=radius,
                    fill=hex_to_rgb(backdrop.fill, backdrop.alpha),
                )
            canvas = Image.alpha_composite(canvas, overlay)
        draw = ImageDraw.Draw(canvas)
        self._paste_avatar(canvas, avatar_bytes, avatar_label)

        for name, field in self.layout.fields.items():
            value = data.get(name)
            if value is None or str(value).strip() == "":
                continue  # never render placeholder values
            text = sanitize_card_text(str(value))
            if not text:
                continue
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
            line_height = self._line_height(font)
            cursor_y = y0 + max(0, (box_height - line_height * len(lines)) // 2)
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
                self._draw_text(draw, (cursor_x, cursor_y), line, font, hex_to_rgb(field.color), field.stroke_width)
                cursor_y += line_height
                if cursor_y > y1:
                    break

        for name, bar in self.layout.bars.items():
            try:
                ratio = float(data.get(name, 0) or 0)
            except (TypeError, ValueError):
                ratio = 0.0
            ratio = max(0.0, min(1.0, ratio))
            x0, y0, x1, y1 = (
                int(bar.box[0] * width), int(bar.box[1] * height),
                int(bar.box[2] * width), int(bar.box[3] * height),
            )
            if x1 <= x0 or y1 <= y0:
                continue
            radius = bar.radius if bar.radius is not None else max(1, (y1 - y0) // 2)
            if bar.track_color:
                draw.rounded_rectangle(
                    (x0, y0, x1, y1), radius=radius, fill=hex_to_rgb(bar.track_color)
                )
            else:
                # Fill-only mode: erase the template's pre-drawn track/prefill
                # by interpolating the panel gradient between the rows just
                # above and below the bar. The empty remainder then looks
                # exactly like the untouched panel (transparent), with no
                # rectangle, seam or outline left behind. The source is the
                # clean template, never the drawn canvas.
                ry0, ry1 = y0 - 4, y1 + 8
                rx0, rx1 = max(0, x0 - 6), min(width, x1 + 6)
                clean = self._template()
                if clean is not None:
                    clean_rgb = clean.convert("RGBA")
                    top_y = max(0, ry0 - 1)
                    bot_y = min(height - 1, ry1 + 1)
                    span = max(1, bot_y - top_y)
                    patch = Image.new("RGBA", (rx1 - rx0, ry1 - ry0))
                    patch_px = patch.load()
                    for px_x in range(rx0, rx1):
                        top_c = clean_rgb.getpixel((px_x, top_y))
                        bot_c = clean_rgb.getpixel((px_x, bot_y))
                        for py_y in range(ry0, ry1):
                            t = (py_y - top_y) / span
                            patch_px[px_x - rx0, py_y - ry0] = (
                                int(top_c[0] + (bot_c[0] - top_c[0]) * t),
                                int(top_c[1] + (bot_c[1] - top_c[1]) * t),
                                int(top_c[2] + (bot_c[2] - top_c[2]) * t),
                                255,
                            )
                    canvas.paste(patch, (rx0, ry0))
            filled = int((x1 - x0) * ratio)
            if filled > 0:
                fill_width = max(filled, min(radius * 2, x1 - x0))
                start = hex_to_rgb(bar.fill_color)
                end = hex_to_rgb(bar.fill_color_end or bar.fill_color)
                gradient = Image.new("RGBA", (fill_width, y1 - y0), (0, 0, 0, 0))
                gradient_draw = ImageDraw.Draw(gradient)
                for gx in range(fill_width):
                    t = gx / max(1, fill_width - 1)
                    color = (
                        int(start[0] + (end[0] - start[0]) * t),
                        int(start[1] + (end[1] - start[1]) * t),
                        int(start[2] + (end[2] - start[2]) * t),
                        255,
                    )
                    gradient_draw.line((gx, 0, gx, y1 - y0), fill=color)
                mask = Image.new("L", (fill_width, y1 - y0), 0)
                ImageDraw.Draw(mask).rounded_rectangle(
                    (0, 0, fill_width - 1, y1 - y0 - 1), radius=radius, fill=255
                )
                canvas.paste(gradient, (x0, y0), mask)

        output = io.BytesIO()
        canvas.convert("RGB").save(output, format="PNG", optimize=True)
        return output.getvalue()
