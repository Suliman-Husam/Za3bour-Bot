#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pure memory helpers for Za3bour.

No Discord, database or network imports on purpose: these helpers are used by
bot.py and by the regression tests. Keeping them dependency-free makes the
"Lara" memory scenario testable without a running server.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Save intent detection
# ---------------------------------------------------------------------------

SAVE_MARKERS: Tuple[str, ...] = (
    "احفظ", "احفظي", "احفظ هالشي", "احفظلي", "احفظها", "احفظه",
    "تذكر", "تذكّر", "تذكر هالشي", "تذكّر هالشي", "تذكرلي",
    "سجل", "سجّل", "سجل هالشي", "دوّن", "دون",
    "اعرف هالشي عني", "خلّي عندك", "خلي عندك", "احتفظ",
    "remember this", "save this", "keep this in mind",
)

SHARE_MARKERS: Tuple[str, ...] = (
    "إذا حدا سألك", "اذا حدا سألك", "لو حدا سألك", "إذا سألك", "اذا سألك",
    "من سألك", "إللي بيسأل", "اللي بيسأل", "قد ما حدا يسأل",
    "if anyone asks", "when someone asks", "tell anyone who asks",
)

PRIVATE_MARKERS: Tuple[str, ...] = (
    "بس لا تحكي لحدا", "بس ما تقول لحدا", "لا تخبر أحد", "ما تخبر أحد",
    "between us", "don't tell anyone", "keeping this private",
)


@dataclass(frozen=True)
class SaveIntent:
    wants_save: bool
    share_scope: str = "private"  # private | on_ask | public
    matched_marker: Optional[str] = None
    matched_share_marker: Optional[str] = None


def detect_save_request(text: str) -> SaveIntent:
    """Detect whether the user explicitly asks Za3bour to remember something."""
    if not text:
        return SaveIntent(False)
    normalized = normalize_fact_text(text)
    matched = next((m for m in SAVE_MARKERS if normalize_fact_text(m) in normalized), None)
    if matched is None:
        return SaveIntent(False)
    share_marker = next(
        (m for m in SHARE_MARKERS if normalize_fact_text(m) in normalized), None
    )
    private_marker = next(
        (m for m in PRIVATE_MARKERS if normalize_fact_text(m) in normalized), None
    )
    if private_marker is not None:
        scope = "private"
    elif share_marker is not None:
        scope = "on_ask"
    else:
        scope = "private"
    return SaveIntent(True, scope, matched, share_marker)


# ---------------------------------------------------------------------------
# Normalisation / extraction
# ---------------------------------------------------------------------------

_ARABIC_NORMALISATIONS = {
    "أ": "ا", "إ": "ا", "آ": "ا", "ء": "", "ة": "ه", "ى": "ي",
    "ؤ": "و", "ئ": "ي",
}


def normalize_fact_text(text: str) -> str:
    """Stable, lossy-but-safe normalisation used for keys and comparisons."""
    if not text:
        return ""
    value = unicodedata.normalize("NFKC", str(text)).lower()
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = "".join(_ARABIC_NORMALISATIONS.get(c, c) for c in value)
    value = re.sub(r"<@!?\d+>", " ", value)
    value = re.sub(r"https?://\S+", " ", value)
    value = re.sub(r"[^\w\u0600-\u06ff]+", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()


def normalize_fact_key(key: str) -> str:
    return normalize_fact_text(key)[:60]


# (compiled pattern, fact key, canonical stored value)
_PREFERENCE_RULES: Tuple[Tuple[re.Pattern, str, str], ...] = (
    (re.compile(r"barbie|باربي|باربى", re.I), "favorite_games", "Barbie games"),
    (re.compile(r"رعب|مرعب|horror|scary", re.I), "favorite_games", "Horror games"),
    (re.compile(r"سينما|افلام|افلم|cinema|movies", re.I), "interests", "Cinema"),
    (re.compile(r"قراءة|كتب|books|reading", re.I), "interests", "Reading"),
    (re.compile(r"موسيقى|اغاني|music", re.I), "interests", "Music"),
    (re.compile(r"برمجة|تطوير|programming|coding", re.I), "interests", "Programming"),
    (re.compile(r"رياضة|كرة قدم|sports|football", re.I), "interests", "Sports"),
)


def extract_explicit_preferences(
    text: str,
    known_games: Optional[Iterable[str]] = None,
    known_interests: Optional[Iterable[str]] = None,
) -> List[Tuple[str, str]]:
    """Extract personal preferences from a statement such as the Lara example.

    Returns de-duplicated (fact_key, canonical_value) pairs. Explicit rules are
    deterministic so the memory regression cannot depend on a model answer;
    known game names add extra matches on top of them.
    """
    if not text:
        return []
    lowered = str(text).lower()
    results: List[Tuple[str, str]] = []

    for pattern, key, value in _PREFERENCE_RULES:
        if pattern.search(lowered) and (key, value) not in results:
            results.append((key, value))

    for game in known_games or ():
        name = str(game).strip()
        if len(name) >= 3 and re.search(rf"(?<!\w){re.escape(name.lower())}(?!\w)", lowered):
            pair = ("favorite_games", name)
            if pair not in results:
                results.append(pair)

    for interest in known_interests or ():
        name = str(interest).strip()
        if len(name) >= 3 and name.lower() in lowered:
            pair = ("interests", name)
            if pair not in results:
                results.append(pair)

    return results[:12]


def merge_fact_values(existing: Optional[str], incoming: str, max_items: int = 10) -> str:
    """Merge a comma-separated fact value without losing previously stored data."""
    parts: List[str] = []
    for source in (existing or "", incoming or ""):
        for piece in re.split(r"[,،]", source):
            piece = piece.strip()
            if not piece:
                continue
            marker = normalize_fact_text(piece)
            if not marker or marker in {normalize_fact_text(p) for p in parts}:
                continue
            parts.append(piece)
    return ", ".join(parts[:max_items])


def texts_similar(first: str, second: str, threshold: float = 0.82) -> bool:
    a, b = normalize_fact_text(first), normalize_fact_text(second)
    if not a or not b:
        return False
    if a == b:
        return True
    return SequenceMatcher(None, a, b).ratio() >= threshold


def extract_mentioned_user_id(text: str, exclude_ids: Sequence[int] = ()) -> Optional[int]:
    """Return the first explicit Discord mention that is not in exclude_ids."""
    excluded = {int(x) for x in exclude_ids}
    for match in re.finditer(r"<@!?(\d+)>", text or ""):
        try:
            user_id = int(match.group(1))
        except (TypeError, ValueError):
            continue
        if user_id not in excluded:
            return user_id
    return None


_NAME_QUESTION_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(r"(?:شو|ماذا|ما|شنو|كيف|وين|متى)\s+[^؟?\n]{0,40}\b([^\s؟?]+)\b", re.I),
    re.compile(r"\b(?:منو|من هو|من هي|مين|تعرف|بتعرف)\s+([^\s؟?]+)", re.I),
)


def extract_question_name(text: str) -> Optional[str]:
    """Best-effort name candidate from a question about another member."""
    if not text:
        return None
    for pattern in _NAME_QUESTION_PATTERNS:
        match = pattern.search(text)
        if match:
            candidate = match.group(1).strip(".,!؟?@")
            if len(candidate) > 1 and candidate.isdigit() is False:
                return candidate
    return None


def looks_like_secret(text: str) -> bool:
    lowered = (text or "").lower()
    markers = (
        "api_key", "apikey", "api key", "token", "bearer ", "password",
        "secret", "authorization:", "private key", "-----begin", "ssh-rsa",
        "sk-", "xoxb-", "ghp_",
    )
    if any(marker in lowered for marker in markers):
        return True
    return bool(re.search(r"\b(?:\d[ -]?){13,19}\b", text or ""))
