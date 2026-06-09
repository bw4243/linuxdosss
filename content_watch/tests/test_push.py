"""Integration tests for the P2-4 batch + instant push strategy.

Wires the real ``WatchStore``, ``Notifier``, and ``PushStrategy``
together with stub channels so we can assert the full happy path
without touching network.

Covers DoD ≥1 integration test (we ship multiple to lock the contract):

- High-score hits push instantly; low-score hits batch.
- Batch payload contains every below-threshold hit.
- Instant payload contains title / source / score / reasons / link.
- Successful pushes flip ``watch_hits.status`` from pending to notified.
- Failed pushes leave hits as pending (so the next flush retries).
- ``dispatch_one`` fast path mirrors the same threshold contract.
"""

from __future__ import annotations

import os
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from typing import List

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from ai_comment_core.settings import WatchSettings  # noqa: E402

from content_watch.dedup import (  # noqa: E402
    DedupAction,
    DedupVerdict,
    compute_dedup_key,
    compute_rule_hash,
)
from content_watch.models import WatchItem, WatchRule  # noqa: E402
from content_watch.notifier import (  # noqa: E402
    Notifier,
    NotifierTransportError,
    NotifyChannel,
    NotifyPayload,
)
from content_watch.push import DispatchOutcome, PushStrategy  # noqa: E402
from content_watch.store import WatchStore  # noqa: E402


# ---------------------------------------------------------------------------
# Test channel
# ---------------------------------------------------------------------------


class _RecordingChannel(NotifyChannel):
    name = "recording"

    def __init__(self, *, fail: bool = False) -> None:
        self._fail = fail
        self.payloads: List[NotifyPayload] = []

    def is_available(self) -> bool:
        return True

    def send(self, payload: NotifyPayload) -> None:
        self.payloads.append(payload)
        if self._fail:
            raise NotifierTransportError("forced fail in test")


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------


def _utc(year: int, month: int, day: int, hour: int = 0) -> datetime:
    return datetime(year, month, day, hour, tzinfo=timezone.utc)


def _make_settings(threshold: float = 5.0) -> WatchSettings:
    return WatchSettings(
        scan_interval_minutes=10,
        batch_push_interval_minutes=30,
        max_replies_per_topic=20,
        dedup_cooldown_hours=24.0,
        score_title_weight=2.0,
        score_body_weight=1.0,
        score_reply_weight=0.5,
        score_author_weight=0.0,
        downgrade_failure_threshold=3,
        downgrade_retry_minutes=30,
        instant_push_score_threshold=threshold,
        generic_keywords=("gpt", "ai"),
        generic_keyword_floor=4.0,
        llm_batch_size=5,
        llm_cache_ttl_hours=24.0,
        llm_daily_token_budget=0,
        llm_marginal_only=False,
        llm_marginal_band=2.0,
        judge_system_prompt="你是论坛帖子相关性审查器，只返回 JSON 数组。",
        judge_user_prompt_template="",
        eval_sample_limit=20,
    )


def _make_rule() -> WatchRule:
    return WatchRule(
        name="rule-1",
        enabled=True,
        source_expr="latest",
        include_keywords=("foo",),
        threshold=1.0,
        weight=1.0,
    )


def _make_item(topic_id: int, *, score: float = 1.0, title: str = "t") -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title=f"{title}-{topic_id}",
        url=f"https://forum.example/t/{topic_id}",
        author="alice",
        created_at=_utc(2026, 5, 4, 10),
        excerpt="excerpt",
        matched_rules=("rule-1",),
        score=score,
    )


def _make_verdict(item: WatchItem, rule: WatchRule) -> DedupVerdict:
    return DedupVerdict(
        item=item,
        rule=rule,
        dedup_key=compute_dedup_key(item, rule),
        rule_hash=compute_rule_hash(rule),
        action=DedupAction.NEW,
        first_seen_at=_utc(2026, 5, 4, 10),
        last_seen_at=_utc(2026, 5, 4, 10),
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


class _PushCase(unittest.TestCase):
    """Spins up an in-memory store + notifier + strategy."""

    def setUp(self) -> None:
        self.store = WatchStore(":memory:")
        self.rule = _make_rule()
        self.store.upsert_rule(self.rule)

        self.channel = _RecordingChannel()
        self.notifier = Notifier([self.channel], max_attempts=1, sleep=lambda _s: None)

        self.settings = _make_settings(threshold=5.0)
        self.strategy = PushStrategy(
            store=self.store,
            notifier=self.notifier,
            settings=self.settings,
            clock=lambda: _utc(2026, 5, 4, 12),
        )

    def tearDown(self) -> None:
        self.store.close()

    def _seed_hit(self, item: WatchItem, *, score: float, reasons=("kw",)) -> int:
        item_id = self.store.upsert_item(item)
        verdict = _make_verdict(item, self.rule)
        return self.store.record_hit(
            verdict, item_id=item_id, score=score, reasons=reasons
        )


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


class TestDispatchPending(_PushCase):
    def test_high_score_instant_low_score_batch(self) -> None:
        # 1 instant (score >= 5.0) and 2 below threshold for batch.
        self._seed_hit(
            _make_item(1, score=8.0, title="hot"),
            score=8.0, reasons=("title:hot", "weight:2.0"),
        )
        self._seed_hit(
            _make_item(2, score=2.0, title="meh"),
            score=2.0, reasons=("title:meh",),
        )
        self._seed_hit(
            _make_item(3, score=3.0, title="ok"),
            score=3.0, reasons=("title:ok",),
        )

        outcome = self.strategy.dispatch_pending()

        self.assertEqual(outcome.instant_pushed, 1)
        self.assertEqual(outcome.batch_pushed, 2)
        self.assertEqual(outcome.total_failed, 0)
        # 1 instant payload + 1 batch payload = 2 sends total.
        self.assertEqual(len(self.channel.payloads), 2)

        # First send is the instant push.
        instant = next(p for p in self.channel.payloads if not p.is_batch)
        self.assertIn("hot-1", instant.body)
        self.assertIn("https://forum.example/t/1", instant.body)
        self.assertIn("8.00", instant.body)
        self.assertIn("title:hot", instant.body)
        self.assertIn("latest", instant.body)

        # Second is the batch summary.
        batch = next(p for p in self.channel.payloads if p.is_batch)
        self.assertIn("命中 2 条", batch.body)
        self.assertIn("meh-2", batch.body)
        self.assertIn("ok-3", batch.body)

    def test_large_batch_is_split_to_stay_under_message_limit(self) -> None:
        for tid in range(1, 21):
            self._seed_hit(
                _make_item(
                    tid,
                    score=1.0,
                    title="x" * 80,
                ),
                score=1.0,
                reasons=("reason-" + ("y" * 80), "reason2-" + ("z" * 80), "reason3-" + ("w" * 80)),
            )

        outcome = self.strategy.dispatch_pending()

        self.assertEqual(outcome.batch_pushed, 20)
        self.assertGreater(len(self.channel.payloads), 1)
        self.assertTrue(all(p.is_batch for p in self.channel.payloads))
        self.assertTrue(all(len(p.body) <= 2000 for p in self.channel.payloads))
        self.assertEqual(self.store.list_pending_hits(), [])

    def test_successful_push_marks_hits_notified(self) -> None:
        hit_id = self._seed_hit(_make_item(1, score=7.0), score=7.0)
        self.strategy.dispatch_pending()
        # Pending list should now be empty.
        self.assertEqual(self.store.list_pending_hits(), [])

    def test_failed_push_leaves_hits_pending(self) -> None:
        # Replace the channel with one that always fails.
        failing = _RecordingChannel(fail=True)
        notifier = Notifier([failing], max_attempts=1, sleep=lambda _s: None)
        strategy = PushStrategy(
            store=self.store, notifier=notifier, settings=self.settings,
        )

        self._seed_hit(_make_item(1, score=8.0), score=8.0)
        outcome = strategy.dispatch_pending()
        self.assertEqual(outcome.instant_pushed, 0)
        self.assertEqual(outcome.instant_failed, 1)
        # Still pending — the next flush will retry.
        self.assertEqual(len(self.store.list_pending_hits()), 1)

    def test_only_low_score_results_in_batch_only(self) -> None:
        for tid in (1, 2):
            self._seed_hit(_make_item(tid, score=1.0), score=1.0)
        outcome = self.strategy.dispatch_pending()
        self.assertEqual(outcome.instant_pushed, 0)
        self.assertEqual(outcome.batch_pushed, 2)
        self.assertEqual(len(self.channel.payloads), 1)
        self.assertTrue(self.channel.payloads[0].is_batch)

    def test_only_high_score_results_in_instants_only(self) -> None:
        for tid in (1, 2, 3):
            self._seed_hit(_make_item(tid, score=9.0), score=9.0)
        outcome = self.strategy.dispatch_pending()
        self.assertEqual(outcome.instant_pushed, 3)
        self.assertEqual(outcome.batch_pushed, 0)
        self.assertEqual(len(self.channel.payloads), 3)
        self.assertTrue(all(not p.is_batch for p in self.channel.payloads))

    def test_no_pending_returns_zero_outcome(self) -> None:
        outcome = self.strategy.dispatch_pending()
        self.assertEqual(outcome.total_pushed, 0)
        self.assertEqual(outcome.total_failed, 0)
        self.assertEqual(self.channel.payloads, [])


class TestDispatchOne(_PushCase):
    def test_high_score_pushes_instantly(self) -> None:
        item = _make_item(1, score=9.0)
        item_id = self.store.upsert_item(item)
        verdict = _make_verdict(item, self.rule)
        hit_id = self.store.record_hit(
            verdict, item_id=item_id, score=9.0, reasons=("kw",),
        )

        outcome = self.strategy.dispatch_one(
            hit_id=hit_id, item=item, score=9.0, reasons=("kw",),
        )
        self.assertEqual(outcome.instant_pushed, 1)
        self.assertEqual(len(self.channel.payloads), 1)
        self.assertFalse(self.channel.payloads[0].is_batch)
        self.assertEqual(self.store.list_pending_hits(), [])

    def test_low_score_skips_for_batch(self) -> None:
        item = _make_item(1, score=2.0)
        item_id = self.store.upsert_item(item)
        verdict = _make_verdict(item, self.rule)
        hit_id = self.store.record_hit(
            verdict, item_id=item_id, score=2.0, reasons=("kw",),
        )
        outcome = self.strategy.dispatch_one(
            hit_id=hit_id, item=item, score=2.0, reasons=("kw",),
        )
        self.assertEqual(outcome.instant_pushed, 0)
        self.assertEqual(outcome.skipped, 1)
        self.assertEqual(self.channel.payloads, [])
        # Still pending — it'll be picked up by the batch flush.
        self.assertEqual(len(self.store.list_pending_hits()), 1)


class TestDispatchPolicyGuards(_PushCase):
    """Tests for dispatch-policy hardening (05-08-watch-dispatch-policy)."""

    def test_zero_score_pending_hit_is_skipped(self) -> None:
        """A stale pending hit with score=0 should not be dispatched."""
        self._seed_hit(_make_item(99, score=0.0, title="stale"), score=0.0)
        outcome = self.strategy.dispatch_pending()
        self.assertEqual(outcome.total_pushed, 0)
        self.assertEqual(outcome.skipped, 0)
        self.assertEqual(self.channel.payloads, [])
        # The hit should have been marked skipped, not left pending.
        self.assertEqual(len(self.store.list_pending_hits()), 0)

    def test_skipped_no_content_pending_hit_is_not_dispatched(self) -> None:
        """A stale no-content semantic hit should be drained, not pushed."""
        hit_id = self._seed_hit(
            _make_item(100, score=8.0, title="no content"),
            score=8.0,
        )
        self.store.set_hit_judge_status(
            hit_id,
            status="skipped_no_content",
            confidence=1.0,
            reason="no content; skipped semantic judge",
        )

        outcome = self.strategy.dispatch_pending()

        self.assertEqual(outcome.total_pushed, 0)
        self.assertEqual(outcome.total_failed, 0)
        self.assertEqual(self.channel.payloads, [])
        self.assertEqual(self.store.list_pending_hits(), [])
        hit_row = self.store.get_hit_by_dedup_key(
            compute_dedup_key(_make_item(100, score=8.0, title="no content"), self.rule)
        )
        self.assertIsNotNone(hit_row)
        self.assertEqual(hit_row.status, "skipped")

    def test_rejected_pending_hit_is_not_dispatched(self) -> None:
        """A stale LLM-rejected pending hit should be drained, not pushed."""
        item = _make_item(101, score=8.0, title="rejected")
        hit_id = self._seed_hit(item, score=8.0)
        self.store.set_hit_judge_status(
            hit_id,
            status="rejected",
            confidence=0.2,
            reason="not relevant",
        )

        outcome = self.strategy.dispatch_pending()

        self.assertEqual(outcome.total_pushed, 0)
        self.assertEqual(outcome.total_failed, 0)
        self.assertEqual(self.channel.payloads, [])
        self.assertEqual(self.store.list_pending_hits(), [])
        hit_row = self.store.get_hit_by_dedup_key(compute_dedup_key(item, self.rule))
        self.assertIsNotNone(hit_row)
        self.assertEqual(hit_row.status, "skipped")

    def test_suppress_verdict_new_row_inserted_as_skipped(self) -> None:
        """A SUPPRESS verdict with no pre-existing row stores as 'skipped',
        not 'pending', so the batch sweep never picks it up."""
        item = _make_item(50, score=3.0, title="suppressed")
        rule = self.rule
        verdict = DedupVerdict(
            item=item,
            rule=rule,
            dedup_key=compute_dedup_key(item, rule),
            rule_hash=compute_rule_hash(rule),
            action=DedupAction.SUPPRESS,
            first_seen_at=_utc(2026, 5, 4, 10),
            last_seen_at=_utc(2026, 5, 4, 10),
        )
        item_id = self.store.upsert_item(item)
        self.store.record_hit(verdict, item_id=item_id, score=3.0, reasons=("kw",))
        # Should NOT appear in pending hits.
        self.assertEqual(self.store.list_pending_hits(), [])
        # Verify the hit exists but is skipped.
        hit_row = self.store.get_hit_by_dedup_key(verdict.dedup_key)
        self.assertIsNotNone(hit_row)
        self.assertEqual(hit_row.status, "skipped")


if __name__ == "__main__":
    unittest.main()
