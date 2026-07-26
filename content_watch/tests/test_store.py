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
from content_watch.rules import Reason  # noqa: E402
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

    def test_upsert_records_rule_history_snapshots(self) -> None:
        original = _make_rule(threshold=1.5, weight=2.0)
        updated = _make_rule(threshold=3.0, weight=5.5, enabled=False)

        self.store.upsert_rule(original)
        self.store.upsert_rule(updated)

        versions = self.store.list_rule_versions("rule-1", limit=10)
        self.assertEqual(len(versions), 2)
        self.assertEqual([version.event for version in versions], ["save", "save"])
        self.assertAlmostEqual(versions[0].rule.threshold, 3.0)
        self.assertAlmostEqual(versions[0].rule.weight, 5.5)
        self.assertFalse(versions[0].rule.enabled)
        self.assertAlmostEqual(versions[1].rule.threshold, 1.5)
        self.assertAlmostEqual(versions[1].rule.weight, 2.0)
        self.assertTrue(versions[1].rule.enabled)

    def test_delete_rule_records_delete_snapshot(self) -> None:
        doomed = _make_rule("doomed", include_keywords=("foo", "bar"))
        self.store.upsert_rule(doomed)

        self.assertTrue(self.store.delete_rule("doomed"))

        versions = self.store.list_rule_versions("doomed", limit=10)
        self.assertEqual([version.event for version in versions], ["delete", "save"])
        self.assertEqual(versions[0].rule.include_keywords, ("foo", "bar"))

    def test_rollback_rule_version_restores_previous_snapshot(self) -> None:
        original = _make_rule(threshold=1.5, exclude_keywords=("spam",))
        updated = _make_rule(threshold=4.0, exclude_keywords=("spam", "promo"))
        self.store.upsert_rule(original)
        self.store.upsert_rule(updated)

        versions = self.store.list_rule_versions("rule-1", limit=10)
        restored = self.store.rollback_rule_version(versions[-1].id)

        self.assertAlmostEqual(restored.threshold, 1.5)
        self.assertEqual(restored.exclude_keywords, ("spam",))

        loaded = self.store.get_rule_by_name("rule-1")
        assert loaded is not None
        self.assertAlmostEqual(loaded.threshold, 1.5)
        self.assertEqual(loaded.exclude_keywords, ("spam",))

        history = self.store.list_rule_versions("rule-1", limit=10)
        self.assertEqual(history[0].event, "rollback")
        self.assertAlmostEqual(history[0].rule.threshold, 1.5)

    def test_list_rule_version_summaries_includes_hit_telemetry(self) -> None:
        first = _make_rule(threshold=1.5, weight=2.0)
        second = _make_rule(threshold=3.0, weight=5.0, enabled=False)
        self.store.upsert_rule(first)
        item1 = _make_item(topic_id=1)
        item1_id = self.store.upsert_item(item1)
        verdict1 = _make_verdict(
            item1,
            first,
            DedupAction.NEW,
            first_seen=_utc(2026, 5, 4, 10, 0),
            last_seen=_utc(2026, 5, 4, 10, 0),
        )
        hit1 = self.store.record_hit(
            verdict1,
            item_id=item1_id,
            score=2.0,
            reasons=("title:foo",),
        )
        self.store.mark_hit_notified(hit1)

        self.store.upsert_rule(second)
        item2 = _make_item(topic_id=2)
        item2_id = self.store.upsert_item(item2)
        verdict2 = _make_verdict(
            item2,
            second,
            DedupAction.NEW,
            first_seen=_utc(2026, 5, 4, 11, 0),
            last_seen=_utc(2026, 5, 4, 11, 0),
        )
        hit2 = self.store.record_hit(
            verdict2,
            item_id=item2_id,
            score=4.0,
            reasons=("title:foo",),
        )
        self.store.mark_hit_skipped(hit2)

        versions = self.store.list_rule_version_summaries("rule-1", limit=10)
        self.assertEqual(len(versions), 2)
        self.assertEqual(versions[0].hits_total, 1)
        self.assertEqual(versions[0].skipped_count, 1)
        self.assertEqual(versions[1].hits_total, 1)
        self.assertEqual(versions[1].notified_count, 1)


class TestStoreAuthorAllowlist(_StoreCase):
    def test_author_allowlist_crud_round_trip(self) -> None:
        verified_at = _utc(2026, 6, 30, 10, 0)

        entry_id = self.store.upsert_author_allowlist_entry(
            username="Alice",
            user_id=42,
            enabled=True,
            note="core maintainer",
            verified_at=verified_at,
        )

        rows = self.store.list_author_allowlist_entries()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], entry_id)
        self.assertEqual(rows[0]["username"], "Alice")
        self.assertEqual(rows[0]["username_normalized"], "alice")
        self.assertEqual(rows[0]["user_id"], 42)
        self.assertTrue(rows[0]["enabled"])
        self.assertEqual(rows[0]["note"], "core maintainer")
        self.assertEqual(rows[0]["last_verified_at"], verified_at.isoformat())

        self.assertTrue(
            self.store.update_author_allowlist_entry(
                entry_id,
                username="AliceNew",
                user_id=42,
                enabled=False,
                note="renamed",
                verified_at=verified_at,
            )
        )

        updated = self.store.get_author_allowlist_entry(entry_id)
        assert updated is not None
        self.assertEqual(updated["username"], "AliceNew")
        self.assertEqual(updated["username_normalized"], "alicenew")
        self.assertFalse(updated["enabled"])
        self.assertEqual(updated["note"], "renamed")

        self.assertTrue(self.store.delete_author_allowlist_entry(entry_id))
        self.assertIsNone(self.store.get_author_allowlist_entry(entry_id))
        self.assertFalse(self.store.delete_author_allowlist_entry(entry_id))

    def test_author_allowlist_enabled_only(self) -> None:
        verified_at = _utc(2026, 6, 30, 10, 0)
        self.store.upsert_author_allowlist_entry(
            username="Alice",
            user_id=42,
            enabled=True,
            note="",
            verified_at=verified_at,
        )
        self.store.upsert_author_allowlist_entry(
            username="Bob",
            user_id=43,
            enabled=False,
            note="",
            verified_at=verified_at,
        )

        rows = self.store.list_author_allowlist_entries(enabled_only=True)

        self.assertEqual([row["username"] for row in rows], ["Alice"])

    def test_author_allowlist_rejects_invalid_identity(self) -> None:
        with self.assertRaises(WatchStoreError):
            self.store.upsert_author_allowlist_entry(
                username="",
                user_id=42,
                enabled=True,
                note="",
                verified_at=_utc(2026, 6, 30, 10, 0),
            )

        with self.assertRaises(WatchStoreError):
            self.store.upsert_author_allowlist_entry(
                username="Alice",
                user_id=0,
                enabled=True,
                note="",
                verified_at=_utc(2026, 6, 30, 10, 0),
            )


class TestStoreRuleSummaries(_StoreCase):
    def test_list_rule_summaries_orders_and_counts(self) -> None:
        hot = _make_rule("hot", include_keywords=("foo",))
        warm = _make_rule("warm", include_keywords=("bar",))
        idle = _make_rule("idle", include_keywords=("baz",))
        for rule in (hot, warm, idle):
            self.store.upsert_rule(rule)

        def _record(rule: WatchRule, topic_id: int, *, source_key: str) -> int:
            item = _make_item(topic_id=topic_id, source_key=source_key, matched_rules=(rule.name,))
            item_id = self.store.upsert_item(item)
            verdict = _make_verdict(
                item,
                rule,
                DedupAction.NEW,
                first_seen=_utc(2026, 5, 4, 10, 0),
                last_seen=_utc(2026, 5, 4, 10, 0),
            )
            return self.store.record_hit(
                verdict,
                item_id=item_id,
                score=2.0,
                reasons=("title:foo",),
            )

        pending_id = _record(hot, 1, source_key="latest")
        notified_id = _record(hot, 2, source_key="latest")
        skipped_id = _record(hot, 3, source_key="latest")
        self.store.mark_hit_notified(notified_id)
        self.store.mark_hit_skipped(skipped_id)
        _record(warm, 4, source_key="tag:foo")

        summaries = self.store.list_rule_summaries(limit=10)
        self.assertEqual([summary.rule_name for summary in summaries[:2]], ["hot", "warm"])

        hot_summary = next(summary for summary in summaries if summary.rule_name == "hot")
        self.assertEqual(hot_summary.hits_total, 3)
        self.assertEqual(hot_summary.pending_count, 1)
        self.assertEqual(hot_summary.notified_count, 1)
        self.assertEqual(hot_summary.skipped_count, 1)
        self.assertIsNotNone(hot_summary.last_seen_at)

        idle_summary = next(summary for summary in summaries if summary.rule_name == "idle")
        self.assertEqual(idle_summary.hits_total, 0)
        self.assertEqual(idle_summary.pending_count, 0)
        self.assertEqual(idle_summary.notified_count, 0)
        self.assertEqual(idle_summary.skipped_count, 0)
        self.assertIsNone(idle_summary.last_seen_at)

        self.assertGreater(pending_id, 0)

    def test_list_recent_hit_titles_returns_latest_first(self) -> None:
        rule = _make_rule("hot")
        self.store.upsert_rule(rule)
        item1 = _make_item(topic_id=1, title="first title")
        item2 = _make_item(topic_id=2, title="second title")
        for item in (item1, item2):
            item_id = self.store.upsert_item(item)
            verdict = _make_verdict(
                item,
                rule,
                DedupAction.NEW,
                first_seen=_utc(2026, 5, 4, 10, 0),
                last_seen=_utc(2026, 5, 4, 10, 0),
            )
            self.store.record_hit(
                verdict,
                item_id=item_id,
                score=2.0,
                reasons=("title:foo",),
            )

        titles = self.store.list_recent_hit_titles("hot", limit=10)
        self.assertEqual(titles[0], "second title")
        self.assertEqual(titles[1], "first title")

    def test_rule_summary_counts_old_hash_hits_after_edit(self) -> None:
        original = _make_rule("hot", include_keywords=("foo",))
        updated = _make_rule("hot", include_keywords=("foo", "new-term"))
        self.store.upsert_rule(original)
        item = _make_item(topic_id=41, matched_rules=(original.name,))
        item_id = self.store.upsert_item(item)
        self.store.record_hit(
            _make_verdict(
                item,
                original,
                DedupAction.NEW,
                first_seen=_utc(2026, 5, 4, 10, 0),
                last_seen=_utc(2026, 5, 4, 10, 0),
            ),
            item_id=item_id,
            score=2.0,
            reasons=("title:foo",),
        )

        self.store.upsert_rule(updated)

        summary = next(s for s in self.store.list_rule_summaries(limit=10) if s.rule_name == "hot")
        self.assertEqual(summary.hits_total, 1)
        self.assertEqual(summary.pending_count, 1)

    def test_recent_hit_titles_include_old_hash_hits_after_edit(self) -> None:
        original = _make_rule("hot", include_keywords=("foo",))
        updated = _make_rule("hot", include_keywords=("foo", "new-term"))
        self.store.upsert_rule(original)
        item = _make_item(topic_id=42, title="old hash title", matched_rules=(original.name,))
        item_id = self.store.upsert_item(item)
        self.store.record_hit(
            _make_verdict(
                item,
                original,
                DedupAction.NEW,
                first_seen=_utc(2026, 5, 4, 10, 0),
                last_seen=_utc(2026, 5, 4, 10, 0),
            ),
            item_id=item_id,
            score=2.0,
            reasons=("title:foo",),
        )

        self.store.upsert_rule(updated)

        self.assertEqual(self.store.list_recent_hit_titles("hot", limit=10), ["old hash title"])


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

    def test_latest_ok_watch_run_at_empty_table_returns_none(self) -> None:
        self.assertIsNone(self.store.latest_ok_watch_run_at())

    def test_latest_ok_watch_run_at_skips_error_runs(self) -> None:
        self.store.record_run(
            WatchRun(
                run_at=_utc(2026, 7, 26, 10, 0),
                source_key="latest",
                collector="api",
            )
        )
        self.store.record_run(
            WatchRun(
                run_at=_utc(2026, 7, 26, 11, 0),
                source_key="latest",
                collector="api",
                error="boom",
            )
        )

        self.assertEqual(
            self.store.latest_ok_watch_run_at(), _utc(2026, 7, 26, 10, 0)
        )

    def test_latest_ok_watch_run_at_all_errors_returns_none(self) -> None:
        self.store.record_run(
            WatchRun(
                run_at=_utc(2026, 7, 26, 10, 0),
                source_key="latest",
                collector="api",
                error="boom",
            )
        )

        self.assertIsNone(self.store.latest_ok_watch_run_at())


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

    def test_recent_hits_survive_rule_hash_change(self) -> None:
        original = self.rule
        updated = _make_rule(include_keywords=("foo", "new-term"))
        hit_id = self.store.record_hit(
            _make_verdict(
                self.item,
                original,
                DedupAction.NEW,
                first_seen=_utc(2026, 5, 4, 10, 0),
                last_seen=_utc(2026, 5, 4, 10, 0),
            ),
            item_id=self.item_id,
            score=2.0,
            reasons=("title:foo",),
        )

        self.store.upsert_rule(updated)
        page = self.store.list_recent_hits_with_details(limit=10, offset=0)

        self.assertEqual(self.store.count_hits(), 1)
        self.assertEqual(page[0]["id"], hit_id)
        self.assertEqual(page[0]["rule_name"], "rule-1")

    def test_hit_detail_resolves_rule_name_after_hash_change(self) -> None:
        original = self.rule
        updated = _make_rule(include_keywords=("foo", "new-term"))
        hit_id = self.store.record_hit(
            _make_verdict(
                self.item,
                original,
                DedupAction.NEW,
                first_seen=_utc(2026, 5, 4, 10, 0),
                last_seen=_utc(2026, 5, 4, 10, 0),
            ),
            item_id=self.item_id,
            score=2.0,
            reasons=("title:foo",),
        )

        self.store.upsert_rule(updated)
        detail = self.store.get_hit_detail(hit_id)

        assert detail is not None
        self.assertEqual(detail["rule_name"], "rule-1")

    def test_record_hit_coerces_reason_objects_to_text(self) -> None:
        verdict = _make_verdict(
            self.item, self.rule, DedupAction.NEW,
            first_seen=_utc(2026, 5, 4, 10, 0),
            last_seen=_utc(2026, 5, 4, 10, 0),
        )
        hit_id = self.store.record_hit(
            verdict,
            item_id=self.item_id,
            score=2.5,
            reasons=(
                Reason(
                    rule_name="rule-1",
                    matcher="include_keyword",
                    target_field="title",
                    matched_value="foo",
                    contribution=1.0,
                ),
            ),
        )
        self.assertGreater(hit_id, 0)
        pending = self.store.list_pending_hit_dispatch_rows()
        self.assertEqual(len(pending), 1)
        _hit_id, _hit, _item, _score, reasons = pending[0]
        self.assertEqual(len(reasons), 1)
        self.assertIn("rule-1", reasons[0])
        self.assertIn("include_keyword", reasons[0])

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

    def test_record_refresh_preserves_explicit_skipped_status(self) -> None:
        first_seen = _utc(2026, 5, 4, 10, 0)
        verdict_new = _make_verdict(
            self.item, self.rule, DedupAction.NEW,
            first_seen=first_seen, last_seen=first_seen,
        )
        hit_id = self.store.record_hit(
            verdict_new, item_id=self.item_id, score=2.0, reasons=("a",)
        )
        self.assertTrue(self.store.mark_hit_notified(hit_id))

        verdict_refresh = _make_verdict(
            self.item,
            self.rule,
            DedupAction.REFRESH,
            first_seen=first_seen,
            last_seen=first_seen + timedelta(hours=48),
        )
        same_id = self.store.record_hit(
            verdict_refresh,
            item_id=self.item_id,
            score=3.0,
            reasons=("b",),
            status="skipped",
        )

        self.assertEqual(same_id, hit_id)
        after = self.store.get_hit_by_dedup_key(verdict_refresh.dedup_key)
        assert after is not None
        self.assertEqual(after.status, "skipped")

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

    def test_list_dedup_state_filters_recent_rows(self) -> None:
        first_seen = _utc(2026, 5, 4, 10, 0)
        verdict = _make_verdict(
            self.item, self.rule, DedupAction.NEW,
            first_seen=first_seen,
            last_seen=first_seen,
        )
        self.store.record_hit(
            verdict, item_id=self.item_id, score=2.0, reasons=("a",)
        )

        recent = self.store.list_dedup_state(
            seen_since=_utc(2026, 5, 4, 9, 59)
        )
        stale = self.store.list_dedup_state(
            seen_since=_utc(2026, 5, 4, 10, 1)
        )

        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0][0], verdict.dedup_key)
        self.assertEqual(recent[0][1], first_seen)
        self.assertEqual(recent[0][2], first_seen)
        self.assertEqual(stale, [])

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

    def test_list_recent_hits_with_details_supports_offset_and_total_count(self) -> None:
        base_time = _utc(2026, 5, 4, 10, 0)

        for topic_id in (1, 2, 3):
            item = _make_item(topic_id=topic_id, title=f"topic {topic_id}")
            item_id = self.store.upsert_item(item)
            verdict = _make_verdict(
                item,
                self.rule,
                DedupAction.NEW,
                first_seen=base_time + timedelta(minutes=topic_id),
                last_seen=base_time + timedelta(minutes=topic_id),
            )
            self.store.record_hit(
                verdict,
                item_id=item_id,
                score=float(topic_id),
                reasons=("title:foo",),
            )

        page = self.store.list_recent_hits_with_details(limit=2, offset=1)

        self.assertEqual(self.store.count_hits(), 3)
        self.assertEqual([hit["topic_id"] for hit in page], [2, 1])
        self.assertEqual([hit["title"] for hit in page], ["topic 2", "topic 1"])
        self.assertEqual([hit["rule_name"] for hit in page], ["rule-1", "rule-1"])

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

    def test_keyword_feedback_summary_counts_reviewed_and_unreviewed_hits(self) -> None:
        base = _utc(2026, 5, 4, 10, 0)

        def _record(topic_id: int, *, title: str, source_key: str) -> int:
            item = _make_item(topic_id=topic_id, title=title, source_key=source_key)
            item_id = self.store.upsert_item(item)
            return self.store.record_hit(
                _make_verdict(
                    item,
                    self.rule,
                    DedupAction.NEW,
                    first_seen=base + timedelta(minutes=topic_id),
                    last_seen=base + timedelta(minutes=topic_id),
                ),
                item_id=item_id,
                score=2.0,
                reasons=("title:foo",),
            )

        good_id = _record(11, title="good hit", source_key="latest")
        bad_id = _record(12, title="bad hit", source_key="latest")
        unreviewed_id = _record(13, title="needs feedback", source_key="tag:deals")
        self.store.upsert_hit_feedback(hit_id=good_id, user="alice", label="good")
        self.store.upsert_hit_feedback(hit_id=bad_id, user="alice", label="bad")
        self.store.set_hit_judge_status(unreviewed_id, status="approved")

        summary = self.store.keyword_feedback_summary(limit=10)

        self.assertEqual(summary["good"], 1)
        self.assertEqual(summary["bad"], 1)
        self.assertEqual(summary["unreviewed"], 1)
        self.assertEqual(summary["unreviewed_hits"][0]["id"], unreviewed_id)
        self.assertEqual(summary["unreviewed_hits"][0]["rule_name"], "rule-1")
        self.assertEqual(summary["unreviewed_hits"][0]["topic_id"], 13)
        self.assertEqual(summary["unreviewed_hits"][0]["source_key"], "tag:deals")
        self.assertEqual(summary["unreviewed_hits"][0]["title"], "needs feedback")
        self.assertEqual(summary["unreviewed_hits"][0]["judge_status"], "approved")

    def test_keyword_feedback_summary_filters_hits_and_lists_false_negative_candidates(self) -> None:
        from content_watch.eval_models import WatchEvalObservation

        item = _make_item(
            topic_id=21,
            title="filtered hit",
            source_key="tag:deals",
            matched_rules=(self.rule.name,),
        )
        item_id = self.store.upsert_item(item)
        hit_id = self.store.record_hit(
            _make_verdict(
                item,
                self.rule,
                DedupAction.NEW,
                first_seen=_utc(2026, 5, 4, 10, 0),
                last_seen=_utc(2026, 5, 4, 10, 0),
            ),
            item_id=item_id,
            score=2.0,
            reasons=("title:foo",),
        )
        self.store.set_hit_judge_status(hit_id, status="approved")
        observation_id = self.store.record_eval_observation(
            WatchEvalObservation(
                source_key="tag:deals",
                topic_id=2331323,
                url="https://linux.do/t/topic/2331323",
                title="missed CDKey",
                stage="unmatched_sample",
                disposition="unmatched",
                rule_name="rule-1",
                semantic_status="rejected",
            )
        )
        rejected_observation_id = self.store.record_eval_observation(
            WatchEvalObservation(
                source_key="tag:deals",
                topic_id=2331325,
                url="https://linux.do/t/topic/2331325",
                title="llm rejected CDKey",
                stage="llm_rejected",
                disposition="skipped",
                rule_name="rule-1",
                semantic_status="rejected",
            )
        )
        self.store.record_eval_observation(
            WatchEvalObservation(
                source_key="latest",
                topic_id=2331324,
                url="https://linux.do/t/topic/2331324",
                title="other source",
                stage="unmatched_sample",
                disposition="unmatched",
                rule_name="rule-1",
            )
        )

        summary = self.store.keyword_feedback_summary(
            limit=10,
            rule_name="rule-1",
            source_key="tag:deals",
            judge_status="approved",
            false_negative_limit=5,
        )

        self.assertEqual(summary["unreviewed"], 1)
        self.assertEqual([row["id"] for row in summary["unreviewed_hits"]], [hit_id])
        candidate_ids = [row["id"] for row in summary["false_negative_candidates"]]
        self.assertIn(observation_id, candidate_ids)
        self.assertIn(rejected_observation_id, candidate_ids)
        self.assertEqual(
            {row["title"] for row in summary["false_negative_candidates"]},
            {"missed CDKey", "llm rejected CDKey"},
        )


class TestEvalObservations(unittest.TestCase):
    def setUp(self) -> None:
        self.store = WatchStore(":memory:")

    def tearDown(self) -> None:
        self.store.close()

    def test_record_and_list_eval_observations(self) -> None:
        from content_watch.eval_models import WatchEvalObservation

        obs = WatchEvalObservation(
            source_key="latest",
            topic_id=101,
            url="https://linux.do/t/x/101",
            title="VPS deal",
            stage="unmatched_sample",
            disposition="unmatched",
            matched_rules=(),
            reasons=(),
        )

        obs_id = self.store.record_eval_observation(obs)
        rows = self.store.list_eval_observations(stage="unmatched_sample", limit=10)

        self.assertEqual(rows[0]["id"], obs_id)
        self.assertEqual(rows[0]["source_key"], "latest")
        self.assertEqual(rows[0]["topic_id"], 101)
        self.assertEqual(rows[0]["matched_rules"], [])
        self.assertEqual(rows[0]["reasons"], [])

    def test_upsert_eval_feedback(self) -> None:
        from content_watch.eval_models import WatchEvalObservation

        obs_id = self.store.record_eval_observation(
            WatchEvalObservation(
                source_key="latest",
                topic_id=102,
                url="https://linux.do/t/x/102",
                title="Missed GPU giveaway",
                stage="unmatched_sample",
                disposition="unmatched",
            )
        )

        row = self.store.upsert_eval_feedback(
            observation_id=obs_id,
            user="alice",
            label="relevant",
            note="should have matched giveaway rule",
        )
        again = self.store.upsert_eval_feedback(
            observation_id=obs_id,
            user="alice",
            label="irrelevant",
            note="corrected label",
        )
        feedback = self.store.list_eval_feedback(obs_id)

        self.assertEqual(row["observation_id"], obs_id)
        self.assertEqual(again["label"], "irrelevant")
        self.assertEqual(len(feedback), 1)
        self.assertEqual(feedback[0]["note"], "corrected label")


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
