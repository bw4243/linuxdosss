"""Batch summary + instant-push dispatcher (P2-4).

The dedup layer (P1-5) emits :class:`DedupVerdict` rows; the store
(P2-2) persists them as ``watch_hits`` with status ``pending``. This
module is the bridge between "hit is in the store" and "user got a
notification": it splits hits by score, fires high-score ones
immediately, accumulates the rest for a batch summary, and updates the
store's hit lifecycle as it goes.

Strategy (Plans.md §6 / P2-4 DoD):

- **High-score hits push immediately.** Threshold lives in
  :class:`WatchSettings.instant_push_score_threshold` (P0-1).
- **Everything else is buffered** and pushed as a single
  ``render_batch_payload`` summary on flush. The runner (P3-4) calls
  ``flush_batch`` on its batch_push_interval cadence.
- **Push content** — title, source_key, score, reasons, link — is
  built once at dispatch and reused for both instant and batch paths
  via :class:`HitSummary`.
- **State machine**: a dispatched hit transitions from ``pending`` to
  ``notified`` only after the notifier reports at least one delivered
  channel. A total-failure push leaves the hit ``pending`` so the next
  flush retries — the dedup layer's cooldown still gates duplicates.

The dispatcher is intentionally synchronous; the runner schedules it
on its watch-loop tick. Tests inject a stub Notifier so no real HTTP
ever leaves the box.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

from ai_comment_core.settings import WatchSettings

from content_watch.models import WatchItem
from content_watch.notifier import (
    HitSummary,
    Notifier,
    render_batch_payload,
    render_instant_payload,
)
from content_watch.store import WatchStore

logger = logging.getLogger(__name__)

_BATCH_BODY_CHAR_LIMIT = 1800
_DISPATCHABLE_JUDGE_STATUSES = {
    None,
    "approved",
    "fail_open_timeout",
    "fail_open_parse",
    "fail_open_api_error",
    "fail_open_unknown",
}
PushLogHook = Callable[..., None]


@dataclass
class DispatchOutcome:
    """Per-batch result reported back to the runner / GUI status panel."""

    instant_pushed: int = 0
    batch_pushed: int = 0
    instant_failed: int = 0
    batch_failed: int = 0
    skipped: int = 0
    notified_hit_ids: List[int] = field(default_factory=list)

    @property
    def total_pushed(self) -> int:
        return self.instant_pushed + self.batch_pushed

    @property
    def total_failed(self) -> int:
        return self.instant_failed + self.batch_failed


@dataclass(frozen=True)
class _PendingHit:
    """Internal shape pairing a stored hit row with its enriched item."""

    hit_id: int
    item: WatchItem
    score: float
    reasons: Tuple[str, ...]


class PushStrategy:
    """Split + dispatch pending hits across instant and batch channels."""

    def __init__(
        self,
        *,
        store: WatchStore,
        notifier: Notifier,
        settings: WatchSettings,
        push_log_hook: Optional[PushLogHook] = None,
        clock=lambda: datetime.now(tz=timezone.utc),
    ) -> None:
        self._store = store
        self._notifier = notifier
        self._settings = settings
        self._push_log_hook = push_log_hook
        self._clock = clock

    # ----- public API --------------------------------------------------

    def update_settings(self, settings: WatchSettings) -> None:
        """Apply new threshold/cadence settings to future dispatches."""
        self._settings = settings

    def update_notifier(self, notifier: Notifier) -> None:
        """Swap notifier channels without rebuilding the whole strategy."""
        self._notifier = notifier

    def dispatch_pending(self, *, max_hits: int = 200) -> DispatchOutcome:
        """Pull pending hits from the store and dispatch them.

        ``max_hits`` caps how many hits one call processes — useful so
        the watch tick does not block on a backlog. The runner can
        call repeatedly until ``DispatchOutcome.total_pushed`` is zero.
        """
        outcome = DispatchOutcome()
        pending = self._collect_pending(limit=max_hits)
        if not pending:
            return outcome

        instant, batch = self._partition(pending)

        # 1) Instant pushes — one notification per hit.
        for ph in instant:
            payload = render_instant_payload(self._to_summary(ph))
            result = self._notifier.notify(payload)
            self._record_push_result(hit_ids=(ph.hit_id,), payload_title=payload.title, result=result)
            if result.delivered_count > 0:
                outcome.instant_pushed += 1
                self._mark_notified(ph.hit_id, outcome)
            else:
                outcome.instant_failed += 1
                logger.warning(
                    "PushStrategy: instant push failed for hit_id=%d (%s)",
                    ph.hit_id,
                    ph.item.title,
                )

        # 2) Batch summary — one notification covering the rest.
        if batch:
            for chunk in self._chunk_pending_hits(batch):
                payload = render_batch_payload([self._to_summary(ph) for ph in chunk])
                result = self._notifier.notify(payload)
                self._record_push_result(
                    hit_ids=tuple(ph.hit_id for ph in chunk),
                    payload_title=payload.title,
                    result=result,
                )
                if result.delivered_count > 0:
                    outcome.batch_pushed += len(chunk)
                    for ph in chunk:
                        self._mark_notified(ph.hit_id, outcome)
                else:
                    outcome.batch_failed += len(chunk)
                    logger.warning(
                        "PushStrategy: batch push failed for %d hits",
                        len(chunk),
                    )

        return outcome

    def dispatch_one(
        self,
        *,
        hit_id: int,
        item: WatchItem,
        score: float,
        reasons: Sequence[str],
        notify_channels: Sequence[str] = (),
    ) -> DispatchOutcome:
        """Single-hit fast path used when the runner already holds the data.

        Useful when a hit is freshly written and the runner wants to
        evaluate "high score? push now" without a full pending sweep.
        """
        outcome = DispatchOutcome()
        ph = _PendingHit(
            hit_id=hit_id,
            item=item,
            score=score,
            reasons=tuple(reasons),
        )
        if score >= self._settings.instant_push_score_threshold:
            payload = render_instant_payload(self._to_summary(ph))
            channel_filter = set(notify_channels) if notify_channels else None
            result = self._notifier.notify(payload, channel_filter=channel_filter)
            self._record_push_result(hit_ids=(hit_id,), payload_title=payload.title, result=result)
            if result.delivered_count > 0:
                outcome.instant_pushed = 1
                self._mark_notified(hit_id, outcome)
            else:
                outcome.instant_failed = 1
        else:
            # Below threshold — leave as pending so the next batch
            # flush picks it up. Caller can force batch flush.
            outcome.skipped = 1
        return outcome

    # ----- internals ---------------------------------------------------

    def _collect_pending(self, *, limit: int) -> List[_PendingHit]:
        rows = self._store.list_pending_hit_dispatch_rows(limit=limit)
        out: List[_PendingHit] = []
        for hit_id, _hit, item, score, reasons in rows:
            if getattr(_hit, "judge_status", None) not in _DISPATCHABLE_JUDGE_STATUSES:
                self._store.mark_hit_skipped(hit_id)
                continue
            if score <= 0:
                # Stale hit from before a rule edit reduced its score.
                # Mark skipped so the batch sweep does not re-pick it.
                self._store.mark_hit_skipped(hit_id)
                continue
            out.append(
                _PendingHit(
                    hit_id=hit_id,
                    item=item,
                    score=score,
                    reasons=reasons,
                )
            )
        return out

    def _partition(
        self, pending: Sequence[_PendingHit]
    ) -> Tuple[List[_PendingHit], List[_PendingHit]]:
        threshold = self._settings.instant_push_score_threshold
        instant: List[_PendingHit] = []
        batch: List[_PendingHit] = []
        for ph in pending:
            if ph.score >= threshold:
                instant.append(ph)
            else:
                batch.append(ph)
        return instant, batch

    @staticmethod
    def _to_summary(ph: _PendingHit) -> HitSummary:
        return HitSummary(
            title=ph.item.title,
            url=ph.item.url,
            source_key=ph.item.source_key,
            score=ph.score,
            reasons=ph.reasons,
        )

    def _chunk_pending_hits(
        self, pending: Sequence[_PendingHit]
    ) -> List[List[_PendingHit]]:
        chunks: List[List[_PendingHit]] = []
        current: List[_PendingHit] = []
        for ph in pending:
            if not current:
                current = [ph]
                continue
            candidate = current + [ph]
            candidate_payload = render_batch_payload(
                [self._to_summary(item) for item in candidate]
            )
            if len(candidate_payload.body) <= _BATCH_BODY_CHAR_LIMIT:
                current = candidate
            else:
                chunks.append(current)
                current = [ph]
        if current:
            chunks.append(current)
        return chunks

    def _mark_notified(self, hit_id: int, outcome: DispatchOutcome) -> None:
        when = self._clock()
        if self._store.mark_hit_notified(hit_id, notified_at=when):
            outcome.notified_hit_ids.append(hit_id)

    def _record_push_result(
        self,
        *,
        hit_ids: Sequence[int],
        payload_title: str,
        result,
    ) -> None:
        if self._push_log_hook is None:
            return
        ids = tuple(hit_ids) or (None,)
        for channel_outcome in result.outcomes:
            for hit_id in ids:
                try:
                    self._push_log_hook(
                        hit_id=hit_id,
                        channel=channel_outcome.name,
                        status="delivered" if channel_outcome.delivered else "failed",
                        attempts=channel_outcome.attempts,
                        error=channel_outcome.error,
                        payload_title=payload_title,
                    )
                except Exception:  # noqa: BLE001 - observability must not break push
                    logger.exception("PushStrategy: push_log_hook failed")


__all__ = [
    "DispatchOutcome",
    "PushStrategy",
]
