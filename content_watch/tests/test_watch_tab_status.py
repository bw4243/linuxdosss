"""Tests for the watch tab status panel + store summary (P3-3).

Drives the headless ``_WatchTabViewState`` polling loop with a fake
``after`` scheduler so we exercise:

  - ``WatchStore.summarize_status`` aggregates correct counts
  - status_vars are populated from snapshot + summary
  - polling reschedules on every tick and stops on detach
  - poll tick survives a transient summary_provider failure
  - state mapping renders Chinese labels for each WatchService state
"""

from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timezone
from typing import Any, Callable, List, Optional

import pytest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

pytest.importorskip("tkinter", reason="Tkinter is not available in this Python environment")

from content_watch.dedup import (  # noqa: E402
    DedupAction,
    DedupVerdict,
    compute_dedup_key,
    compute_rule_hash,
)
from content_watch.models import WatchItem, WatchRule, WatchRun  # noqa: E402
from content_watch.service import WatchSnapshot  # noqa: E402
from content_watch.store import WatchStatusSummary, WatchStore  # noqa: E402
from linux_do_gui_watch_tab import (  # noqa: E402
    WatchTabController,
    WatchTabLifecycle,
    _STATE_LABELS,
    _WatchTabViewState,
    _format_timestamp,
    _truncate,
)


def _utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def _make_rule(name: str = "rule-1") -> WatchRule:
    return WatchRule(
        name=name,
        enabled=True,
        source_expr="latest",
        include_keywords=("foo",),
        exclude_keywords=(),
        regex_patterns=(),
        author_blacklist=(),
        threshold=1.0,
        weight=1.0,
    )


def _make_item(topic_id: int = 1) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title=f"hello {topic_id}",
        url=f"https://forum.example/t/{topic_id}",
        author="alice",
        created_at=_utc(2026, 5, 5, 10, 0),
        excerpt="excerpt",
        matched_rules=("rule-1",),
        score=2.5,
    )


def _make_verdict(rule: WatchRule, item: WatchItem) -> DedupVerdict:
    return DedupVerdict(
        item=item,
        rule=rule,
        dedup_key=compute_dedup_key(item, rule),
        rule_hash=compute_rule_hash(rule),
        action=DedupAction.NEW,
        first_seen_at=_utc(2026, 5, 5, 10, 0),
        last_seen_at=_utc(2026, 5, 5, 10, 0),
    )


class WatchStoreSummarizeStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = WatchStore(":memory:")
        self.addCleanup(self.store.close)

    def test_empty_db_zero_counts(self) -> None:
        summary = self.store.summarize_status()
        self.assertEqual(summary.hits_total, 0)
        self.assertEqual(summary.pending_count, 0)
        self.assertEqual(summary.active_rule_count, 0)
        self.assertIsNone(summary.last_run_at)
        self.assertIsNone(summary.last_run_source)
        self.assertIsNone(summary.last_run_error)

    def test_active_rules_excludes_disabled(self) -> None:
        self.store.upsert_rule(_make_rule("on"))
        self.store.upsert_rule(
            WatchRule(
                name="off",
                enabled=False,
                source_expr="latest",
            )
        )
        self.assertEqual(self.store.summarize_status().active_rule_count, 1)

    def test_hits_and_pending_counts(self) -> None:
        rule = _make_rule()
        self.store.upsert_rule(rule)
        item = _make_item()
        item_id = self.store.upsert_item(item)
        self.store.record_hit(_make_verdict(rule, item), item_id=item_id, score=2.0, reasons=("title:foo",))

        summary = self.store.summarize_status()
        self.assertEqual(summary.hits_total, 1)
        self.assertEqual(summary.pending_count, 1)

        # Mark notified — pending should drop, hits_total remains.
        rows = self.store.list_pending_hit_dispatch_rows(limit=10)
        self.store.mark_hit_notified(rows[0][0])
        summary = self.store.summarize_status()
        self.assertEqual(summary.hits_total, 1)
        self.assertEqual(summary.pending_count, 0)

    def test_last_run_picks_most_recent(self) -> None:
        early = WatchRun(
            run_at=_utc(2026, 5, 5, 8, 0),
            source_key="latest",
            collector="api",
            fetched_count=10,
            hit_count=1,
            notify_count=0,
            error=None,
        )
        late = WatchRun(
            run_at=_utc(2026, 5, 5, 9, 0),
            source_key="tag:foo",
            collector="gui",
            fetched_count=5,
            hit_count=2,
            notify_count=1,
            error="api unreachable",
        )
        self.store.record_run(early)
        self.store.record_run(late)
        summary = self.store.summarize_status()
        self.assertEqual(summary.last_run_source, "tag:foo")
        self.assertEqual(summary.last_run_error, "api unreachable")
        self.assertEqual(summary.last_run_at, late.run_at)


class _FakeStringVar:
    """Tk-free stand-in for tk.StringVar used in headless polling tests."""

    def __init__(self, value: str = "") -> None:
        self._value = value

    def get(self) -> str:
        return self._value

    def set(self, value: str) -> None:
        self._value = value


class _FakeBoolVar:
    """Tk-free stand-in for tk.BooleanVar."""

    def __init__(self, value: bool = False) -> None:
        self._value = value

    def get(self) -> bool:
        return self._value

    def set(self, value: bool) -> None:
        self._value = bool(value)


class _FakeAfter:
    """Captures scheduled callbacks instead of running them on a loop."""

    def __init__(self) -> None:
        self.scheduled: List[tuple[int, Callable[[], None], str]] = []
        self.cancelled: List[str] = []
        self._next_id = 0

    def schedule(self, ms: int, fn: Callable[[], None]) -> str:
        self._next_id += 1
        token = f"after-{self._next_id}"
        self.scheduled.append((ms, fn, token))
        return token

    def cancel(self, token: str) -> None:
        self.cancelled.append(token)

    def fire_latest(self) -> None:
        if not self.scheduled:
            raise RuntimeError("no scheduled callback")
        _, fn, _ = self.scheduled[-1]
        fn()


class _FakeTree:
    """Minimal treeview double for the rule stats panel."""

    def __init__(self) -> None:
        self.rows: list[tuple[str | None, tuple[object, ...]]] = []

    def get_children(self) -> tuple[str | None, ...]:
        return tuple(iid for iid, _values in self.rows)

    def delete(self, *items: object) -> None:
        if not items:
            self.rows.clear()
            return
        doomed = {str(item) for item in items}
        self.rows = [row for row in self.rows if row[0] not in doomed]

    def insert(self, _parent: object, _index: object, *, iid: object = None, values: tuple[object, ...] = ()) -> str | None:
        row_id = None if iid is None else str(iid)
        self.rows.append((row_id, tuple(values)))
        return row_id


class WatchTabFormSyncTests(unittest.TestCase):
    def test_sync_form_to_controller_uses_live_var_values(self) -> None:
        store = WatchStore(":memory:")
        self.addCleanup(store.close)
        controller = WatchTabController(lambda: store)
        state = _WatchTabViewState(controller=controller)

        # Simulate a stale controller draft before save: the visible GUI
        # has the latest keyword text, but the draft has not received it
        # yet via trace_add.
        controller.update_field("name", "gemini")
        controller.update_field("source_expr", "latest")
        controller.update_field("include_keywords", "")

        state.name_var = _FakeStringVar("gemini")  # type: ignore[assignment]
        state.enabled_var = _FakeBoolVar(True)  # type: ignore[assignment]
        state.source_var = _FakeStringVar("latest")  # type: ignore[assignment]
        state.include_var = _FakeStringVar("gemini, ai studio")  # type: ignore[assignment]
        state.exclude_var = _FakeStringVar("")  # type: ignore[assignment]
        state.regex_var = _FakeStringVar("")  # type: ignore[assignment]
        state.blacklist_var = _FakeStringVar("")  # type: ignore[assignment]
        state.threshold_var = _FakeStringVar("1.0")  # type: ignore[assignment]
        state.weight_var = _FakeStringVar("1.0")  # type: ignore[assignment]

        state.sync_form_to_controller()
        saved = controller.save()

        self.assertEqual(saved.include_keywords, ("gemini", "ai studio"))


class WatchTabPollingTests(unittest.TestCase):
    def _state(
        self,
        *,
        snapshot: Optional[WatchSnapshot] = None,
        summary: Optional[WatchStatusSummary] = None,
        is_running: bool = False,
        snapshot_raises: bool = False,
        summary_raises: bool = False,
    ) -> _WatchTabViewState:
        store = WatchStore(":memory:")
        self.addCleanup(store.close)
        controller = WatchTabController(lambda: store)

        def _snapshot() -> WatchSnapshot:
            if snapshot_raises:
                raise RuntimeError("boom")
            return snapshot or WatchSnapshot(
                state="stopped",
                started_at=None,
                last_run_at=None,
                last_error=None,
                current_source=None,
                hits_total=0,
                pending_count=0,
            )

        def _summary() -> Optional[WatchStatusSummary]:
            if summary_raises:
                raise RuntimeError("boom")
            return summary

        lifecycle = WatchTabLifecycle(
            start=lambda: None,
            stop=lambda: None,
            restart=lambda: None,
            is_running=lambda: is_running,
            snapshot=_snapshot,
            summary_provider=_summary,
        )

        state = _WatchTabViewState(controller=controller, lifecycle=lifecycle)
        # Manually populate status_vars + buttons (Tk-free)
        for key, _label, default in (
            ("status_state", "状态", "未启动"),
            ("status_source", "当前源", "—"),
            ("status_hits", "命中数", "0"),
            ("status_pending", "待推送", "0"),
            ("status_last_run", "最近运行", "—"),
            ("status_last_error", "最近错误", "—"),
        ):
            state.status_vars[key] = _FakeStringVar(default)  # type: ignore[assignment]
        state.feedback_var = _FakeStringVar("反馈：暂无有效命中")  # type: ignore[assignment]
        state.comparison_var = _FakeStringVar("最近对比：请选择规则")  # type: ignore[assignment]
        return state

    def test_render_with_snapshot_only(self) -> None:
        snap = WatchSnapshot(
            state="running",
            started_at=_utc(2026, 5, 5, 10, 0),
            last_run_at=None,
            last_error="connection failed",
            current_source="latest",
            hits_total=0,
            pending_count=0,
        )
        state = self._state(snapshot=snap, is_running=True)
        state.poll_status_now()
        self.assertEqual(state.status_vars["status_state"].get(), "运行中")
        self.assertEqual(state.status_vars["status_source"].get(), "latest")
        self.assertEqual(state.status_vars["status_last_error"].get(), "connection failed")

    def test_render_with_summary_overrides_counts(self) -> None:
        snap = WatchSnapshot(
            state="running",
            started_at=None,
            last_run_at=None,
            last_error=None,
            current_source="latest",
            hits_total=0,
            pending_count=0,
        )
        summary = WatchStatusSummary(
            hits_total=42,
            pending_count=7,
            active_rule_count=3,
            last_run_at=_utc(2026, 5, 5, 11, 30),
            last_run_source="tag:foo",
            last_run_error=None,
        )
        state = self._state(snapshot=snap, summary=summary, is_running=True)
        state.poll_status_now()
        self.assertEqual(state.status_vars["status_hits"].get(), "42")
        self.assertEqual(state.status_vars["status_pending"].get(), "7")
        # last_run formatted
        self.assertNotEqual(state.status_vars["status_last_run"].get(), "—")

    def test_summary_failure_does_not_crash(self) -> None:
        state = self._state(summary_raises=True)
        # Should not raise; snapshot side still updates state label.
        state.poll_status_now()

    def test_snapshot_failure_does_not_crash(self) -> None:
        state = self._state(snapshot_raises=True)
        state.poll_status_now()

    def test_attach_polling_schedules_and_reschedules(self) -> None:
        snap = WatchSnapshot(
            state="running",
            started_at=None,
            last_run_at=None,
            last_error=None,
            current_source="latest",
            hits_total=0,
            pending_count=0,
        )
        state = self._state(snapshot=snap, is_running=True)
        scheduler = _FakeAfter()
        state.attach_status_polling(
            after=scheduler.schedule,
            after_cancel=scheduler.cancel,
            interval_ms=3000,
        )
        self.assertEqual(len(scheduler.scheduled), 1)
        self.assertEqual(scheduler.scheduled[0][0], 3000)

        # Fire one tick — must reschedule another.
        scheduler.fire_latest()
        self.assertEqual(len(scheduler.scheduled), 2)

    def test_detach_cancels_outstanding_job(self) -> None:
        state = self._state()
        scheduler = _FakeAfter()
        state.attach_status_polling(
            after=scheduler.schedule,
            after_cancel=scheduler.cancel,
            interval_ms=3000,
        )
        token = scheduler.scheduled[0][2]
        state.detach_status_polling()
        self.assertEqual(scheduler.cancelled, [token])

    def test_interval_floor_is_500ms(self) -> None:
        state = self._state()
        scheduler = _FakeAfter()
        state.attach_status_polling(
            after=scheduler.schedule,
            after_cancel=scheduler.cancel,
            interval_ms=10,  # caller asks too low
        )
        # First scheduled call uses the floor.
        self.assertEqual(scheduler.scheduled[0][0], 500)

    def test_rule_stats_refreshes_tree(self) -> None:
        state = self._state()
        store = state.controller._store_provider()  # noqa: SLF001 - test fixture
        hot = WatchRule(
            name="hot",
            enabled=True,
            source_expr="latest",
            include_keywords=("foo",),
        )
        warm = WatchRule(
            name="warm",
            enabled=True,
            source_expr="tag:foo",
            include_keywords=("bar",),
        )
        for rule in (hot, warm):
            store.upsert_rule(rule)
        for topic_id, rule, source_key in (
            (1, hot, "latest"),
            (2, hot, "latest"),
            (3, warm, "tag:foo"),
        ):
            item = WatchItem(
                topic_id=topic_id,
                source_key=source_key,
                title=f"hello {topic_id}",
                url=f"https://forum.example/t/{topic_id}",
                author="alice",
                created_at=_utc(2026, 5, 5, 10, 0),
                excerpt="excerpt",
                matched_rules=(rule.name,),
                score=2.5,
            )
            item_id = store.upsert_item(item)
            verdict = DedupVerdict(
                item=item,
                rule=rule,
                dedup_key=compute_dedup_key(item, rule),
                rule_hash=compute_rule_hash(rule),
                action=DedupAction.NEW,
                first_seen_at=_utc(2026, 5, 5, 10, 0),
                last_seen_at=_utc(2026, 5, 5, 10, 0),
            )
            hit_id = store.record_hit(
                verdict,
                item_id=item_id,
                score=2.0,
                reasons=("title:foo",),
            )
            if topic_id == 2:
                store.mark_hit_notified(hit_id)

        state.rule_stats_tree = _FakeTree()  # type: ignore[assignment]
        state.controller.reload()
        state.controller.select("hot")
        state.poll_status_now()

        self.assertEqual([row[0] for row in state.rule_stats_tree.rows[:2]], ["hot", "warm"])
        hot_row = state.rule_stats_tree.rows[0][1]
        self.assertEqual(hot_row[2], 2)
        self.assertEqual(hot_row[3], 1)
        self.assertIn("反馈：", state.feedback_var.get())
        self.assertIn("最近对比：", state.comparison_var.get())


class DisplayHelperTests(unittest.TestCase):
    def test_state_labels_are_chinese(self) -> None:
        for state in ("stopped", "starting", "running", "stopping"):
            self.assertIn(state, _STATE_LABELS)
            self.assertNotEqual(_STATE_LABELS[state], state)

    def test_format_timestamp_none(self) -> None:
        self.assertEqual(_format_timestamp(None), "—")

    def test_format_timestamp_datetime(self) -> None:
        dt = datetime(2026, 5, 5, 10, 30, 0, tzinfo=timezone.utc)
        out = _format_timestamp(dt)
        self.assertNotEqual(out, "—")
        # Format includes year and time component.
        self.assertIn("2026", out)

    def test_truncate_short(self) -> None:
        self.assertEqual(_truncate("hello", 60), "hello")

    def test_truncate_long_replaces_newlines(self) -> None:
        out = _truncate("a" * 70 + "\nb", 30)
        self.assertEqual(len(out), 30)
        self.assertTrue(out.endswith("…"))


if __name__ == "__main__":
    unittest.main()
