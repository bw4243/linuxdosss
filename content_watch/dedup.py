"""Rule-level deduplication (P1-5).

The watch loop fires the same rules against the same sources on a
schedule. Without dedup the GUI / notifier would surface a hit
every cycle until the source rotates the topic out — too noisy to
be useful.

Dedup key (Plans.md §5.2):

    source_key + (topic_id or normalized_url) + rule_hash

- ``source_key``       which source produced the item.
- ``topic_id``         preferred when present and positive; falls back
                       to a normalized URL when the collector could
                       not extract an integer id (extremely rare —
                       only legacy GUI paths).
- ``rule_hash``        stable hash of the rule's *matcher set* — the
                       fields the rule engine actually scores on
                       (include / exclude / regex / blacklist /
                       threshold / weight). Two rules with the same
                       matchers but different display ``name`` produce
                       the same hash deliberately so renaming a rule
                       does not double-notify users.

Cooldown semantics:

- A hit that has *never* been seen for its dedup key is **new** —
  notify and remember it.
- A hit whose last_seen is older than ``dedup_cooldown_hours``
  (from :class:`WatchSettings`) is **refresh** — re-notify and
  update last_seen.
- Otherwise the hit is **suppress** — bump last_seen so the dedup
  state can age out cleanly, but do not notify.

Persistence:

- This module owns only the in-memory state and the verdict logic.
- The repository (P2-2) will surface the same dedup key as a
  ``UNIQUE`` index over ``watch_hits``, so the verdicts emitted here
  drop straight into upsert logic without a second translation.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, Iterable, List, Optional, Sequence
from urllib.parse import urlparse, urlunparse

from ai_comment_core.settings import WatchSettings

from content_watch.models import WatchItem, WatchRule

logger = logging.getLogger(__name__)


class DedupAction(str, Enum):
    """What the dedup layer wants the notifier / store to do."""

    NEW = "new"
    REFRESH = "refresh"
    SUPPRESS = "suppress"


@dataclass(frozen=True)
class DedupVerdict:
    """Outcome of running one (item, rule) pair through dedup."""

    item: WatchItem
    rule: WatchRule
    dedup_key: str
    rule_hash: str
    action: DedupAction
    first_seen_at: datetime
    last_seen_at: datetime


@dataclass
class _DedupEntry:
    """Mutable in-memory tracker for one dedup key."""

    first_seen_at: datetime
    last_seen_at: datetime


def normalize_url(url: str) -> str:
    """Strip query / fragment and trailing slash for stable URL keys.

    Discourse decorates topic URLs with reply anchors and tracking
    params (``?u=foo``); without normalization the same topic
    visited via two different reply anchors would dedup separately.
    """
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return url.strip()
    path = parsed.path or ""
    if path.endswith("/"):
        path = path[:-1]
    cleaned = parsed._replace(path=path, query="", fragment="")
    return urlunparse(cleaned)


def compute_rule_hash(rule: WatchRule) -> str:
    """Stable 16-hex-char hash of a rule's matcher set.

    ``name`` is intentionally excluded — two rules differing only in
    display name address the same logical filter and should share a
    dedup state. ``enabled`` is excluded for the same reason: a rule
    going from disabled to enabled should not orphan its prior dedup
    state.

    The hash uses sha1 truncated to 16 hex chars; we don't need
    cryptographic strength here, only collision resistance across a
    realistic rule set (low double-digit count). Sorted tuples make
    the input order-independent.
    """
    payload_parts = [
        ",".join(sorted(rule.include_keywords)),
        ",".join(sorted(rule.exclude_keywords)),
        ",".join(sorted(rule.regex_patterns)),
        ",".join(sorted(rule.author_blacklist)),
        f"thr={rule.threshold:.6f}",
        f"w={rule.weight:.6f}",
        f"src={rule.source_expr.strip()}",
    ]
    payload = "|".join(payload_parts)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def compute_dedup_key(item: WatchItem, rule: WatchRule) -> str:
    """Build the composite dedup key for one (item, rule) pair."""
    rule_hash = compute_rule_hash(rule)
    if item.topic_id and item.topic_id > 0:
        identity = f"id:{item.topic_id}"
    else:
        identity = f"url:{normalize_url(item.url)}"
    return f"{item.source_key}::{identity}::{rule_hash}"


class Deduplicator:
    """In-memory dedup state with per-rule cooldown.

    Construction is cheap; tests instantiate one per scenario. In
    production the runner (P3-4) holds a long-lived instance,
    rehydrating state from the repository (P2-2) at startup.
    """

    def __init__(
        self,
        weights: WatchSettings,
        *,
        clock: Optional[callable] = None,
    ) -> None:
        self._weights = weights
        self._cooldown = timedelta(hours=weights.dedup_cooldown_hours)
        # _now() must return tz-aware UTC for arithmetic against
        # WatchItem.created_at and stored timestamps.
        self._clock = clock or (lambda: datetime.now(tz=timezone.utc))
        self._state: Dict[str, _DedupEntry] = {}

    # ----- introspection -----------------------------------------------

    def has_seen(self, item: WatchItem, rule: WatchRule) -> bool:
        return compute_dedup_key(item, rule) in self._state

    def __contains__(self, key: str) -> bool:
        return key in self._state

    def __len__(self) -> int:
        return len(self._state)

    def update_settings(self, weights: WatchSettings) -> None:
        """Apply a new watch settings snapshot to future evaluations.

        The in-memory dedup state is deliberately preserved: changing
        the cooldown should affect subsequent verdicts without causing
        already-seen topics to notify again as if the process restarted.
        """
        self._weights = weights
        self._cooldown = timedelta(hours=weights.dedup_cooldown_hours)

    # ----- core API ----------------------------------------------------

    def rehydrate(
        self,
        rows: Iterable[tuple[str, datetime, datetime]],
    ) -> int:
        """Restore dedup state from persisted hit rows.

        ``watch_hits`` is the durable source of truth across GUI
        restarts. We only need the key plus first/last timestamps to
        restore the suppression window; caller decides how aggressively
        to pre-filter stale rows.
        """
        count = 0
        for dedup_key, first_seen_at, last_seen_at in rows:
            self._state[dedup_key] = _DedupEntry(
                first_seen_at=first_seen_at,
                last_seen_at=last_seen_at,
            )
            count += 1
        return count

    def evaluate(
        self,
        item: WatchItem,
        rules: Sequence[WatchRule],
    ) -> List[DedupVerdict]:
        """Build a verdict for every rule that matched ``item``.

        Iterates over ``item.matched_rules`` and looks each name up
        in ``rules`` so callers can pass the full rule registry
        without filtering. Rules that fired but are not in ``rules``
        are skipped with a warning — that's a pipeline bug we want
        to know about, not silently drop.
        """
        rule_index = {r.name: r for r in rules}
        verdicts: List[DedupVerdict] = []
        now = self._clock()

        for rule_name in item.matched_rules:
            rule = rule_index.get(rule_name)
            if rule is None:
                logger.warning(
                    "Deduplicator: matched rule %r not in registry; skipping",
                    rule_name,
                )
                continue
            verdicts.append(self._evaluate_one(item, rule, now))
        return verdicts

    def register(self, verdict: DedupVerdict) -> None:
        """Persist a verdict's timestamps into the in-memory state.

        Splitting evaluate / register lets the caller decide whether
        a notifier failure should rewind the dedup window: register
        only after the notification succeeded so a transient push
        outage does not silence the next round.
        """
        self._state[verdict.dedup_key] = _DedupEntry(
            first_seen_at=verdict.first_seen_at,
            last_seen_at=verdict.last_seen_at,
        )

    def evaluate_and_register(
        self,
        item: WatchItem,
        rules: Sequence[WatchRule],
    ) -> List[DedupVerdict]:
        """Convenience: register every emitted verdict immediately.

        Use this when the caller does not gate registration on push
        success (e.g. tests, or runs whose notifier is fire-and-forget).
        """
        verdicts = self.evaluate(item, rules)
        for verdict in verdicts:
            self.register(verdict)
        return verdicts

    # ----- internals ---------------------------------------------------

    def _evaluate_one(
        self,
        item: WatchItem,
        rule: WatchRule,
        now: datetime,
    ) -> DedupVerdict:
        key = compute_dedup_key(item, rule)
        rule_hash = compute_rule_hash(rule)
        existing = self._state.get(key)
        if existing is None:
            return DedupVerdict(
                item=item,
                rule=rule,
                dedup_key=key,
                rule_hash=rule_hash,
                action=DedupAction.NEW,
                first_seen_at=now,
                last_seen_at=now,
            )

        elapsed = now - existing.last_seen_at
        if elapsed >= self._cooldown:
            return DedupVerdict(
                item=item,
                rule=rule,
                dedup_key=key,
                rule_hash=rule_hash,
                action=DedupAction.REFRESH,
                first_seen_at=existing.first_seen_at,
                last_seen_at=now,
            )

        return DedupVerdict(
            item=item,
            rule=rule,
            dedup_key=key,
            rule_hash=rule_hash,
            action=DedupAction.SUPPRESS,
            first_seen_at=existing.first_seen_at,
            last_seen_at=now,
        )


def should_dispatch(verdict: DedupVerdict) -> bool:
    """Return True iff a verdict should trigger notification dispatch."""
    return verdict.action != DedupAction.SUPPRESS


__all__ = [
    "DedupAction",
    "DedupVerdict",
    "Deduplicator",
    "compute_dedup_key",
    "compute_rule_hash",
    "normalize_url",
    "should_dispatch",
]
