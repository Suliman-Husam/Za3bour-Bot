#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pure context engineering helpers for Za3bour.

The ContextCompiler decides what actually reaches the model:

- protected sections (rules, identity, safety) are never dropped;
- optional sections compete for the remaining token budget using
  relevance, recency, reliability and importance;
- duplicate content is stored once;
- every decision is measured in ContextMetrics without logging any
  conversation or memory content.

No Discord, database or network imports on purpose: this module is used by
bot.py and by the regression tests.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

# Deliberately pessimistic (Arabic is often ~2 chars/token, English ~4).
# Over-estimating keeps requests below the real context limit.
CHARS_PER_TOKEN = 3


def estimate_tokens(text: str) -> int:
    """Cheap, deterministic token estimate; never zero for non-empty text."""
    if not text:
        return 0
    return max(1, (len(str(text)) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN)


def estimate_messages_tokens(messages: Iterable[dict]) -> int:
    """Estimate the prompt size of OpenAI-style messages."""
    total = 0
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if isinstance(content, str):
            total += estimate_tokens(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    total += estimate_tokens(part.get("text", ""))
        total += 4  # role / separators overhead
    return total


def trim_messages_to_budget(
    messages: Sequence[dict], max_tokens: int
) -> List[dict]:
    """Keep every system message plus the newest history that fits."""
    if not messages:
        return []
    limit = max(1, int(max_tokens))
    system: List[dict] = [m for m in messages if m.get("role") == "system"]
    rest: List[dict] = [m for m in messages if m.get("role") != "system"]
    used = estimate_messages_tokens(system)
    kept: List[dict] = []
    for message in reversed(rest):
        cost = estimate_messages_tokens([message])
        if used + cost > limit:
            break
        used += cost
        kept.append(message)
    kept.reverse()
    return system + kept


@dataclass
class ContextSection:
    """One candidate block for the prompt."""

    name: str
    content: str
    kind: str = "context"  # server | facts | episodes | rag | profile | state | history
    priority: int = 50  # 0..100, higher survives longer
    relevance: float = 0.5
    recency: float = 0.5
    reliability: float = 0.5
    importance: float = 0.5
    protected: bool = False
    scope: str = "server_public"
    source: str = ""
    tokens: int = field(init=False, default=0)

    def __post_init__(self):
        self.content = (self.content or "").strip()
        self.tokens = estimate_tokens(self.content)

    def score(self) -> float:
        return (
            self.priority * 0.45
            + self.relevance * 0.20
            + self.recency * 0.10
            + self.reliability * 0.10
            + self.importance * 0.15
        )


@dataclass
class ContextBudget:
    """Token budget derived from the *actual* model capabilities."""

    context_window: int = 32768
    reserved_output: int = 3000
    safety_margin: int = 512
    fixed_tokens: int = 0  # rules/personality already outside the dynamic block

    def available(self) -> int:
        return max(
            0,
            int(self.context_window)
            - int(self.reserved_output)
            - int(self.safety_margin)
            - int(self.fixed_tokens),
        )


@dataclass
class ContextMetrics:
    """Content-free measurements, safe to log."""

    model: str = ""
    build_time_ms: float = 0.0
    retrieval_time_ms: float = 0.0
    context_tokens: int = 0
    history_tokens: int = 0
    memory_tokens: int = 0
    system_tokens: int = 0
    facts_retrieved: int = 0
    episodes_retrieved: int = 0
    cache_hits: int = 0
    truncations: int = 0
    failures: int = 0
    sections_total: int = 0
    sections_kept: int = 0

    def as_fields(self) -> Dict[str, object]:
        return {
            "model": self.model,
            "build_ms": round(self.build_time_ms, 2),
            "retrieval_ms": round(self.retrieval_time_ms, 2),
            "context_tokens": self.context_tokens,
            "history_tokens": self.history_tokens,
            "memory_tokens": self.memory_tokens,
            "facts": self.facts_retrieved,
            "episodes": self.episodes_retrieved,
            "cache_hits": self.cache_hits,
            "truncations": self.truncations,
            "failures": self.failures,
            "sections": f"{self.sections_kept}/{self.sections_total}",
        }

    def log_line(self, prefix: str = "[CONTEXT]") -> str:
        fields = " ".join(f"{key}={value}" for key, value in self.as_fields().items())
        return f"{prefix} {fields}"


@dataclass
class CompiledContext:
    text: str
    kept: List[str] = field(default_factory=list)
    dropped: List[str] = field(default_factory=list)
    tokens: int = 0
    budget: int = 0
    metrics: ContextMetrics = field(default_factory=ContextMetrics)


class ContextCompiler:
    """Assemble, deduplicate and budget one prompt context."""

    MEMORY_KINDS = frozenset({"facts", "episodes", "rag", "profile", "relationship"})

    def __init__(self, budget: Optional[ContextBudget] = None, model: str = ""):
        self.budget = budget or ContextBudget()
        self.model = model
        self._sections: List[ContextSection] = []
        self._seen: Dict[str, ContextSection] = {}
        self.metrics = ContextMetrics(model=model)

    def add(self, section: ContextSection) -> bool:
        """Add a section; exact duplicates are stored once."""
        if section is None or not section.content:
            return False
        digest = hashlib.sha1(section.content.encode("utf-8")).hexdigest()
        existing = self._seen.get(digest)
        if existing is not None:
            if section.score() > existing.score():
                index = self._sections.index(existing)
                self._sections[index] = section
                self._seen[digest] = section
            return False
        self._seen[digest] = section
        self._sections.append(section)
        return True

    def add_text(self, name: str, content: str, **kwargs) -> bool:
        return self.add(ContextSection(name=name, content=content, **kwargs))

    def clear(self) -> None:
        self._sections.clear()
        self._seen.clear()

    def compile(self) -> CompiledContext:
        started = time.perf_counter()
        available = self.budget.available()
        kept: List[ContextSection] = []
        dropped: List[ContextSection] = []
        try:
            used = 0
            protected = [s for s in self._sections if s.protected]
            optional = [s for s in self._sections if not s.protected]
            for section in protected:
                kept.append(section)
                used += section.tokens
            optional.sort(key=lambda s: (-s.score(), s.name))
            for section in optional:
                if used + section.tokens <= available:
                    kept.append(section)
                    used += section.tokens
                else:
                    dropped.append(section)
            text = "\n\n".join(s.content for s in kept)
            self.metrics.context_tokens = estimate_tokens(text)
            self.metrics.memory_tokens = sum(
                s.tokens for s in kept if s.kind in self.MEMORY_KINDS
            )
            self.metrics.sections_total = len(self._sections)
            self.metrics.sections_kept = len(kept)
            self.metrics.truncations = len(dropped)
            return CompiledContext(
                text=text,
                kept=[s.name for s in kept],
                dropped=[s.name for s in dropped],
                tokens=self.metrics.context_tokens,
                budget=available,
                metrics=self.metrics,
            )
        except Exception:
            # Fail open: rules and identity must survive even a ranking bug.
            self.metrics.failures += 1
            ordered = sorted(self._sections, key=lambda s: (not s.protected, -s.score()))
            text = "\n\n".join(s.content for s in ordered)
            self.metrics.context_tokens = estimate_tokens(text)
            self.metrics.sections_total = len(self._sections)
            self.metrics.sections_kept = len(ordered)
            return CompiledContext(
                text=text,
                kept=[s.name for s in ordered],
                dropped=[],
                tokens=self.metrics.context_tokens,
                budget=available,
                metrics=self.metrics,
            )
        finally:
            self.metrics.build_time_ms = (time.perf_counter() - started) * 1000


class ContextCache:
    """Small TTL cache whose keys must carry guild/user scope.

    It is intentionally in-memory: cached personal context never leaves the
    process and dies with it. Callers are responsible for including the guild
    and member ids in the key and for invalidating on writes.
    """

    def __init__(self, ttl_seconds: float = 15.0, max_entries: int = 256):
        self.ttl_seconds = max(1.0, float(ttl_seconds))
        self.max_entries = max(8, int(max_entries))
        self._data: Dict[tuple, Tuple[float, object]] = {}
        self.hits = 0
        self.misses = 0

    def get(self, key: tuple):
        entry = self._data.get(key)
        if entry is None:
            self.misses += 1
            return None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._data.pop(key, None)
            self.misses += 1
            return None
        self.hits += 1
        return value

    def set(self, key: tuple, value) -> None:
        if len(self._data) >= self.max_entries:
            now = time.monotonic()
            self._data = {k: v for k, v in self._data.items() if v[0] > now}
            if len(self._data) >= self.max_entries:
                oldest = min(self._data, key=lambda k: self._data[k][0])
                self._data.pop(oldest, None)
        self._data[key] = (time.monotonic() + self.ttl_seconds, value)

    def invalidate(self, prefix: Optional[tuple] = None) -> None:
        if prefix is None:
            self._data.clear()
            return
        size = len(prefix)
        self._data = {
            key: value
            for key, value in self._data.items()
            if key[:size] != tuple(prefix)
        }

    def stats(self) -> Dict[str, int]:
        return {"hits": self.hits, "misses": self.misses, "entries": len(self._data)}
