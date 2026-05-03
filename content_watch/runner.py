"""Watch-mode background runner (P0-3).

A ``WatchRunner`` owns:

- a dedicated daemon ``threading.Thread``
- a dedicated ``asyncio`` event loop running ``run_forever()`` on that
  thread

External callers (the GUI, the scheduler in P3-4, the collectors in
P0-6/P0-7) submit coroutines via :meth:`WatchRunner.submit`, which
schedules them on the watch loop with
``asyncio.run_coroutine_threadsafe`` and returns a
``concurrent.futures.Future``.

Why a dedicated loop instead of reusing ``Bot._ai_loop``?

``Bot._ai_loop`` (in ``linux_do_gui.py``) is a lazily-created loop that
runs synchronously inside the GUI worker thread via
``run_until_complete``. It is not a persistent background loop and it
serializes with the AI-reply path. The watch sprint deliberately runs
on its own thread and its own loop so:

  * watch and AI reply cannot deadlock each other through a shared loop
  * a slow watch task cannot starve AI reply, and vice versa
  * ``asyncio.run`` is never used at the call site (Plans.md sprint
    constraint: "异步只走 watch 专属后台 loop；不使用裸 asyncio.run")

The runner is small on purpose. It does NOT own scheduling cadence,
collectors, or the rule engine — those land in later P0/P1 tasks. It
only handles thread/loop lifecycle.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import threading
from typing import Any, Awaitable, Coroutine, Optional

logger = logging.getLogger(__name__)


class WatchRunnerError(RuntimeError):
    """Raised on lifecycle misuse (submit before start, double-start, etc.)."""


class WatchRunner:
    """Owns a dedicated thread + event loop for the watch subsystem.

    Lifecycle:

        runner = WatchRunner()
        runner.start()                        # blocks until loop is live
        fut = runner.submit(some_coroutine()) # returns concurrent.futures.Future
        result = fut.result(timeout=10)
        runner.stop()                         # cancels pending, joins thread

    Re-entrancy:
        - :meth:`start` is idempotent while the runner is running and
          rejected after :meth:`stop` (call ``start`` on a fresh
          instance instead — explicit lifecycle, not implicit revival).
        - :meth:`stop` is idempotent.
        - :meth:`submit` after :meth:`stop` raises ``WatchRunnerError``.
    """

    def __init__(self, *, name: str = "watch-runner") -> None:
        self._name = name
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        # set() once the thread has installed its loop and is about to
        # call run_forever(); start() blocks on this so submit() can be
        # called immediately without races.
        self._ready = threading.Event()
        # set() after stop() has fully torn down. Distinct from _ready
        # because we want to reject submit() between "stop requested"
        # and "thread joined".
        self._stopped = threading.Event()
        # guards transitions through start/stop so two threads can't
        # spawn two background threads or close the loop twice.
        self._state_lock = threading.Lock()

    # ----- lifecycle ----------------------------------------------------

    def start(self) -> None:
        """Spawn the background thread and wait until the loop is live.

        Idempotent while running. After :meth:`stop`, raises
        :class:`WatchRunnerError` — start a fresh runner instead.
        """
        with self._state_lock:
            if self._stopped.is_set():
                raise WatchRunnerError(
                    "WatchRunner has been stopped; create a new instance"
                )
            if self._thread is not None and self._thread.is_alive():
                # Idempotent: already running.
                return
            self._ready.clear()
            self._thread = threading.Thread(
                target=self._thread_main,
                name=self._name,
                daemon=True,
            )
            self._thread.start()

        # Released the lock before waiting so the thread can finish
        # setting up. If start-up blocks indefinitely something is
        # very wrong; the bounded wait surfaces it instead of hanging.
        if not self._ready.wait(timeout=5.0):
            raise WatchRunnerError(
                "WatchRunner background loop did not become ready within 5s"
            )
        logger.debug("WatchRunner %s started", self._name)

    def stop(self, *, timeout: float = 5.0) -> None:
        """Cancel pending tasks, stop the loop, join the thread, close the loop.

        Idempotent. Safe to call from any thread other than the runner's
        own background thread. Calling from the runner thread itself
        would deadlock on ``thread.join`` and is rejected.
        """
        with self._state_lock:
            if self._stopped.is_set():
                return
            thread = self._thread
            loop = self._loop
            self._stopped.set()

        if thread is None or loop is None:
            # start() was never called — nothing to tear down.
            return

        if threading.current_thread() is thread:
            raise WatchRunnerError(
                "WatchRunner.stop() must not be called from the runner's own thread"
            )

        # Schedule the shutdown coroutine on the loop. We can't simply
        # call loop.stop(): that would leave pending tasks dangling and
        # generate "Task was destroyed but it is pending!" warnings on
        # loop.close().
        try:
            future = asyncio.run_coroutine_threadsafe(self._shutdown(), loop)
            future.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            logger.warning(
                "WatchRunner %s shutdown coroutine did not complete in %.1fs; "
                "forcing loop.stop()",
                self._name,
                timeout,
            )
            loop.call_soon_threadsafe(loop.stop)
        except Exception:  # noqa: BLE001 — log and continue tearing down
            logger.exception(
                "WatchRunner %s shutdown coroutine raised; forcing loop.stop()",
                self._name,
            )
            loop.call_soon_threadsafe(loop.stop)

        thread.join(timeout=timeout)
        if thread.is_alive():
            logger.error(
                "WatchRunner %s thread did not exit within %.1fs after stop",
                self._name,
                timeout,
            )

        # Loop is no longer running by this point; safe to close.
        try:
            if not loop.is_closed():
                loop.close()
        except Exception:  # noqa: BLE001
            logger.exception("WatchRunner %s loop.close() failed", self._name)
        logger.debug("WatchRunner %s stopped", self._name)

    def join(self, *, timeout: Optional[float] = None) -> None:
        """Block until the background thread exits.

        Does not request shutdown — call :meth:`stop` first. Mirrors
        ``threading.Thread.join`` semantics for ergonomic parity.
        """
        thread = self._thread
        if thread is None:
            return
        thread.join(timeout=timeout)

    # ----- submission ---------------------------------------------------

    def submit(
        self,
        coro: Coroutine[Any, Any, Any] | Awaitable[Any],
    ) -> concurrent.futures.Future:
        """Schedule a coroutine on the watch loop, return a thread-safe Future.

        The caller MUST own the coroutine: passing the same coroutine
        object twice will raise on the second submit just as
        ``asyncio.run_coroutine_threadsafe`` does.
        """
        if self._stopped.is_set():
            raise WatchRunnerError("WatchRunner is stopped; cannot submit")
        loop = self._loop
        if loop is None or not self._ready.is_set():
            raise WatchRunnerError("WatchRunner has not been started")
        if not asyncio.iscoroutine(coro):
            # Accept Awaitable but require a coroutine for the threadsafe
            # primitive; callers passing a Future should use it directly.
            raise TypeError(
                f"WatchRunner.submit expected a coroutine, got {type(coro).__name__}"
            )
        return asyncio.run_coroutine_threadsafe(coro, loop)

    # ----- introspection ------------------------------------------------

    def is_running(self) -> bool:
        """True iff the background loop is alive and accepting work."""
        return (
            self._thread is not None
            and self._thread.is_alive()
            and self._ready.is_set()
            and not self._stopped.is_set()
        )

    @property
    def loop(self) -> asyncio.AbstractEventLoop:
        """The dedicated event loop. Raises if the runner has not started.

        Tests need direct access to assert the loop is genuinely
        independent from any other loop in the process; production code
        should prefer :meth:`submit` and not touch the loop directly.
        """
        if self._loop is None:
            raise WatchRunnerError("WatchRunner has not been started")
        return self._loop

    # ----- internals ----------------------------------------------------

    def _thread_main(self) -> None:
        """Body of the background thread: install loop, run forever."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        # Signal readiness via call_soon so we know the loop has
        # actually started processing callbacks. Setting _ready before
        # run_forever() leaves a small window where submit() could race
        # ahead of the first iteration, which works in practice but is
        # not reassuring.
        loop.call_soon(self._ready.set)
        try:
            loop.run_forever()
        finally:
            try:
                # Drain any callbacks scheduled with call_soon_threadsafe
                # after loop.stop() but before this finally block.
                loop.run_until_complete(asyncio.sleep(0))
            except Exception:  # noqa: BLE001
                pass

    async def _shutdown(self) -> None:
        """Cancel pending tasks then stop the loop. Runs ON the loop."""
        loop = asyncio.get_event_loop()
        # Exclude this very coroutine, which is itself a Task on the loop.
        current = asyncio.current_task()
        pending = [t for t in asyncio.all_tasks(loop) if t is not current]
        for task in pending:
            task.cancel()
        if pending:
            # gather with return_exceptions=True so a single misbehaving
            # task does not prevent the rest from being awaited / cleaned.
            await asyncio.gather(*pending, return_exceptions=True)
        loop.stop()


__all__ = ["WatchRunner", "WatchRunnerError"]
