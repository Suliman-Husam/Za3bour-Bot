#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pure web-search helpers for Za3bour.

Search grounding is provider-specific. This module decides *when* a search
would help and formats the sources that the provider actually returned - it
never invents a URL or a title. When the active provider has no search tool,
callers answer normally and show an honest "no reliable source" notice.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse

SEARCH_PATTERNS: Tuple[re.Pattern, ...] = tuple(
    re.compile(pattern, re.I)
    for pattern in (
        r"\b(?:latest|newest|today|now|current|price|prices|spec|specs|release|update|news)\b",
        r"\b(?:how much|when did|who won|what happened)\b",
        r"أخبار|آخر|احدث|أحدث|جديد|سعر|أسعار|مواصفات|تحديث|إصدار|الان|حاليا|حالياً",
        r"متى|كم السعر|كم سعر|شو الجديد|وين متوفر|مصداقية|مصدر",
        r"قارن|مقارنة|فرق بين|ايهما أفضل",
    )
)

STRONG_SEARCH_PATTERNS: Tuple[re.Pattern, ...] = tuple(
    re.compile(pattern, re.I)
    for pattern in (
        r"ابحث|ابحثي|دور على|search|google|deep search|بحث عميق",
        r"أخبار الألعاب| gaming news|latest gpu|iphone|rtx|ps5|xbox",
    )
)


def needs_web_search(text: str) -> bool:
    """Enable grounding only for questions that plausibly need fresh data."""
    if not text:
        return False
    if any(pattern.search(text) for pattern in STRONG_SEARCH_PATTERNS):
        return True
    return any(pattern.search(text) for pattern in SEARCH_PATTERNS)


def site_name_from_url(url: str) -> str:
    try:
        host = (urlparse(url).hostname or urlparse(url).netloc or "web").lower()
    except Exception:
        return "web"
    if host.startswith("www."):
        host = host[4:]
    return host


def extract_grounding_sources(response: Any) -> List[Dict[str, str]]:
    """Read grounding metadata from a google-genai response, defensively."""
    sources: List[Dict[str, str]] = []
    seen = set()
    try:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return sources
        metadata = getattr(candidates[0], "grounding_metadata", None)
        if metadata is None:
            return sources
        chunks = list(getattr(metadata, "grounding_chunks", None) or [])
        if not chunks:
            chunks = list(getattr(metadata, "retrieved_context", None) or [])
        for chunk in chunks:
            web = getattr(chunk, "web", None)
            uri = getattr(web, "uri", None) if web is not None else None
            title = getattr(web, "title", None) if web is not None else None
            if uri is None:
                uri = getattr(chunk, "uri", None)
                title = title or getattr(chunk, "title", None)
            if not uri:
                continue
            uri = str(uri)
            if uri in seen:
                continue
            seen.add(uri)
            sources.append({
                "title": str(title).strip() if title else site_name_from_url(uri),
                "url": uri,
                "site": site_name_from_url(uri),
            })
    except Exception:
        return []
    return sources[:8]


def format_sources(sources: Iterable[Dict[str, str]], header: str = "**المصادر:**") -> str:
    unique: List[Dict[str, str]] = []
    seen = set()
    for item in sources:
        url = str(item.get("url", "")).strip()
        if not url or url in seen:
            continue
        seen.add(url)
        unique.append(item)
    if not unique:
        return ""
    lines = [header]
    for index, item in enumerate(unique, 1):
        title = (str(item.get("title") or item.get("site") or "مصدر").strip())[:120]
        site = str(item.get("site") or site_name_from_url(item["url"]))[:80]
        lines.append(f"{index}. [{title} — {site}]({item['url']})")
    return "\n".join(lines)


def search_failure_notice() -> str:
    return "ما لقيت مصدر موثوق هالمرة، فما بدي أعطيك معلومة من غير سند 😅 جرب سؤال أوضح."


def deep_search_report_sections() -> Tuple[str, ...]:
    return (
        "Executive Summary", "Key Findings", "Details",
        "Conflicts & Uncertainties", "Sources", "Information Date",
    )
