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
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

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


# ---------------------------------------------------------------------------
# Fact lifecycle: versions, corrections, conflicts
# ---------------------------------------------------------------------------

FACT_STATUSES: Tuple[str, ...] = (
    "active", "superseded", "disputed", "retracted", "pending_verification",
)
# Facts the member stated themselves outrank AI guesses.
USER_AUTHORED_SOURCES = frozenset({"user", "user_explicit", "user_correction"})


@dataclass(frozen=True)
class FactWritePlan:
    """Pure decision for one fact write, executed by database.py."""

    action: str  # insert | touch | supersede | retract | dispute | ignore
    status: str
    version: int
    archive_current: bool
    importance: float = 0.5


def plan_fact_write(
    current: Optional[dict],
    incoming_value: str,
    incoming_status: str = "active",
    source: str = "ai",
    confidence: float = 0.8,
    importance: float = 0.5,
) -> FactWritePlan:
    """Decide whether to insert, touch, supersede, retract or dispute a fact.

    The current row is never destroyed: superseding archives it in
    user_fact_history first. An AI guess never overwrites what the member
    explicitly said unless it is almost certain.
    """
    value = (incoming_value or "").strip()[:300]
    status = incoming_status if incoming_status in FACT_STATUSES else "active"
    if not current:
        return FactWritePlan("insert", status, 1, False, importance)
    old_value = str(current.get("fact_value", ""))
    old_status = str(current.get("status") or "active")
    old_source = str(current.get("source") or "")
    old_version = int(current.get("version") or 1)

    if status in ("retracted", "disputed") and old_status != status:
        action = "retract" if status == "retracted" else "dispute"
        return FactWritePlan(action, status, old_version + 1, True, importance)
    if normalize_fact_text(old_value) == normalize_fact_text(value) and old_status == status:
        return FactWritePlan("touch", status, old_version, False, importance)
    if old_source in USER_AUTHORED_SOURCES and source == "ai" and confidence < 0.95 and old_status == "active":
        # Keep the member's statement; discard the model's conflicting guess.
        return FactWritePlan("ignore", old_status, old_version, False, importance)
    return FactWritePlan("supersede", status, old_version + 1, True, importance)


_GENERIC_FACT_TOKENS = frozenset({
    "games", "game", "العاب", "ألعاب", "فيلم", "افلام", "أفلام",
    "likes", "يحب", "بتحب", "احب", "أحب",
})

_ARABIC_PUNCT = "،,.!؟?:؛()[]{}«»\"'"


def _words(text: str) -> set:
    """Normalized word set with Arabic/Latin punctuation stripped."""
    words = set()
    for token in normalize_fact_text(text).split():
        cleaned = token.strip(_ARABIC_PUNCT)
        if cleaned:
            words.add(cleaned)
    return words


def remove_fact_items(existing: str, items: Sequence[str]) -> str:
    """Remove the mentioned items from a comma-separated fact value."""
    targets: List[str] = []
    for item in items or ():
        for token in _words(item):
            if len(token) >= 4 and token not in _GENERIC_FACT_TOKENS:
                targets.append(token)
    kept: List[str] = []
    for piece in re.split(r"[,،]", existing or ""):
        text = piece.strip()
        if not text:
            continue
        norm = normalize_fact_text(text)
        if any(target in norm for target in targets):
            continue
        kept.append(text)
    return ", ".join(kept)


_KEY_HINTS: Dict[str, Tuple[str, ...]] = {
    "name": ("اسمي", "اسم", "name"),
    "favorite_games": ("لعبة", "ألعاب", "العاب", "games"),
    "interests": ("اهتمام", "مهتم", "interest"),
    "personal_note": ("معلومة", "ملاحظة", "note"),
    "favorite_movies": ("فيلم", "أفلام", "movie"),
}


def score_fact_match(text: str, fact_key: str, fact_value: str) -> float:
    """How likely is a correction message to be about this fact (0..1)?"""
    hay_tokens = _words(text)
    value_tokens = _words(fact_value)
    key_tokens = _words(fact_key.replace("_", " "))
    if not hay_tokens:
        return 0.0
    value_joined = " ".join(sorted(value_tokens))
    hay_joined = " ".join(sorted(hay_tokens))
    score = 0.0
    if value_tokens and value_joined in hay_joined:
        score = 1.0
    else:
        score = len(hay_tokens & value_tokens) / max(1, len(value_tokens))
        distinctive = {
            token for token in value_tokens
            if len(token) >= 4 and token not in _GENERIC_FACT_TOKENS
        }
        if distinctive & hay_tokens:
            # One specific game/name match is a strong signal on its own.
            score = max(score, 0.6)
    if key_tokens & hay_tokens:
        score += 0.25
    for hint in _KEY_HINTS.get(fact_key, ()):
        if _words(hint) & hay_tokens:
            score += 0.5
            break
    return min(1.0, score)


@dataclass(frozen=True)
class CorrectionIntent:
    is_correction: bool
    kind: str = "update"  # update | retract | dispute
    hint: str = ""
    matched_marker: Optional[str] = None


_CORRECTION_RETRACT_MARKERS: Tuple[str, ...] = (
    "كانت مزحة", "مزحة بس", "مو صحيح", "مش صحيح", "غير صحيح",
    "ما هو صحيح", "ما هي صحيحة", "كذب", "انسي", "انسى", "امسح",
    "احذف", "الغيه", "ألغيه", "بطلت",
)
_CORRECTION_UPDATE_MARKERS: Tuple[str, ...] = (
    "صحح", "صحّح", "تصحيح", "الصحيح", "غلط", "خطأ", "غلطت",
    "لم أعد", "ما عاد", "توقفت", "تغير رأيي", "تغيّر رأيي",
    "اسمي الصحيح", "مش اسمي", "ليس اسمي", "مو هيك", "مش هيك", "بدل", "عدل",
)


def _strip_markers(text: str, markers: Sequence[str]) -> str:
    value = text or ""
    for marker in sorted(markers, key=len, reverse=True):
        value = re.sub(re.escape(marker), " ", value, flags=re.I)
    return " ".join(value.split()).strip(" :،,.!؟?")


def clean_correction_hint(hint: str) -> str:
    """Remove filler/negation left around the real new value."""
    value = (hint or "").strip(" :،,.!؟?")
    for _ in range(2):
        value = re.sub(
            r"^(?:لا|لأ|مش|مو|هذا|هذه|هيك|هاد|يا|بس)[\s،,.:!؟?]*", "", value
        ).strip(" :،,.!؟?")
    value = re.sub(r"^(?:اسمي|اسمى|الاسم)\s+(?:هو\s+)?", "", value).strip()
    value = re.sub(
        r"^(?:لعبتي المفضلة|ألعابي المفضلة|اللعبة المفضلة)\s+(?:هي\s+)?", "", value
    ).strip()
    return value


def detect_correction_request(text: str) -> CorrectionIntent:
    """Detect a natural-language correction without touching any storage."""
    normalized = normalize_fact_text(text)
    if not normalized:
        return CorrectionIntent(False)
    for marker in _CORRECTION_RETRACT_MARKERS:
        if normalize_fact_text(marker) in normalized:
            hint = clean_correction_hint(
                _strip_markers(text, _CORRECTION_RETRACT_MARKERS + _CORRECTION_UPDATE_MARKERS)
            )
            kind = "retract"
            # "مو صحيح، اسمي محمد" is an update, not a retraction.
            if hint and len(normalize_fact_text(hint).split()) >= 1:
                kind = "update"
            return CorrectionIntent(True, kind, hint, marker)
    for marker in _CORRECTION_UPDATE_MARKERS:
        if normalize_fact_text(marker) in normalized:
            hint = clean_correction_hint(
                _strip_markers(text, _CORRECTION_UPDATE_MARKERS + _CORRECTION_RETRACT_MARKERS)
            )
            return CorrectionIntent(True, "update", hint, marker)
    return CorrectionIntent(False)


def looks_like_new_value(hint: str) -> bool:
    """Reject noise left after removing correction markers."""
    normalized = normalize_fact_text(hint)
    if len(normalized) < 2:
        return False
    noise = {
        "هذا", "هيك", "هالشي", "هاي", "هاد", "القديمة", "القديم",
        "الصحيح", "ما حفظته", "عن ي", "شو", "شي", "اسمي", "الاسم",
        "لعبتي", "العابي", "ألعابي",
    }
    return normalized not in noise


# ---------------------------------------------------------------------------
# Episodic salience: decide what deserves to become a remembered event
# ---------------------------------------------------------------------------

EPISODE_SIGNALS: Tuple[str, ...] = (
    "ههه", "ضحك", "😂", "🤣", "موقف", "صار", "تذكر", "تذكّر",
    "وعد", "وعدتك", "اتفقنا", "خلّصت", "خلصت", "فزت", "خسرت",
    "أول مرة", "اول مره", "أخيراً", "أخيرا", "عيد ميلاد", "مبروك",
    "سافر", "رجع", "اشتريت", "جربت", "لعبت معك", "مشترك", "فعالية",
)

EXPLICIT_EPISODE_MARKERS: Tuple[str, ...] = (
    "احفظ هذا الموقف", "احفظ هالموقف", "تذكر هذا الموقف", "تذكّر هذا الموقف",
    "remember this moment", "save this memory",
)


def wants_episode_saved(text: str) -> bool:
    normalized = normalize_fact_text(text)
    return any(normalize_fact_text(marker) in normalized for marker in EXPLICIT_EPISODE_MARKERS)


def episode_salience(texts: Sequence[str], participant_count: int = 1) -> float:
    """0..1 score for 'is this worth remembering later?'.

    Deliberately cheap and deterministic: no AI call is spent on deciding
    whether to spend an AI call.
    """
    joined = " ".join(texts or ()).lower()
    if not joined.strip():
        return 0.0
    score = min(0.35, len(texts or ()) * 0.05)
    score += min(0.25, max(0, participant_count) * 0.10)
    hits = sum(1 for signal in EPISODE_SIGNALS if signal in joined)
    score += min(0.35, hits * 0.07)
    if len(joined) > 400:
        score += 0.10
    if wants_episode_saved(joined):
        score = 1.0
    return round(min(1.0, score), 3)
