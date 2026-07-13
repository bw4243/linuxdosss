"""Watch-mode domain models (P0-2).

Frozen dataclasses for the four core entities defined in Plans.md §5.1:

- ``WatchRule``  — user-authored filter (sources / keywords / weights)
- ``WatchItem``  — a candidate forum topic that may or may not have
                   matched a rule
- ``WatchHit``   — a (item, rule) pair that survived dedup and is/was
                   eligible for push
- ``WatchRun``   — one execution of the scan loop against one source

Validation lives in ``__post_init__`` and raises ``ValueError`` for any
malformed payload — the watch loop should fail fast rather than write
partial garbage to storage.

Persistence (SQLite schema + repository) is a P2-1 / P2-2 concern; this
module deliberately stays IO-free so unit tests stay cheap.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Optional

MatchingMode = Literal["keyword", "llm_first"]
"""Rule matching strategy.

- ``keyword`` — classic keyword/regex/author scoring (default).
- ``llm_first`` — skip keyword scoring, feed candidates directly to LLM judge.
"""

WatchHitStatus = Literal["pending", "notified", "skipped"]
"""Lifecycle marker for a (item, rule) pair.

- ``pending``  — matched, dedup cooldown not yet elapsed or push pending
- ``notified`` — push delivered (one or more channels)
- ``skipped``  — explicitly suppressed (e.g. user dismissed in GUI)
"""

WatchCollectorKind = Literal["api", "gui", "browser_worker"]
"""Which collector produced the run. Mirrors P0-6 / P0-7 dispatch."""

_VALID_HIT_STATUSES: frozenset[str] = frozenset({"pending", "notified", "skipped"})
_VALID_COLLECTOR_KINDS: frozenset[str] = frozenset({"api", "gui", "browser_worker"})


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _require_non_negative(value: float, field_name: str) -> None:
    if value < 0:
        raise ValueError(f"{field_name} must be non-negative, got {value!r}")


@dataclass(frozen=True)
class WatchRule:
    """A user-authored filter applied to fetched items.

    The rule engine (P1-3) computes a per-item score by combining
    keyword / regex / author matches with the watch-level weights from
    ``WatchSettings``; ``threshold`` decides whether an item becomes a
    ``WatchHit``. ``source_expr`` reuses the ``MonitorSource`` syntax
    (``"latest"`` / ``"tag:foo"`` / ``"category:5"``, comma-separated)
    so the existing parser can be borrowed in P1-2.
    """

    name: str
    enabled: bool
    source_expr: str
    include_keywords: tuple[str, ...] = ()
    exclude_keywords: tuple[str, ...] = ()
    regex_patterns: tuple[str, ...] = ()
    author_blacklist: tuple[str, ...] = ()
    threshold: float = 1.0
    weight: float = 1.0
    notify_channels: tuple[str, ...] = ()
    matching_mode: MatchingMode = "keyword"
    llm_prompt: Optional[str] = None
    llm_must_match_keywords: bool = False

    def __post_init__(self) -> None:
        _require_non_empty(self.name, "WatchRule.name")
        _require_non_empty(self.source_expr, "WatchRule.source_expr")
        if not isinstance(self.enabled, bool):
            raise ValueError("WatchRule.enabled must be a bool")
        _require_non_negative(self.threshold, "WatchRule.threshold")
        _require_non_negative(self.weight, "WatchRule.weight")
        if self.matching_mode not in ("keyword", "llm_first"):
            raise ValueError(
                f"WatchRule.matching_mode must be 'keyword' or 'llm_first', got {self.matching_mode!r}"
            )
        if self.matching_mode == "llm_first" and not (self.llm_prompt or "").strip():
            raise ValueError(
                "WatchRule.llm_prompt is required when matching_mode='llm_first'"
            )
        if not isinstance(self.llm_must_match_keywords, bool):
            raise ValueError("WatchRule.llm_must_match_keywords must be a bool")
        for tup_name in (
            "include_keywords",
            "exclude_keywords",
            "regex_patterns",
            "author_blacklist",
            "notify_channels",
        ):
            value = getattr(self, tup_name)
            if not isinstance(value, tuple):
                raise ValueError(
                    f"WatchRule.{tup_name} must be a tuple, got {type(value).__name__}"
                )
            for item in value:
                if not isinstance(item, str):
                    raise ValueError(
                        f"WatchRule.{tup_name} entries must be str, got {type(item).__name__}"
                    )


@dataclass(frozen=True)
class WatchItem:
    """A topic-shaped payload extracted by a collector.

    Candidate-stage object: an item exists once the collector has
    fetched the topic header; matched_rules / score are populated by
    the rule engine and may be empty for non-matching items.
    """

    topic_id: int
    source_key: str
    title: str
    url: str
    author: str
    created_at: datetime
    excerpt: str = ""
    matched_rules: tuple[str, ...] = ()
    score: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.topic_id, int) or isinstance(self.topic_id, bool):
            raise ValueError("WatchItem.topic_id must be an int")
        if self.topic_id < 0:
            raise ValueError(
                f"WatchItem.topic_id must be non-negative, got {self.topic_id}"
            )
        _require_non_empty(self.source_key, "WatchItem.source_key")
        _require_non_empty(self.title, "WatchItem.title")
        _require_non_empty(self.url, "WatchItem.url")
        # author may legitimately be unknown for a freshly scraped header;
        # require type but allow empty string.
        if not isinstance(self.author, str):
            raise ValueError("WatchItem.author must be a str")
        if not isinstance(self.created_at, datetime):
            raise ValueError("WatchItem.created_at must be a datetime")
        if not isinstance(self.matched_rules, tuple):
            raise ValueError("WatchItem.matched_rules must be a tuple")
        for rule_name in self.matched_rules:
            if not isinstance(rule_name, str) or not rule_name:
                raise ValueError(
                    "WatchItem.matched_rules entries must be non-empty str"
                )
        _require_non_negative(self.score, "WatchItem.score")


@dataclass(frozen=True)
class WatchHit:
    """A persisted (item, rule) pair that crossed the rule threshold.

    Dedup (P1-5) is keyed on ``source_key + (topic_id or normalized_url)
    + rule_hash``; this struct is the in-memory counterpart of the row
    that lands in ``watch_hits`` (P2-1). ``item_id`` is the storage-side
    foreign key into ``watch_items``; -1 marks an unpersisted hit (e.g.
    a fresh build before insert).
    """

    item_id: int
    rule_id: str
    first_seen_at: datetime
    last_seen_at: datetime
    status: WatchHitStatus = "pending"
    notified_at: Optional[datetime] = None
    judge_status: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.item_id, int) or isinstance(self.item_id, bool):
            raise ValueError("WatchHit.item_id must be an int")
        if self.item_id < -1:
            raise ValueError(
                f"WatchHit.item_id must be >= -1 (use -1 for unpersisted), got {self.item_id}"
            )
        _require_non_empty(self.rule_id, "WatchHit.rule_id")
        if not isinstance(self.first_seen_at, datetime):
            raise ValueError("WatchHit.first_seen_at must be a datetime")
        if not isinstance(self.last_seen_at, datetime):
            raise ValueError("WatchHit.last_seen_at must be a datetime")
        if self.first_seen_at > self.last_seen_at:
            raise ValueError(
                "WatchHit.first_seen_at must not be after last_seen_at"
            )
        if self.status not in _VALID_HIT_STATUSES:
            raise ValueError(
                f"WatchHit.status must be one of {sorted(_VALID_HIT_STATUSES)}, "
                f"got {self.status!r}"
            )
        if self.notified_at is not None and not isinstance(self.notified_at, datetime):
            raise ValueError("WatchHit.notified_at must be a datetime or None")
        if self.status == "notified" and self.notified_at is None:
            raise ValueError(
                "WatchHit.notified_at must be set when status is 'notified'"
            )
        if self.judge_status is not None and not isinstance(self.judge_status, str):
            raise ValueError("WatchHit.judge_status must be a str or None")


@dataclass(frozen=True)
class WatchRun:
    """One scan execution against one source.

    Aggregates per-run telemetry (counts + error). The repository writes
    one row per (run_at, source_key); the GUI status panel (P3-3) reads
    from the latest WatchRun for each source.
    """

    run_at: datetime
    source_key: str
    collector: WatchCollectorKind
    fetched_count: int = 0
    hit_count: int = 0
    notify_count: int = 0
    error: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.run_at, datetime):
            raise ValueError("WatchRun.run_at must be a datetime")
        _require_non_empty(self.source_key, "WatchRun.source_key")
        if self.collector not in _VALID_COLLECTOR_KINDS:
            raise ValueError(
                f"WatchRun.collector must be one of {sorted(_VALID_COLLECTOR_KINDS)}, "
                f"got {self.collector!r}"
            )
        for count_name in ("fetched_count", "hit_count", "notify_count"):
            value = getattr(self, count_name)
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"WatchRun.{count_name} must be an int")
            if value < 0:
                raise ValueError(
                    f"WatchRun.{count_name} must be non-negative, got {value}"
                )
        if self.error is not None and not isinstance(self.error, str):
            raise ValueError("WatchRun.error must be a str or None")


__all__ = [
    "MatchingMode",
    "WatchRule",
    "WatchItem",
    "WatchHit",
    "WatchRun",
    "WatchHitStatus",
    "WatchCollectorKind",
]
