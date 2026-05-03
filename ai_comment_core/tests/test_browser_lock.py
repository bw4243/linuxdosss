"""Tests for ai_comment_core.browser_lock (P0-4).

Lock contention is the headline DoD requirement; the tests below
exercise the cross-thread acquire path explicitly with bounded waits
so a regression cannot hang the suite.

Each test creates its own ``BrowserLock`` so state never leaks.
"""

from __future__ import annotations

import logging
import threading
import time

import pytest

from ai_comment_core.browser_lock import BrowserLock, BrowserLockTimeout


# ---------------------------------------------------------------------------
# Single-thread happy path
# ---------------------------------------------------------------------------


class TestSingleThread:
    def test_initial_state_unheld(self) -> None:
        lock = BrowserLock()
        assert lock.is_held() is False
        assert lock.owner is None
        assert lock.held_for() is None

    def test_acquire_release_cycle(self) -> None:
        lock = BrowserLock()
        assert lock.acquire("alice", timeout=0.5) is True
        assert lock.is_held() is True
        assert lock.owner == "alice"
        assert lock.held_for() is not None
        lock.release("alice")
        assert lock.is_held() is False
        assert lock.owner is None

    def test_context_manager_releases_on_exit(self) -> None:
        lock = BrowserLock()
        with lock.acquired_by("alice", timeout=0.5):
            assert lock.is_held() is True
            assert lock.owner == "alice"
        assert lock.is_held() is False

    def test_context_manager_releases_on_exception(self) -> None:
        lock = BrowserLock()
        with pytest.raises(RuntimeError, match="boom"):
            with lock.acquired_by("alice", timeout=0.5):
                raise RuntimeError("boom")
        assert lock.is_held() is False

    def test_empty_owner_rejected(self) -> None:
        lock = BrowserLock()
        with pytest.raises(ValueError, match="owner"):
            lock.acquire("", timeout=0.5)


# ---------------------------------------------------------------------------
# Same-thread re-entry
# ---------------------------------------------------------------------------


class TestReentry:
    def test_same_thread_can_reenter(self) -> None:
        lock = BrowserLock()
        assert lock.acquire("outer", timeout=0.5) is True
        # Inner acquire from same thread must not block.
        assert lock.acquire("inner", timeout=0.1) is True
        # Latest owner label wins on re-entry.
        assert lock.owner == "inner"
        lock.release("inner")
        # Still held by the outer scope.
        assert lock.is_held() is True
        lock.release("outer")
        assert lock.is_held() is False

    def test_nested_context_managers(self) -> None:
        lock = BrowserLock()
        with lock.acquired_by("outer", timeout=0.5):
            with lock.acquired_by("inner", timeout=0.5):
                assert lock.owner == "inner"
            # Inner exited but outer still holds.
            assert lock.is_held() is True
        assert lock.is_held() is False


# ---------------------------------------------------------------------------
# Cross-thread contention (the headline DoD case)
# ---------------------------------------------------------------------------


class TestCrossThread:
    def test_second_thread_blocks_until_first_releases(self) -> None:
        lock = BrowserLock()
        lock.acquire("worker", timeout=0.5)

        observed: list[str] = []
        ready = threading.Event()
        finished = threading.Event()

        def watcher() -> None:
            ready.set()
            ok = lock.acquire("watch", timeout=2.0)
            observed.append("acquired" if ok else "timeout")
            if ok:
                lock.release("watch")
            finished.set()

        t = threading.Thread(target=watcher, daemon=True)
        t.start()
        ready.wait(timeout=1.0)
        # Give the watcher thread time to actually attempt acquire.
        time.sleep(0.1)
        # Lock should still be held by the worker.
        assert lock.owner == "worker"
        # Now release; watcher should unblock.
        lock.release("worker")
        finished.wait(timeout=2.0)
        t.join(timeout=1.0)
        assert observed == ["acquired"]

    def test_second_thread_times_out_when_first_holds_too_long(self) -> None:
        lock = BrowserLock()
        lock.acquire("worker", timeout=0.5)

        result: dict[str, bool] = {}

        def watcher() -> None:
            result["acquired"] = lock.acquire("watch", timeout=0.2)

        t = threading.Thread(target=watcher, daemon=True)
        t.start()
        t.join(timeout=2.0)
        assert result["acquired"] is False
        # Worker still holds; release for cleanup.
        lock.release("worker")

    def test_context_manager_raises_on_timeout(self) -> None:
        lock = BrowserLock()
        lock.acquire("worker", timeout=0.5)

        captured: dict[str, BaseException] = {}

        def watcher() -> None:
            try:
                with lock.acquired_by("watch", timeout=0.1):
                    pass
            except BrowserLockTimeout as exc:
                captured["error"] = exc

        t = threading.Thread(target=watcher, daemon=True)
        t.start()
        t.join(timeout=2.0)
        assert isinstance(captured.get("error"), BrowserLockTimeout)
        lock.release("worker")


# ---------------------------------------------------------------------------
# Wrong-thread release
# ---------------------------------------------------------------------------


class TestWrongThreadRelease:
    def test_release_from_non_owner_thread_is_logged_and_ignored(
        self,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        lock = BrowserLock()
        lock.acquire("worker", timeout=0.5)

        def releaser() -> None:
            lock.release("worker")

        caplog.set_level(logging.ERROR, logger="ai_comment_core.browser_lock")
        t = threading.Thread(target=releaser, daemon=True)
        t.start()
        t.join(timeout=1.0)
        # Lock is still held by the original owner thread.
        assert lock.is_held() is True
        assert any("release by thread" in r.message for r in caplog.records)
        # Cleanup.
        lock.release("worker")


# ---------------------------------------------------------------------------
# Stale-wait warning
# ---------------------------------------------------------------------------


class TestStaleWarning:
    def test_warning_emitted_after_warn_after(
        self,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        # warn_after of 0.1s so the second-thread acquire attempt
        # (timeout 0.3s) crosses the threshold once.
        lock = BrowserLock(warn_after_seconds=0.1, name="contended")
        lock.acquire("worker", timeout=0.5)

        caplog.set_level(logging.WARNING, logger="ai_comment_core.browser_lock")

        def watcher() -> None:
            lock.acquire("watch", timeout=0.3)  # will time out
            # On timeout, no underlying lock to release.

        t = threading.Thread(target=watcher, daemon=True)
        t.start()
        t.join(timeout=2.0)
        warnings = [r.message for r in caplog.records if r.levelno >= logging.WARNING]
        # At least one "still waiting" warning + one "timed out" warning expected.
        joined = "\n".join(warnings)
        assert "still waiting" in joined
        assert "timed out" in joined
        assert "contended" in joined  # name surfaced in log
        lock.release("worker")
