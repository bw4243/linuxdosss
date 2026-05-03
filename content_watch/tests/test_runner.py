"""Tests for content_watch.runner (P0-3).

Lifecycle is the contract: anything that flips ``is_running`` or moves
work onto / off of the watch loop deserves a test, since downstream
collectors will depend on this surface.

Every test creates its own ``WatchRunner`` and tears it down in a
``finally`` so a failed assertion can't leave a thread alive across
tests. ``pytest -v`` should complete in under a second.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import threading
import time
from typing import Any

import pytest

from content_watch.runner import WatchRunner, WatchRunnerError


def _run(runner: WatchRunner, coro, *, timeout: float = 2.0) -> Any:
    """Submit a coroutine and wait for the result; raises on timeout."""
    return runner.submit(coro).result(timeout=timeout)


# ---------------------------------------------------------------------------
# Start / stop
# ---------------------------------------------------------------------------


class TestLifecycle:
    def test_initial_state_not_running(self) -> None:
        runner = WatchRunner()
        assert runner.is_running() is False

    def test_start_makes_runner_running(self) -> None:
        runner = WatchRunner()
        try:
            runner.start()
            assert runner.is_running() is True
            assert runner.loop.is_running() is True
        finally:
            runner.stop()

    def test_start_is_idempotent_while_running(self) -> None:
        runner = WatchRunner()
        try:
            runner.start()
            first_thread = runner._thread
            first_loop = runner.loop
            runner.start()  # should be a no-op
            assert runner._thread is first_thread
            assert runner.loop is first_loop
        finally:
            runner.stop()

    def test_stop_marks_runner_stopped(self) -> None:
        runner = WatchRunner()
        runner.start()
        runner.stop()
        assert runner.is_running() is False
        assert runner.loop.is_closed() is True

    def test_stop_is_idempotent(self) -> None:
        runner = WatchRunner()
        runner.start()
        runner.stop()
        runner.stop()  # second call should be a no-op
        assert runner.is_running() is False

    def test_stop_without_start_is_noop(self) -> None:
        runner = WatchRunner()
        runner.stop()  # nothing to tear down
        assert runner.is_running() is False

    def test_start_after_stop_rejected(self) -> None:
        runner = WatchRunner()
        runner.start()
        runner.stop()
        with pytest.raises(WatchRunnerError, match="stopped"):
            runner.start()

    def test_join_after_stop_returns(self) -> None:
        runner = WatchRunner()
        runner.start()
        runner.stop()
        runner.join(timeout=1.0)  # already joined; should return promptly


# ---------------------------------------------------------------------------
# Submit
# ---------------------------------------------------------------------------


class TestSubmit:
    def test_submit_returns_concurrent_future(self) -> None:
        runner = WatchRunner()
        try:
            runner.start()

            async def echo() -> int:
                return 42

            fut = runner.submit(echo())
            assert isinstance(fut, concurrent.futures.Future)
            assert fut.result(timeout=2.0) == 42
        finally:
            runner.stop()

    def test_submit_runs_on_dedicated_loop(self) -> None:
        """The coroutine must execute on the runner's loop, not the caller's."""
        runner = WatchRunner()
        try:
            runner.start()

            async def loop_id() -> int:
                return id(asyncio.get_event_loop())

            seen_loop_id = _run(runner, loop_id())
            assert seen_loop_id == id(runner.loop)
        finally:
            runner.stop()

    def test_submit_runs_on_dedicated_thread(self) -> None:
        """Coroutine must execute on the watch thread, not the test thread."""
        runner = WatchRunner()
        try:
            runner.start()
            test_thread_id = threading.get_ident()

            async def thread_id() -> int:
                return threading.get_ident()

            seen_thread_id = _run(runner, thread_id())
            assert seen_thread_id != test_thread_id
            assert seen_thread_id == runner._thread.ident  # type: ignore[union-attr]
        finally:
            runner.stop()

    def test_submit_before_start_raises(self) -> None:
        runner = WatchRunner()

        async def noop() -> None:
            pass

        coro = noop()
        with pytest.raises(WatchRunnerError, match="not been started"):
            runner.submit(coro)
        # Don't leak the unawaited coroutine.
        coro.close()

    def test_submit_after_stop_raises(self) -> None:
        runner = WatchRunner()
        runner.start()
        runner.stop()

        async def noop() -> None:
            pass

        coro = noop()
        with pytest.raises(WatchRunnerError, match="stopped"):
            runner.submit(coro)
        coro.close()

    def test_submit_non_coroutine_raises(self) -> None:
        runner = WatchRunner()
        try:
            runner.start()
            with pytest.raises(TypeError, match="coroutine"):
                runner.submit(lambda: None)  # type: ignore[arg-type]
        finally:
            runner.stop()

    def test_submit_propagates_exceptions(self) -> None:
        runner = WatchRunner()
        try:
            runner.start()

            async def boom() -> None:
                raise ValueError("expected")

            fut = runner.submit(boom())
            with pytest.raises(ValueError, match="expected"):
                fut.result(timeout=2.0)
        finally:
            runner.stop()


# ---------------------------------------------------------------------------
# Pending task cancellation
# ---------------------------------------------------------------------------


class TestShutdownCancelsPending:
    def test_long_running_task_is_cancelled_on_stop(self) -> None:
        """A submitted task that is still pending when stop() runs must
        receive CancelledError instead of leaking past loop teardown."""
        runner = WatchRunner()
        runner.start()

        cancelled = threading.Event()

        async def long_running() -> None:
            try:
                await asyncio.sleep(60.0)
            except asyncio.CancelledError:
                cancelled.set()
                raise

        fut = runner.submit(long_running())
        # Give the coroutine a moment to actually start sleeping.
        time.sleep(0.05)
        runner.stop()

        assert cancelled.is_set(), "pending task should have observed CancelledError"
        # The future should reflect cancellation/error rather than success.
        assert fut.done()
        with pytest.raises((concurrent.futures.CancelledError, asyncio.CancelledError)):
            fut.result(timeout=1.0)


# ---------------------------------------------------------------------------
# Independence from any caller-side loop
# ---------------------------------------------------------------------------


class TestLoopIndependence:
    def test_runner_loop_is_not_main_thread_loop(self) -> None:
        """The watch loop must not be the loop sitting on the calling
        thread (would defeat the whole reason it's a separate thread)."""
        runner = WatchRunner()
        try:
            runner.start()
            # Avoid asyncio.get_event_loop() in 3.12+: use the policy
            # if a loop happens to be installed; just check by id.
            try:
                main_loop = asyncio.get_event_loop_policy().get_event_loop()
            except RuntimeError:
                main_loop = None
            if main_loop is not None:
                assert runner.loop is not main_loop
            assert runner.loop.is_running() is True
        finally:
            runner.stop()

    def test_two_runners_have_distinct_loops(self) -> None:
        a = WatchRunner(name="a")
        b = WatchRunner(name="b")
        try:
            a.start()
            b.start()
            assert a.loop is not b.loop
            assert a._thread is not b._thread  # type: ignore[union-attr]
        finally:
            a.stop()
            b.stop()
