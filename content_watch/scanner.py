"""Source scanner — first-pass candidate building (P1-2).

The scanner is the cheap half of the watch pipeline: it asks the
collector dispatcher for a topic list, applies a quick prefilter
(time window + first-pass rule scoring on title / author), and emits
a list of *candidates* that the second-pass pipeline (P1-4) will
enrich with body + replies.

Why two passes?

- First pass is title-only — no body/reply IO. Cheap to run on every
  topic in the source list.
- Topics that survive the first pass justify a second-pass content
  fetch (which costs real API calls / browser navigation).
- Topics blocked by the rule engine on the first pass (exclude
  keyword in title, author blacklist) drop out immediately.

The scanner produces a :class:`ScanResult` describing what happened
for one (source, run) pair so the orchestrator (P1-4 pipeline + later
P3-3 status panel) can record a faithful :class:`WatchRun`. An empty
source — zero topics returned, no errors — is *not* a failure: the
result simply has no candidates.

Not in scope here:

- Body / reply fetching → P1-4
- Dedup → P1-5
- Storage → P2
- Notification → P2-3 / P2-4
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Sequence, Tuple

from ai_comment_core.monitor_source_parser import MonitorSource
from ai_comment_core.settings import WatchSettings

from content_watch.collectors import CollectorDispatcher, CollectorFetchError
from content_watch.models import (
    WatchCollectorKind,
    WatchItem,
    WatchRule,
)
from content_watch.rules import ItemScore, score_item
from content_watch.source_scope import filter_rules_for_source, rule_applies_to_source

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScanCandidate:
    """A first-pass survivor.

    ``score_card`` carries the raw verdict so the second-pass pipeline
    (P1-4) can enrich any non-blocked signal, even if the first pass did
    not yet clear the final threshold. That keeps narrow title hits and
    broader "needs body/reply context" cases on the same path.
    """

    item: WatchItem
    score_card: ItemScore


@dataclass(frozen=True)
class ScanResult:
    """Outcome of one scan against one source.

    Attributes:
        source_key:       The :class:`MonitorSource` key that was scanned.
        collector_kind:   Which collector actually produced the items
                          (``api`` or ``gui``); the dispatcher decides
                          per-source so this is observable, not a config.
        method:           Collector-specific fetch marker (``json`` /
                          ``html`` / ``browser`` / ``failed``); pass
                          straight through from the collector for the
                          telemetry path.
        fetched:           All items returned by the collector.
        candidates:        First-pass survivors — one entry per item
                          that passed the time/rule prefilter.
        blocked_count:     Items that the rule engine actively blocked
                          (exclude keyword / author blacklist). Useful
                          for the GUI status panel; counted separately
                          from "no rule matched" zeros.
        too_old_count:     Items dropped by the time prefilter.
        error:             Set when the dispatcher raised; otherwise
                          ``None`` (an empty source is not an error).
        error_category:    Stable machine-readable failure category
                          when ``error`` is set.
    """

    source_key: str
    collector_kind: WatchCollectorKind
    method: str
    fetched: Tuple[WatchItem, ...]
    candidates: Tuple[ScanCandidate, ...]
    blocked_count: int = 0
    too_old_count: int = 0
    error: Optional[str] = None
    error_category: Optional[str] = None


class Scanner:
    """First-pass scanner for one source.

    The scanner is stateless across runs — it doesn't track which
    items were already seen. Dedup (P1-5) and persistence (P2) sit
    behind it. This keeps the scanner re-entrant and easy to unit
    test: same input topics + same rules → same candidates.
    """

    def __init__(
        self,
        dispatcher: CollectorDispatcher,
        weights: WatchSettings,
        *,
        max_age_days: Optional[float] = None,
    ) -> None:
        """Args:

        dispatcher: shared :class:`CollectorDispatcher` (P1-1).
        weights: :class:`WatchSettings` driving per-field weights and
            future scheduling knobs.
        max_age_days: drop items older than this (days). ``None``
            disables the time prefilter — useful for the first scan
            of a fresh deployment when history is empty.
        """
        self._dispatcher = dispatcher
        self._weights = weights
        self._max_age_days = max_age_days

    def update_settings(self, weights: WatchSettings) -> None:
        """Apply new scoring weights to subsequent scans."""
        self._weights = weights

    async def scan(
        self,
        source: MonitorSource,
        rules: Sequence[WatchRule],
        *,
        now: Optional[datetime] = None,
    ) -> ScanResult:
        """Run one scan against ``source`` and produce candidates.

        The ``now`` injection is for tests; production callers omit
        it and we use UTC ``datetime.now``. Empty results are not an
        error; an exception from the dispatcher *is* — we surface it
        on ``ScanResult.error`` so the runner can record it without
        the call site needing to wrap every scan in try/except.
        """
        try:
            items, method, kind = await self._dispatcher.fetch_topics(source)
        except Exception as exc:  # noqa: BLE001 — surface on result
            logger.warning(
                "Scanner: dispatcher failed for %r: %s",
                source.key,
                exc,
            )
            return ScanResult(
                source_key=source.key,
                collector_kind=self._error_collector_kind(source, exc),
                method="failed",
                fetched=(),
                candidates=(),
                error=str(exc) or exc.__class__.__name__,
                error_category=getattr(exc, "category", "unknown"),
            )

        # Detect silent fetch failure: dispatcher returned without raising
        # but method=="failed" signals all endpoints were unreachable
        # (e.g. Cloudflare challenge, cookie expiry, network error).
        if method == "failed" and not items:
            error_msg = (
                f"source fetch failed for '{source.key}' "
                "(possible cookie expiry or Cloudflare challenge)"
            )
            logger.warning("Scanner: %s", error_msg)
            return ScanResult(
                source_key=source.key,
                collector_kind=kind,
                method="failed",
                fetched=(),
                candidates=(),
                error=error_msg,
                error_category="unknown",
            )

        candidates: List[ScanCandidate] = []
        blocked = 0
        too_old = 0
        cutoff = self._cutoff(now)
        active_rules = [
            rule
            for rule in filter_rules_for_source(rules, source)
            if rule.enabled
        ]

        for item in items:
            # Time prefilter is the cheapest possible drop — do it
            # first so we don't even score noisy old topics.
            if cutoff is not None and item.created_at < cutoff:
                too_old += 1
                continue

            verdict = score_item(active_rules, item, self._weights)
            if verdict.blocked_by is not None:
                blocked += 1
                continue
            if verdict.signal_score <= 0:
                # No positive signal at all — not worth a body fetch.
                # Near-misses stay alive so the second pass can enrich
                # them with body / reply context and tighten the final
                # match decision.
                continue
            candidates.append(ScanCandidate(item=item, score_card=verdict))

        return ScanResult(
            source_key=source.key,
            collector_kind=kind,
            method=method,
            fetched=tuple(items),
            candidates=tuple(candidates),
            blocked_count=blocked,
            too_old_count=too_old,
            error=None,
        )

    # ----- internals ----------------------------------------------------

    def _cutoff(self, now: Optional[datetime]) -> Optional[datetime]:
        if self._max_age_days is None:
            return None
        anchor = now or datetime.now(tz=timezone.utc)
        if anchor.tzinfo is None:
            # Defensively coerce to UTC — naive datetimes from a
            # caller would silently compare wrong against tz-aware
            # WatchItem.created_at.
            anchor = anchor.replace(tzinfo=timezone.utc)
        return anchor - timedelta(days=self._max_age_days)

    @staticmethod
    def _rule_applies_to_source(rule: WatchRule, source: MonitorSource) -> bool:
        return rule_applies_to_source(rule, source)

    def _error_collector_kind(
        self,
        source: MonitorSource,
        error: BaseException,
    ) -> WatchCollectorKind:
        if isinstance(error, CollectorFetchError):
            return error.collector_kind
        return self._dispatcher.get_collector(source).KIND


__all__ = ["Scanner", "ScanResult", "ScanCandidate"]
