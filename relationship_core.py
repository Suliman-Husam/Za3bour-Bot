#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure relationship helpers for Za3bour.

The relationship state is internal: it shapes tone only. It never grants
permissions and its numbers are never shown to members.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional

BASELINE: Dict[str, float] = {"familiarity": 0.10, "trust": 0.30, "affection": 0.30}

# Small, bounded changes. One message must never swing a relationship.
EVENT_DELTAS: Dict[str, Dict[str, float]] = {
    "chat":       {"familiarity": 0.010, "trust": 0.002, "affection": 0.002},
    "episode":    {"familiarity": 0.020, "trust": 0.005, "affection": 0.010},
    "correction": {"familiarity": 0.008, "trust": 0.004, "affection": 0.000},
    "praise":     {"familiarity": 0.005, "trust": 0.010, "affection": 0.030},
    "boundary":   {"familiarity": 0.000, "trust": 0.000, "affection": 0.000},
}

# Trust and affection cool down slowly; familiarity is earned history.
DECAY_PER_DAY: Dict[str, float] = {
    "familiarity": 0.0, "trust": 0.010, "affection": 0.015,
}

MIN_UPDATE_SECONDS = 600
METRIC_KEYS = ("familiarity", "trust", "affection")


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _as_datetime(value) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except Exception:
            return None
    return None


def should_update(last_interaction_at, now: Optional[datetime] = None,
                  min_seconds: int = MIN_UPDATE_SECONDS) -> bool:
    """Relationship values change at most once per window, not per message."""
    last = _as_datetime(last_interaction_at)
    if last is None:
        return True
    current = now or datetime.now(timezone.utc)
    return (current - last).total_seconds() >= max(0, int(min_seconds))


def apply_decay(state: Dict, now: Optional[datetime] = None) -> Dict:
    """Pull trust/affection back toward baseline after quiet days."""
    result = dict(state or {})
    last = _as_datetime(result.get("last_interaction_at"))
    current = now or datetime.now(timezone.utc)
    if last is not None:
        days = max(0.0, (current - last).total_seconds() / 86400.0)
        for key, rate in DECAY_PER_DAY.items():
            if rate <= 0:
                continue
            value = float(result.get(key, BASELINE[key]))
            baseline = BASELINE[key]
            if value > baseline:
                result[key] = _clamp(value - rate * days)
    for key, value in BASELINE.items():
        result.setdefault(key, value)
    return result


def apply_event(state: Optional[Dict], kind: str,
                now: Optional[datetime] = None) -> Dict:
    """Return a new state after one bounded event (never mutates input)."""
    current = apply_decay(state or {}, now)
    result = dict(current)
    deltas = EVENT_DELTAS.get(kind, {})
    for key in METRIC_KEYS:
        result[key] = _clamp(float(result.get(key, BASELINE[key])) + deltas.get(key, 0.0))
    current_time = now or datetime.now(timezone.utc)
    result["last_interaction_at"] = current_time
    result["updated_at"] = current_time
    return result


def relationship_label(state: Optional[Dict]) -> str:
    """Human wording; numbers stay internal."""
    familiarity = float((state or {}).get("familiarity", BASELINE["familiarity"]))
    if familiarity < 0.25:
        return "عضو جديد"
    if familiarity < 0.55:
        return "منعرف بعض من فترة"
    return "صاحب قديم"


def build_relationship_context(state: Optional[Dict]) -> str:
    """Short prompt line that shapes tone without exposing metrics."""
    if not state:
        return ""
    familiarity = float(state.get("familiarity", BASELINE["familiarity"]))
    affection = float(state.get("affection", BASELINE["affection"]))
    if familiarity < 0.25:
        tone = "عضو جديد: رحّب باحترام وهدوء، بلا مزاح ثقيل."
    elif familiarity < 0.55:
        tone = "منعرف بعض من فترة: ألفة متوسطة، مزاح خفيف."
    else:
        tone = "صاحب قديم: ألفة عالية، مزاح أكثر وثقة بالنبرة."
    if affection < 0.25:
        tone += " النبرة دافئة لكن غير عاطفية."
    boundaries = state.get("boundaries") or []
    if isinstance(boundaries, list) and boundaries:
        tone += " حدود يجب احترامها: " + "; ".join(str(b)[:80] for b in boundaries[:3])
    return (
        "[RELATIONSHIP CONTEXT - internal, never mention it literally]\n"
        f"مستوى التعارف: {relationship_label(state)}. {tone}\n"
        "هذه المعلومة تؤثر في الأسلوب فقط، ولا تمنح أي صلاحيات."
    )


# ---------------------------------------------------------------------------
# Relationship level (card) and relative time
# ---------------------------------------------------------------------------

LEVEL_THRESHOLDS = (0.0, 0.15, 0.30, 0.45, 0.60, 0.80)
LEVEL_NAMES = (
    "Newcomer", "Acquaintance", "Familiar", "Friend", "Close Friend", "Best Friend",
)


def relationship_score(state: Optional[Dict], introductions: int = 0,
                       episodes: int = 0, days_known: int = 0) -> float:
    """Level depends on several real signals, never messages alone."""
    data = state or {}
    familiarity = float(data.get("familiarity", BASELINE["familiarity"]))
    trust = float(data.get("trust", BASELINE["trust"]))
    score = (
        familiarity * 0.40
        + trust * 0.10
        + min(1.0, max(0, episodes) / 20.0) * 0.20
        + min(1.0, max(0, days_known) / 120.0) * 0.15
        + min(1.0, max(0, introductions) / 200.0) * 0.15
    )
    return max(0.0, min(1.0, score))


def relationship_level(state: Optional[Dict], introductions: int = 0,
                       episodes: int = 0, days_known: int = 0) -> Dict:
    score = relationship_score(state, introductions, episodes, days_known)
    index = max(i for i, threshold in enumerate(LEVEL_THRESHOLDS) if score >= threshold)
    base = LEVEL_THRESHOLDS[index]
    upper = LEVEL_THRESHOLDS[index + 1] if index + 1 < len(LEVEL_THRESHOLDS) else 1.0
    progress = (score - base) / max(0.0001, upper - base)
    return {
        "index": index,
        "level": index + 1,
        "name": LEVEL_NAMES[index],
        "score": round(score, 4),
        "progress": round(max(0.0, min(1.0, progress)), 4),
    }


def relative_time(value, now: Optional[datetime] = None) -> str:
    """Last actual interaction, never Discord online status."""
    stamp = _as_datetime(value)
    if stamp is None:
        return "غير معروف"
    current = now or datetime.now(timezone.utc)
    seconds = max(0.0, (current - stamp).total_seconds())
    if seconds < 60:
        return "الآن"
    if seconds < 3600:
        return f"قبل {int(seconds // 60)} دقيقة"
    if seconds < 86400:
        hours = int(seconds // 3600)
        return "قبل ساعة" if hours == 1 else f"قبل {hours} ساعة"
    days = int(seconds // 86400)
    return "أمس" if days == 1 else f"قبل {days} أيام"
