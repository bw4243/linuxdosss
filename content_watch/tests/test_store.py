"""Tests for ``content_watch.store.WatchStore`` (P2-2).

Covers:
  - rule upsert / list / delete round-trip
  - run record / list_recent_runs ordering
  - item upsert (insert + on-conflict update preserves first_seen_at)
  - hit recording for NEW / REFRESH / SUPPRESS dedup verdicts
  - list_pending_hits + mark_hit_notified state machine
  - bulk paths return correct ids in input order
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from content_watch.dedup import (  # noqa: E402
    DedupAction,
    DedupVerdict,
    compute_dedup_key,
    compute_rule_hash,
)
from content_watch.models import WatchItem, WatchRule, WatchRun  # noqa: E402
from content_watch.store import WatchStore, WatchStoreError  # noqa: E402


def _utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def _make_rule(name: str = "rule-1", **overrides) -> WatchRule:
    base = dict(
        name=name,
        enabled=True,
        source_expr="latest",
        include_keywords=("foo", "bar"),
        exclude_keywords=("spam",),
        regex_patterns=(r"\bfoo\b",),
        author_blacklist=("evil",),
        threshold=1.5,
        weight=2.0,
    )
    base.update(overrides)
    return WatchRule(**base)


def _make_item(topic_id: int = 1, source_key: str = "latest", **overrides) -> WatchItem:
    base = dict(
        topic_id=topic_id,
        source_key=source_key,
        title=f"hello {topic_id}",
        url=f"https://forum.example/t/{topic_id}",
        author="alice",
        created_at=_utc(2026, 5, 4, 10, 0),
        excerpt="excerpt body",
        matched_rules=("rule-1",),
        score=2.5,
    )
    base.update(overrides)
    return WatchItem(**base)


def _make_verdict(item: WatchItem, rule: WatchRule, action: DedupAction,
                  *, first_seen: datetime, last_seen: datetime) -> DedupVerdict:
    return DedupVerdict(
        item=item,
        rule=rule,
        dedup_key=compute_dedup_key(item, rule),
        rule_hash=compute_rule_hash(rule),
        action=action,
        first_seen_at=first_seen,
        last_seen_at=last_seen,
    )


class _StoreCase(unittest.TestCase):
    """Spins up a temp on-disk store via the migrator."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix="_p22.db")
        os.close(fd)
        migrations_dir = os.path.join(_REPO_ROOT, "ai_comment_core", "migrations")
        self.store = WatchStore(self.db_path, migrations_dir=migrations_dir)

    def tearDown(self) -> None:
        self.store.close()
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)


class TestStoreRules(_StoreCase):
    def test_upsert_inserts_and_returns_id(self) -> None:
        rule = _make_rule()
        rid = self.store.upsert_rule(rule)
        self.assertGreater(rid, 0)
        loaded = self.store.get_rule_by_name("rule-1")
        self.assertIsNotNone(loaded)
        assert loaded is not None
        self.assertEqual(loaded.name, "rule-1")
        self.assertEqual(loaded.include_keywords, ("foo", "bar"))
        self.assertEqual(loaded.exclude_keywords, ("spam",))
        self.assertAlmostEqual(loaded.threshold, 1.5)
        self.assertTrue(loaded.enabled)

    def test_upsert_updates_existing(self) -> None:
        original = _make_rule()
        first_id = self.store.upsert_rule(original)
        updated = _make_rule(threshold=3.0, enabled=False, weight=5.5)
        second_id = self.store.upsert_rule(updated)
        self.assertEqual(first_id, second_id)
        loaded = self.store.get_rule_by_name("rule-1")
        assert loaded is not None
        self.assertAlmostEqual(loaded.threshold, 3.0)
        self.assertAlmostEqual(loaded.weight, 5.5)
        self.assertFalse(loaded.enabled)

    def test_list_rules_enabled_only(self) -> None:
        self.store.upsert_rule(_make_rule("a", enabled=True))
        self.store.upsert_rule(_make_rule("b", enabled=False))
        all_rules = self.store.list_rules()
        enabled_only = self.store.list_rules(enabled_only=True)
        self.assertEqual({r.name for r in all_rules}, {"a", "b"})
        self.assertEqual({r.name for r in enabled_only}, {"a"})

    def test_delete_rule(self) -> None:
        self.store.upsert_rule(_make_rule("doomed"))
        self.assertTrue(self.store.delete_rule("doomed"))
        self.assertIsNone(self.store.get_rule_by_name("doomed"))
        self.assertFalse(self.store.delete_rule("doomed"))


class TestStoreRuns(_StoreCase):
    def test_record_and_list_recent_runs(self) -> None:
        runs = [
            WatchRun(
                run_at=_utc(2026, 5, 4, 10, 0),
                source_key="latest",
                collector="api",
                fetched_count=10,
                hit_count=2,
                notify_count=1,
            ),
            WatchRun(
                run_at=_utc(2026, 5, 4, 11, 0),
                source_key="latest",
                collector="api",
                fetched_count=12,
                hit_count=3,
                notify_count=2,
            ),
            WatchRun(
                run_at=_utc(2026, 5, 4, 9, 0),
                source_key="tag:foo",
                collector="gui",
                fetched_count=5,
                hit_count=0,
                notify_count=0,
                error="boom",
            ),
        ]
        for run in runs:
            self.store.record_run(run)

        latest = self.store.list_recent_runs(limit=10)
        self.assertEqual(latest[0].run_at, _utc(2026, 5, 4, 11, 0))
        self.assertEqual(latest[-1].run_at, _utc(2026, 5, 4, 9, 0))

        per_source = self.store.list_recent_runs(source_key="latest")
        self.assertTrue(all(r.source_key == "latest" for r in per_source))


class TestStoreItems(_StoreCase):
    def test_upsert_inserts(self) -> None:
        item = _make_item()
        item_id = self.store.upsert_item(item)
        self.assertGreater(item_id, 0)
        loaded = self.store.get_item(item_id)
        assert loaded is not None
        self.assertEqual(loaded.topic_id, 1)
        self.assertEqual(loaded.matched_rules, ("rule-1",))
        self.assertAlmostEqual(loaded.score, 2.5)

    def test_upsert_conflict_preserves_first_seen(self) -> None:
        item = _make_item()
        first_id = self.store.upsert_item(item)
        bumped = _make_item(score=9.0, title="updated title")
        second_id = self.store.upsert_item(bumped)
        self.assertEqual(first_id, second_id)
        loaded = self.store.get_item(first_id)
        assert loaded is not None
        self.assertAlmostEqual(loaded.score, 9.0)
        self.assertEqual(loaded.title, "updated title")

    def test_bulk_upsert_returns_ids_in_order(self) -> None:
        items = [_make_item(topic_id=i) for i in (1, 2, 3)]
        ids = self.store.bulk_upsert_items(items)
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(set(ids)), 3)
        # Each id resolves back to the right topic_id.
        for tid, rid in zip([1, 2, 3], ids):
            loaded = self.store.get_item(rid)
            assert loaded is not None
            self.assertEqual(loaded.topic_id, tid)


class TestStoreHits(_StoreCase):
    def setUp(self) -> None:
        super().setUp()
        self.rule = _make_rule()
        self.store.upsert_rule(self.rule)
        self.item = _make_item()
        self.item_id = self.store.upsert_item(self.item)

    def test_record_new_hit_inserts(self) -> None:
        verdict = _make_verdict(
            self.item, self.rule, DedupAction.NEW,
            first_seen=_utc(2026, 5, 4, 10, 0),
            last_seen=_utc(2026, 5, 4, 10, 0),
        )
        hit_id = self.store.record_hit(
            verdict, item_id=self.item_id, score=2.5, reasons=("title:foo",)
        )
        self.assertGreater(hit_id, 0)
        round_trip = self.store.get_hit_by_dedup_key(verdict.dedup_key)
        assert round_trip is not None
        self.assertEqual(round_trip.status, "pending")
        self.assertIsNone(round_trip.notified_at)

    def test_record_refresh_resets_status_to_pending(self) -> None:
        first_seen = _utc(2026, 5, 4, 10, 0)
        verdict_new = _make_verdict(
            self.item, self.rule, DedupAction.NEW,
            first_seen=first_seen, last_seen=first_seen,
        )
        hit_id = self.store.record_hit(
            verdict_new, item_id=self.item_id, score=2.0, reasons=("a",)
        )
        # mark notified, then refresh — status should drop back to pending
        self.assertTrue(self.store.mark_hit_notified(hit_id))
        before = self.store.get_hit_by_dedup_key(verdict_new.dedup_key)
        assert before is not None
        self.assertEqual(before.status, "notified")

        later = first_seen + timedelta(hours=48)
        verdict_refresh = _make_verdict(
            self.item, self.rule, DedupAction.REFRESH,
            first_seen=first_seen, last_seen=later,
        )
        same_id = self.store.record_hit(
            verdict_refresh, item_id=self.item_id, score=3.0, reasons=("b",)
        )
        self.assertEqual(same_id, hit_id)
        after = self.store.get_hit_by_dedup_key(verdict_refresh.dedup_key)
        assert after is not None
        self.assertEqual(after.status, "pending")
        self.assertEqual(after.last_seen_at, later)

    def test_record_suppress_does_not_reset_status(self) -> None:
        first_seen = _utc(2026, 5, 4, 10, 0)
        verdict_new = _make_verdict(
            self.item, self.rule, DedupAction.NEW,
            first_seen=first_seen, last_seen=first_seen,
        )
        hit_id = self.store.record_hit(
            verdict_new, item_id=self.item_id, score=2.0, reasons=("a",)
        )
        self.store.mark_hit_notified(hit_id)
        verdict_suppress = _make_verdict(
            self.item, self.rule, DedupAction.SUPPRESS,
            first_seen=first_seen, last_seen=first_seen + timedelta(minutes=30),
        )
        self.store.record_hit(
            verdict_suppress, item_id=self.item_id, score=2.5, reasons=("c",)
        )
        after = self.store.get_hit_by_dedup_key(verdict_suppress.dedup_key)
        assert after is not None
        self.assertEqual(after.status, "notified")  # NOT reset

    def test_list_pending_hits_returns_pairs_oldest_first(self) -> None:
        first_seen = _utc(2026, 5, 4, 10, 0)
        verdict = _make_verdict(
            self.item, self.rule, DedupAction.NEW,
            first_seen=first_seen, last_seen=first_seen,
        )
        self.store.record_hit(
            verdict, item_id=self.item_id, score=4.0, reasons=("hot",)
        )

        # Add a second item + hit, with later last_seen_at so it should sort second.
        item2 = _make_item(topic_id=2)
        item2_id = self.store.upsert_item(item2)
        verdict2 = _make_verdict(
            item2, self.rule, DedupAction.NEW,
            first_seen=first_seen + timedelta(minutes=5),
            last_seen=first_seen + timedelta(minutes=5),
        )
        self.store.record_hit(
            verdict2, item_id=item2_id, score=4.0, reasons=("hot",)
        )

        pending = self.store.list_pending_hits()
        self.assertEqual(len(pending), 2)
        self.assertEqual(pending[0][1].topic_id, 1)
        self.assertEqual(pending[1][1].topic_id, 2)

    def test_mark_hit_skipped_excludes_from_pending(self) -> None:
        verdict = _make_verdict(
            self.item, self.rule, DedupAction.NEW,
            first_seen=_utc(2026, 5, 4, 10, 0),
            last_seen=_utc(2026, 5, 4, 10, 0),
        )
        hit_id = self.store.record_hit(
            verdict, item_id=self.item_id, score=2.0, reasons=("a",)
        )
        self.assertTrue(self.store.mark_hit_skipped(hit_id))
        self.assertEqual(self.store.list_pending_hits(), [])

    def test_invalid_status_rejected(self) -> None:
        verdict = _make_verdict(
            self.item, self.rule, DedupAction.NEW,
            first_seen=_utc(2026, 5, 4, 10, 0),
            last_seen=_utc(2026, 5, 4, 10, 0),
        )
        with self.assertRaises(WatchStoreError):
            self.store.record_hit(
                verdict,
                item_id=self.item_id,
                status="bogus",  # type: ignore[arg-type]
            )


class TestInMemoryStore(unittest.TestCase):
    """:memory: should bootstrap directly without going through the migrator."""

    def test_in_memory_round_trip(self) -> None:
        store = WatchStore(":memory:")
        try:
            rule = _make_rule()
            store.upsert_rule(rule)
            self.assertEqual(len(store.list_rules()), 1)
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
