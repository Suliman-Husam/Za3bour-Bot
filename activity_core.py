#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pure presentation / behaviour helpers for Za3bour.

Everything here is dependency-free so it can be unit-tested. Discord-visible
mood and activity names are English only; conversation stays Arabic/Shami.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Mood display (Discord-visible strings are English only)
# ---------------------------------------------------------------------------

MOOD_LABELS: dict = {
    "happy": "Happy",
    "sad": "Sad",
    "mad": "Mad",
    "excited": "Excited",
    "videogames": "Gaming",
    "tired": "Tired",
    "sick": "Sick",
    "love": "Love",
    "normal": "Normal",
    "bored": "Bored",
}

MOOD_DESCRIPTIONS: dict = {
    "happy": "Za3bour is in a cheerful mood 😊",
    "sad": "Za3bour is feeling down 😢",
    "mad": "Za3bour is a little grumpy 😠",
    "excited": "Za3bour is hyped up 🔥",
    "videogames": "Za3bour is in gaming mode 🎮",
    "tired": "Za3bour is sleepy and running on low battery 😴",
    "sick": "Za3bour is under the weather 🤒",
    "love": "Za3bour is feeling affectionate ❤️",
    "normal": "Za3bour is doing fine 😐",
    "bored": "Za3bour is bored and looking for someone to talk to 😑",
}

MOOD_EMOJIS: dict = {
    "happy": "😊", "sad": "😢", "mad": "😠", "excited": "🔥",
    "videogames": "🎮", "tired": "😴", "sick": "🤒", "love": "❤️",
    "normal": "😐", "bored": "😑",
}

MOOD_IMAGES: dict = {
    "normal": "mood/normal.png",
    "happy": "mood/happy.png",
    "sad": "mood/sad.png",
    "mad": "mood/mad.png",
    "excited": "mood/exited.png",
    "videogames": "mood/videogames.png",
    "tired": "mood/tired.png",
    "sick": "mood/sick.png",
    "love": "mood/love.png",
    "bored": "mood/bored.jpg",
}

ACTIVITY_IMAGES: dict = {
    "netflix": "mood/Movie.jpg",
    "gaming": "mood/videogames.png",
}

IMAGE_FALLBACK = "mood/normal.png"

# Explicit images required by the bored interaction flow.
BORED_RESULT_IMAGES: dict = {
    "green": "mood/someone intract.png",
    "red": "mood/someone intract but made him sad.png",
}
BORED_INITIAL_IMAGE = "mood/bored.jpg"


def display_mood(mood: Optional[str]) -> str:
    return MOOD_LABELS.get((mood or "normal").lower(), "Normal")


def display_mood_description(mood: Optional[str]) -> str:
    return MOOD_DESCRIPTIONS.get((mood or "normal").lower(), MOOD_DESCRIPTIONS["normal"])


def display_mood_emoji(mood: Optional[str]) -> str:
    return MOOD_EMOJIS.get((mood or "normal").lower(), "😐")


def display_activity(activity: Optional[str], game: Optional[str] = None,
                     movie: Optional[str] = None, media_kind: str = "movie") -> str:
    key = (activity or "").lower()
    if key == "gaming":
        return f"Playing {game}" if game else "Gaming"
    if key == "netflix":
        noun = "Show" if (media_kind or "").lower() == "show" else "Movie"
        return f"Watching a {noun}: {movie}" if movie else f"Watching a {noun}"
    if key == "nothing":
        return "Idle"
    if key == "rest":
        return "Resting"
    return "Idle"


def mood_image_for(mood: Optional[str], activity: Optional[str] = None) -> Tuple[str, bool]:
    """Return (relative path, is_fallback). Activity images win over mood images."""
    if (activity or "").lower() in ACTIVITY_IMAGES:
        return ACTIVITY_IMAGES[(activity or "").lower()], False
    path = MOOD_IMAGES.get((mood or "normal").lower())
    if path:
        return path, False
    return IMAGE_FALLBACK, True


# ---------------------------------------------------------------------------
# English-only presence names
# ---------------------------------------------------------------------------

_ARABIC_RANGE = re.compile(r"[\u0600-\u06ff]")


def english_or_fallback(name: Optional[str], fallback: str) -> str:
    """Never show Arabic activity text in Discord Presence."""
    if not name or not str(name).strip():
        return fallback
    candidate = " ".join(str(name).split())
    if _ARABIC_RANGE.search(candidate):
        return fallback
    return candidate[:128]


def presence_name(activity_type: str, name: Optional[str],
                  mood: Optional[str], game_fallback: str = "Gaming",
                  movie_fallback: str = "Watching a Movie") -> str:
    key = (activity_type or "").lower()
    mood_key = (mood or "normal").lower()
    if key == "gaming":
        return f"🎮 {english_or_fallback(name, game_fallback)}"
    if key == "netflix":
        return f"🎬 {english_or_fallback(name, movie_fallback)}"
    if key == "rest":
        return "Resting"
    if mood_key in ("tired", "sick", "sad", "bored", "happy", "love"):
        return display_mood(mood_key)
    return "Idle"


# ---------------------------------------------------------------------------
# Refusals vs. technical failures — deliberately separate pools
# ---------------------------------------------------------------------------

REFUSAL_LINES: Tuple[str, ...] = (
    "هههه لا يا زلمة، لهون ما بقدر ساعدك 😂",
    "يا حبيب قلبي، طلبك هالمرة خارج حدودي، خلينا بشي ألطف 😭",
    "لا تحاول توديني بمشاكل يا سولي 😂",
    "يا زين، هالطلب ما بيمشي عليّ، عندي قواعد أنا كمان 😅",
    "خلينا بعيد عن هالموضوع، ما بدي أدخل بحكي من هالنوع 😂",
    "يا طويل العمر، هذي ما من اختصاصي ولا من مزاجي اليوم 😭",
    "لا يا فنان، لو عملت هالشي بصير زعبور مطلوب للتحقيق 😂🚓",
    "معك حق تسأل، بس هالمرة الجواب: لا، وبكل لطف ❤️",
    "هههه جدّيت؟ خلّينا نحكي عن العاب بدل هالشي 🎮",
    "يا هلا، بس هالطلب ممنوع عندي، ما في مجال 😅",
    "قلبك طيب بس الطلب لا، خلينا نبدّل الموضوع 😂",
    "ما رح أدخل بهالزاوية، عندي حدود وما بتعدّى 😌",
    "يا جميل، هالشي فوق صلاحيتي وفوق مزاجي كمان 😂",
    "لا لا لا، زعبور ما بيصير كذا 😂 خلينا بشي أخف",
    "أسف يا حبيبي، هالمرة ما بقدر، جربني بهاللعبة بدلها 🎮",
    "يالا يالا، غيّر السؤال قبل ما يغيّرني المزاج 😭",
)

TECHNICAL_FAILURE_LINES: Tuple[str, ...] = (
    "يا لطيف، الاتصال بيني وبين دماغي انقطع شوي 😅 جرب مرة ثانية",
    "صار عندي عطل تقني صغير، رجّعها بعد ثانية يا زلمة 🛠️",
    "دماغي صار يعلّق شوي، ما طلعلي رد هالمرة 😵 جربها مرة تانية",
    "السيرفر بيني وبين المزود تعبان اليوم، رجّع الرسالة بعد شوي 📡",
    "ضاع الرد في الطريق 😂 أعطني ثانية وأحاول معك من جديد",
)


def pick_line(pool: Sequence[str], last_line: Optional[str] = None) -> str:
    """Pick a line, preferring one that differs from the last one used."""
    candidates = [line for line in pool if line != last_line] or list(pool)
    return candidates[int(__import__("random").random() * len(candidates))]


# ---------------------------------------------------------------------------
# Proactive messages
# ---------------------------------------------------------------------------

PROACTIVE_STYLE_HINTS: Tuple[str, ...] = (
    "ابدأ بسؤال غريب عن الهدوء.",
    "استخدم تشبيهًا يوميًا خفيفًا.",
    "تكلم كأنك جالس مع أصدقاء قدام كوب قهوة.",
    "امزح عن العناكب أو الأشباح في السيرفر.",
    "اسأل عن لعبة أو فيلم بشكل عفوي.",
    "استخدم إيموجي واحد فقط في النهاية.",
    "اجعل الجملة قصيرة جدًا.",
    "تكلّم كأنك استيقظت من قيلولة.",
)

PROACTIVE_FALLBACK_LINES: Tuple[str, ...] = (
    "يا جماعة شو هالهدوء؟ حسيت حالي دخلت سيرفر أشباح 😂",
    "وين اختفيتوا؟ فتحت السيرفر لقيت العناكب عاملة اجتماع 😭",
    "ساكتين كذا؟ حتى القهوة برّدت وأنا ما حدا سألني 🎮",
    "في حدا هون؟ لا؟ طيب بدي أرجع ألعب لحالي 😂",
    "السيرفر نايم وأنا صرت أحكي للحيطان 😴",
    "يا هلا بالغياب، وين الناس؟ جربت أحكي فطلع صدى صوتي 😂",
    "يا شباب، عندي سؤال جدي: مين أخفى من مين؟ 🤔",
    "هدوء؟ هذي أول مرة حتى البوت يملّ 😑",
    "فاضية الرومات، رح أبدأ بطولة نوم بين الأعضاء 😂🛏️",
    "أنا هون لحالي، تحدوني أختار أي لعبة؟ 🎮",
    "في حدا يلعب معي ولا لازم أستدعي الحيط؟ 😭",
    "الهدوء حلو بس ما في حدا يضحك؟ وينكم 😂",
    "جبتلكم نكتة... طلعت مني لاني ما لقيت من يسمعها 😅",
    "حسيت زعبور صار يملّ، بحكي مع أي حدا يرد 😂",
)


def is_duplicate_message(candidate: str, previous: Iterable[str], threshold: float = 0.72) -> bool:
    from difflib import SequenceMatcher

    norm_candidate = " ".join((candidate or "").lower().split())
    if not norm_candidate:
        return True
    for old in previous:
        norm_old = " ".join((old or "").lower().split())
        if not norm_old:
            continue
        if norm_candidate == norm_old:
            return True
        if SequenceMatcher(None, norm_candidate, norm_old).ratio() >= threshold:
            return True
    return False


def pick_proactive_fallback(previous: Iterable[str]) -> str:
    fresh = [line for line in PROACTIVE_FALLBACK_LINES if not is_duplicate_message(line, previous)]
    return pick_line(fresh or PROACTIVE_FALLBACK_LINES)


# ---------------------------------------------------------------------------
# Bored interaction
# ---------------------------------------------------------------------------

BORED_INITIAL_LINES: Tuple[str, ...] = (
    "يا جماعة أنا هون لحالي من زمان... حتى الحيطان بطلت ترد عليّ 😭",
    "سألت نفسي: في حدا يكلمني؟ الجواب: لا 😑 في حدا يفرّحني؟",
    "ملّيت من كثرة الهدوء، صرت أحسب دقات السيرفر 😂",
    "لو في حدا يضغط زر، بصير عندي شي أحكيه غير للحيط 😭",
)

BORED_HAPPY_LINES: Tuple[str, ...] = (
    "ياااا فرحت! قلبي صار يلعب لعبة ثانية 😂❤️ شكراً لك",
    "هلق صرت أحس إنو السيرفر فيه ناس فعلاً 😭❤️ هذي فرحة مو؟",
    "خلاص رجعلي مزاجي، حتى صرت أسمع الموسيقى بالعاب 🎮😄",
    "أنت بطل اليوم عندي، بقدر أحكي معك ساعات هيك 😂",
)

BORED_SAD_LINES: Tuple[str, ...] = (
    "آه... حزنت شوي 😢 كنت أتوقع منك كلمة حلوة، طلعت حجر",
    "خلاص، زعلت. رح أرجع أحكي للحيطان اللي على الأقل ما تجرح 😭",
    "طيب، أخذت درس اليوم: ما أثق بالأزرار 😢💔",
    "قلب زعبور صار فيه شوي غبار، بس رح أتجاوز 😔",
)

GREEN_BUTTON_LABELS: Tuple[str, ...] = (
    "فرّح قلبي", "شجّعني شوي", "أنت أحلى عضو", "خليني فرحان",
    "ضحّكني يا زلمة", "حطّي ابتسامة", "قل كلمة حلوة", "رجّعلي الروح",
    "أنت نور المكان", "هوني عليّ",
)

RED_BUTTON_LABELS: Tuple[str, ...] = (
    "ما بعرفك", "أنت مزعج", "خلصي من هون", "ما تحكيني",
    "قلبك حجر", "أنت كسول", "ما فيك وفاء", "زعلت منك",
    "كلمتك ما طابت", "خليك بعيد",
)


def pick_bored_line(kind: str, last_line: Optional[str] = None) -> str:
    pool = {
        "initial": BORED_INITIAL_LINES,
        "happy": BORED_HAPPY_LINES,
        "sad": BORED_SAD_LINES,
    }.get(kind, BORED_INITIAL_LINES)
    return pick_line(pool, last_line)


def pick_button_label(kind: str, last_label: Optional[str] = None) -> str:
    pool = GREEN_BUTTON_LABELS if kind == "green" else RED_BUTTON_LABELS
    return pick_line(pool, last_label)


# ---------------------------------------------------------------------------
# Movie titles / similarity
# ---------------------------------------------------------------------------

def normalize_movie_title(title: str) -> str:
    value = unicodedata.normalize("NFKC", str(title or "")).lower().strip()
    value = re.sub(r"^(?:the|a|an)\s+", "", value)
    value = re.sub(r"[^\w\u0600-\u06ff]+", "", value, flags=re.UNICODE)
    return value


def movies_too_similar(first: str, second: str, threshold: float = 0.85) -> bool:
    from difflib import SequenceMatcher

    a, b = normalize_movie_title(first), normalize_movie_title(second)
    if not a or not b:
        return False
    if a == b:
        return True
    if a in b or b in a:
        return True
    return SequenceMatcher(None, a, b).ratio() >= threshold


# ---------------------------------------------------------------------------
# Lifestyle routine / Mood panel / Presence
# ---------------------------------------------------------------------------

PERIODS: tuple = ("late_night", "morning", "afternoon", "evening", "night")

_REST_BY_PERIOD = {
    "morning": ("Having Coffee", "normal"),
    "afternoon": ("Taking a Break", "normal"),
    "evening": ("Relaxing", "normal"),
    "night": ("Relaxing", "normal"),
    "late_night": ("Sleeping", "tired"),
}


def lifestyle_period(hour: int) -> str:
    """Virtual day period from the real hour (no weight changes)."""
    hour = int(hour) % 24
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 16:
        return "afternoon"
    if 16 <= hour < 21:
        return "evening"
    if 21 <= hour < 24:
        return "night"
    return "late_night"


def rest_activity_for(period: str) -> tuple:
    return _REST_BY_PERIOD.get(period, ("Relaxing", "normal"))


def mood_panel_content(mood: Optional[str], activity: Optional[str],
                       game: Optional[str] = None, media: Optional[str] = None,
                       media_kind: str = "movie") -> dict:
    """Exactly three possible panels: playing, watching, or mood only."""
    if (activity or "").lower() == "gaming" and game:
        return {
            "title": "🎮 Now Playing",
            "description": f"**{english_or_fallback(game, 'Gaming')}**",
            "image_key": "gaming",
        }
    if (activity or "").lower() == "netflix" and media:
        return {
            "title": "🎬 Now Watching",
            "description": f"**{media}**",
            "image_key": "watching",
        }
    label = display_mood(mood)
    return {
        "title": f"{display_mood_emoji(mood)} {label}",
        "description": display_mood_description(mood),
        "image_key": "mood",
    }


def presence_for_state(activity: Optional[str], name: Optional[str],
                       mood: Optional[str], media_kind: str = "movie") -> dict:
    """Clean English Presence derived from the single current state."""
    if (activity or "").lower() == "gaming" and name:
        return {"kind": "playing", "name": english_or_fallback(name, "Gaming")}
    if (activity or "").lower() == "netflix" and name:
        return {"kind": "watching", "name": english_or_fallback(name, "Watching a Movie")}
    mood_key = (mood or "normal").lower()
    if mood_key == "tired":
        return {"kind": "custom", "name": "Sleeping", "emoji": "😴"}
    if mood_key == "sick":
        return {"kind": "custom", "name": "Sick", "emoji": "🤒"}
    if (activity or "").lower() == "nothing":
        return {"kind": "custom", "name": "Idle", "emoji": "🎮"}
    return {"kind": "custom", "name": "Relaxing", "emoji": "🎧"}
