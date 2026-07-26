"""Tests for ``watch_runtime.stall_watch`` (A1: stall evaluation + dispatch)."""

from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from watch_runtime.stall_watch import (  # noqa: E402
    STATE_OK,
    STATE_STALLED,
    STATE_UNKNOWN,
    build_stall_event,
    evaluate_stall,
    run_stall_check,
)
from watch_runtime.system_alerts import SystemAlertDispatcher  # noqa: E402

_NOW = datetime(2026, 7, 26, 12, 0, tzinfo=timezone.utc)


class _FakeStore:
    def __init__(self, last_ok_at):
        self.last_ok_at = last_ok_at

    def latest_ok_watch_run_at(self):
        return self.last_ok_at


def _dispatcher(delivered, *, cooldown_seconds=3600, clock=None):
    return SystemAlertDispatcher(
        threshold=1,
        cooldown_seconds=cooldown_seconds,
        deliver=delivered.append,
        clock=clock or (lambda: _NOW),
    )


class TestEvaluateStall(unittest.TestCase):
    def test_no_success_record_is_unknown_and_never_alerts(self):
        self.assertEqual(evaluate_stall(None, _NOW, 60), STATE_UNKNOWN)
        self.assertIsNone(
            build_stall_event(STATE_UNKNOWN, last_ok_at=None, threshold_minutes=60)
        )

    def test_fresh_success_is_ok(self):
        last_ok = _NOW - timedelta(minutes=10)
        self.assertEqual(evaluate_stall(last_ok, _NOW, 60), STATE_OK)

    def test_success_older_than_threshold_is_stalled(self):
        last_ok = _NOW - timedelta(minutes=61)
        self.assertEqual(evaluate_stall(last_ok, _NOW, 60), STATE_STALLED)

    def test_success_exactly_at_threshold_is_still_ok(self):
        last_ok = _NOW - timedelta(minutes=60)
        self.assertEqual(evaluate_stall(last_ok, _NOW, 60), STATE_OK)

    def test_zero_threshold_disables_stall_detection(self):
        last_ok = _NOW - timedelta(days=10)
        self.assertEqual(evaluate_stall(last_ok, _NOW, 0), STATE_OK)
        self.assertEqual(evaluate_stall(None, _NOW, 0), STATE_OK)
        self.assertEqual(evaluate_stall(last_ok, _NOW, -5), STATE_OK)

    def test_naive_timestamps_are_treated_as_utc(self):
        last_ok = (_NOW - timedelta(minutes=61)).replace(tzinfo=None)
        now = _NOW.replace(tzinfo=None)
        self.assertEqual(evaluate_stall(last_ok, now, 60), STATE_STALLED)


class TestBuildStallEvent(unittest.TestCase):
    def test_stalled_event_shape(self):
        last_ok = _NOW - timedelta(hours=2)
        event = build_stall_event(
            STATE_STALLED, last_ok_at=last_ok, threshold_minutes=60
        )
        self.assertIsNotNone(event)
        self.assertEqual(event.component, "watch")
        self.assertEqual(event.key, "stall")
        self.assertEqual(event.status, "error")
        self.assertTrue(event.notify_external)
        self.assertIn(last_ok.isoformat(), event.detail)
        self.assertGreaterEqual(event.consecutive_failures, 1)

    def test_ok_event_is_recovery_shaped(self):
        event = build_stall_event(
            STATE_OK, last_ok_at=_NOW, threshold_minutes=60
        )
        self.assertIsNotNone(event)
        self.assertEqual(event.status, "ok")
        self.assertTrue(event.notify_external)


class TestRunStallCheck(unittest.TestCase):
    def test_no_records_produces_no_event(self):
        delivered = []
        state = run_stall_check(
            store=_FakeStore(None),
            dispatcher=_dispatcher(delivered),
            threshold_minutes=60,
            now=_NOW,
        )
        self.assertEqual(state, STATE_UNKNOWN)
        self.assertEqual(delivered, [])

    def test_fresh_success_produces_no_event(self):
        delivered = []
        state = run_stall_check(
            store=_FakeStore(_NOW - timedelta(minutes=5)),
            dispatcher=_dispatcher(delivered),
            threshold_minutes=60,
            now=_NOW,
        )
        self.assertEqual(state, STATE_OK)
        self.assertEqual(delivered, [])

    def test_stall_alert_delivered_once_and_deduped(self):
        delivered = []
        dispatcher = _dispatcher(delivered)
        store = _FakeStore(_NOW - timedelta(hours=3))

        first = run_stall_check(
            store=store, dispatcher=dispatcher, threshold_minutes=60, now=_NOW
        )
        second = run_stall_check(
            store=store,
            dispatcher=dispatcher,
            threshold_minutes=60,
            now=_NOW + timedelta(minutes=5),
        )

        self.assertEqual(first, STATE_STALLED)
        self.assertEqual(second, STATE_STALLED)
        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0].status, "error")
        self.assertTrue(delivered[0].notify_external)

    def test_recovery_event_after_stall(self):
        delivered = []
        dispatcher = _dispatcher(delivered)
        store = _FakeStore(_NOW - timedelta(hours=3))

        run_stall_check(
            store=store, dispatcher=dispatcher, threshold_minutes=60, now=_NOW
        )
        store.last_ok_at = _NOW + timedelta(minutes=10)
        state = run_stall_check(
            store=store,
            dispatcher=dispatcher,
            threshold_minutes=60,
            now=_NOW + timedelta(minutes=12),
        )

        self.assertEqual(state, STATE_OK)
        self.assertEqual([event.status for event in delivered], ["error", "ok"])
        self.assertTrue(delivered[-1].notify_external)

    def test_ok_without_prior_stall_stays_silent(self):
        delivered = []
        dispatcher = _dispatcher(delivered)
        run_stall_check(
            store=_FakeStore(_NOW - timedelta(minutes=1)),
            dispatcher=dispatcher,
            threshold_minutes=60,
            now=_NOW,
        )
        self.assertEqual(delivered, [])

    def test_zero_threshold_produces_no_stall_event(self):
        delivered = []
        state = run_stall_check(
            store=_FakeStore(_NOW - timedelta(days=10)),
            dispatcher=_dispatcher(delivered),
            threshold_minutes=0,
            now=_NOW,
        )
        self.assertEqual(state, STATE_OK)
        self.assertEqual(delivered, [])


if __name__ == "__main__":
    unittest.main()
