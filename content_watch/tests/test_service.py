"""Tests for ``content_watch.service.WatchService`` (P3-2).

Covers:
  - start / stop / restart lifecycle
  - idempotent start while running, idempotent stop while stopped
  - stop teardown leaves the service in ``stopped`` state
  - is_running reflects the runner's truth
  - snapshot fields after each lifecycle transition
  - listener notification fires on state changes
  - injected runner_factory wiring
"""

from __future__ import annotations

import os
import sys
import threading
import time
import unittest
from typing import List

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from content_watch.runner import WatchRunner  # noqa: E402
from content_watch.service import (  # noqa: E402
    WatchService,
    WatchServiceError,
    WatchSnapshot,
)


class _FakeRunner:
    """Minimal stand-in for :class:`WatchRunner` for unit tests."""

    def __init__(self, *, fail_on_start: bool = False, fail_on_stop: bool = False) -> None:
        self.started = False
        self.stopped = False
        self._fail_on_start = fail_on_start
        self._fail_on_stop = fail_on_stop

    def start(self) -> None:
        if self._fail_on_start:
            raise RuntimeError("synthetic start failure")
        self.started = True

    def stop(self, *, timeout: float = 5.0) -> None:
        if self._fail_on_stop:
            raise RuntimeError("synthetic stop failure")
        self.stopped = True
        self.started = False

    def is_running(self) -> bool:
        return self.started and not self.stopped


class WatchServiceLifecycleTests(unittest.TestCase):
    def test_initial_state_stopped(self) -> None:
        svc = WatchService(runner_factory=_FakeRunner)
        snap = svc.snapshot()
        self.assertEqual(snap.state, "stopped")
        self.assertFalse(svc.is_running())
        self.assertIsNone(snap.started_at)

    def test_start_transitions_to_running(self) -> None:
        runners: List[_FakeRunner] = []

        def factory() -> _FakeRunner:
            r = _FakeRunner()
            runners.append(r)
            return r

        svc = WatchService(runner_factory=factory)
        svc.start()
        self.assertTrue(svc.is_running())
        self.assertEqual(svc.snapshot().state, "running")
        self.assertIsNotNone(svc.snapshot().started_at)
        self.assertEqual(len(runners), 1)
        self.assertTrue(runners[0].started)

    def test_start_is_idempotent_while_running(self) -> None:
        runners: List[_FakeRunner] = []

        def factory() -> _FakeRunner:
            r = _FakeRunner()
            runners.append(r)
            return r

        svc = WatchService(runner_factory=factory)
        svc.start()
        svc.start()  # no-op
        self.assertEqual(len(runners), 1)
        self.assertTrue(svc.is_running())

    def test_start_failure_keeps_service_stopped(self) -> None:
        svc = WatchService(runner_factory=lambda: _FakeRunner(fail_on_start=True))
        with self.assertRaises(WatchServiceError):
            svc.start()
        snap = svc.snapshot()
        self.assertEqual(snap.state, "stopped")
        self.assertIsNotNone(snap.last_error)
        self.assertFalse(svc.is_running())

    def test_start_refuses_when_no_enabled_rules(self) -> None:
        called = {"runner": 0}

        def factory() -> _FakeRunner:
            called["runner"] += 1
            return _FakeRunner()

        svc = WatchService(
            runner_factory=factory,
            enabled_rule_count_provider=lambda: 0,
        )
        with self.assertRaises(WatchServiceError):
            svc.start()
        snap = svc.snapshot()
        self.assertEqual(snap.state, "stopped")
        self.assertEqual(called["runner"], 0)
        self.assertIn("no enabled rules", snap.last_error or "")
        self.assertFalse(svc.is_running())

    def test_stop_when_never_started(self) -> None:
        svc = WatchService(runner_factory=_FakeRunner)
        svc.stop()
        self.assertEqual(svc.snapshot().state, "stopped")

    def test_stop_after_start_tears_down_runner(self) -> None:
        runners: List[_FakeRunner] = []

        def factory() -> _FakeRunner:
            r = _FakeRunner()
            runners.append(r)
            return r

        svc = WatchService(runner_factory=factory)
        svc.start()
        svc.stop()
        self.assertFalse(svc.is_running())
        self.assertEqual(svc.snapshot().state, "stopped")
        self.assertTrue(runners[0].stopped)

    def test_stop_is_idempotent(self) -> None:
        svc = WatchService(runner_factory=_FakeRunner)
        svc.start()
        svc.stop()
        svc.stop()
        self.assertEqual(svc.snapshot().state, "stopped")

    def test_stop_failure_records_error_and_stops(self) -> None:
        svc = WatchService(runner_factory=lambda: _FakeRunner(fail_on_stop=True))
        svc.start()
        # Stop swallows generic exceptions but records last_error.
        svc.stop()
        snap = svc.snapshot()
        self.assertEqual(snap.state, "stopped")
        self.assertIsNotNone(snap.last_error)

    def test_restart_calls_stop_then_start(self) -> None:
        runners: List[_FakeRunner] = []

        def factory() -> _FakeRunner:
            r = _FakeRunner()
            runners.append(r)
            return r

        svc = WatchService(runner_factory=factory)
        svc.start()
        svc.restart()
        self.assertTrue(svc.is_running())
        # restart allocates a fresh runner — original is stopped.
        self.assertEqual(len(runners), 2)
        self.assertTrue(runners[0].stopped)
        self.assertTrue(runners[1].started)


class WatchServiceTelemetryTests(unittest.TestCase):
    def test_update_telemetry_patches_fields(self) -> None:
        svc = WatchService(runner_factory=_FakeRunner)
        svc.update_telemetry(hits_total=5, pending_count=3)
        snap = svc.snapshot()
        self.assertEqual(snap.hits_total, 5)
        self.assertEqual(snap.pending_count, 3)
        self.assertIsNone(snap.current_source)

    def test_update_telemetry_sentinel_preserves_existing(self) -> None:
        svc = WatchService(runner_factory=_FakeRunner)
        svc.update_telemetry(current_source="latest", hits_total=7)
        svc.update_telemetry(hits_total=8)  # current_source must remain "latest"
        snap = svc.snapshot()
        self.assertEqual(snap.hits_total, 8)
        self.assertEqual(snap.current_source, "latest")

    def test_update_telemetry_explicit_none_clears(self) -> None:
        svc = WatchService(runner_factory=_FakeRunner)
        svc.update_telemetry(current_source="latest", last_error="boom")
        svc.update_telemetry(current_source=None, last_error=None)
        snap = svc.snapshot()
        self.assertIsNone(snap.current_source)
        self.assertIsNone(snap.last_error)


class WatchServiceListenerTests(unittest.TestCase):
    def test_listener_fires_on_state_change(self) -> None:
        events: List[WatchSnapshot] = []
        svc = WatchService(runner_factory=_FakeRunner)
        svc.add_listener(events.append)

        svc.start()
        svc.stop()
        states = [snap.state for snap in events]
        # start emits "running"; stop emits "stopping" then "stopped".
        self.assertIn("running", states)
        self.assertIn("stopped", states)

    def test_listener_exception_does_not_break_service(self) -> None:
        def bad(_snapshot: WatchSnapshot) -> None:
            raise RuntimeError("boom")

        svc = WatchService(runner_factory=_FakeRunner)
        svc.add_listener(bad)
        svc.start()  # must not raise
        self.assertTrue(svc.is_running())

    def test_remove_listener(self) -> None:
        events: List[WatchSnapshot] = []
        svc = WatchService(runner_factory=_FakeRunner)
        svc.add_listener(events.append)
        svc.remove_listener(events.append)
        svc.start()
        self.assertEqual(events, [])


class WatchServiceWithRealRunnerTests(unittest.TestCase):
    """End-to-end check against the real :class:`WatchRunner`.

    Confirms the service does not deadlock when wired to the actual
    background thread + asyncio loop and that ``snapshot`` is callable
    while the runner is alive.
    """

    def test_real_runner_lifecycle(self) -> None:
        svc = WatchService(runner_factory=lambda: WatchRunner(name="watch-test"))
        svc.start()
        try:
            self.assertTrue(svc.is_running())
            # Snapshot should be safe to read concurrently.
            snap = svc.snapshot()
            self.assertEqual(snap.state, "running")
        finally:
            svc.stop()
        self.assertFalse(svc.is_running())
        self.assertEqual(svc.snapshot().state, "stopped")


if __name__ == "__main__":
    unittest.main()
