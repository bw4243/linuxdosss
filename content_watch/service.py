"""Watch lifecycle service (P3-2).

Thin control layer that the GUI (and any headless caller) uses to
orchestrate the watch background loop. The service:

- Owns the singleton :class:`~content_watch.runner.WatchRunner`.
- Exposes :meth:`start`, :meth:`stop`, :meth:`restart`, :meth:`is_running`
  and :meth:`snapshot` — the tiny surface the GUI tab needs.
- Keeps a few cheap pieces of in-memory telemetry (started_at,
  last_error, last_run_at) so the status panel (P3-3) has data to
  render before the scheduler (P3-4) lands.
 - Remains a thin lifecycle façade: the GUI/runtime layer injects the
   actual scan / push tick callbacks, while the service owns the runner,
   cadence, telemetry, and listener notifications.

Threading contract:

- Construction is cheap and never touches the runner.
- :meth:`start` / :meth:`stop` / :meth:`restart` are safe to call from
  any thread that is **not** the runner's own background thread; the
  internal lock keeps two GUI clicks from spawning two runners.
- :meth:`is_running` and :meth:`snapshot` are non-blocking and may be
  polled from the Tk main loop on a 3-second cadence (P3-3).
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Awaitable, Callable, Literal, Optional, Union

from content_watch.runner import WatchRunner, WatchRunnerError
from content_watch.watch_profile import (
    DEFAULT_PROFILE,
    WatchProfile,
    WatchSchedule,
)

logger = logging.getLogger(__name__)

WatchServiceState = Literal["stopped", "starting", "running", "stopping"]

# Callable shape for scan / push ticks: takes nothing, returns nothing
# (or a coroutine). The service awaits coroutines and offloads sync
# callables to a thread so a slow synchronous push does not stall the
# watch event loop.
TickCallback = Callable[[], Union[None, Awaitable[None]]]


@dataclass(frozen=True)
class WatchSnapshot:
    """Read-only view of the watch service state.

    Cheap to build and safe to pass between threads. Mirrors the
    contract :class:`~linux_do_gui_watch_tab._WatchTabViewState`
    consumes during the polling refresh added in P3-3.
    """

    state: WatchServiceState
    started_at: Optional[datetime]
    last_run_at: Optional[datetime]
    last_error: Optional[str]
    current_source: Optional[str]
    hits_total: int
    pending_count: int
    scan_interval_minutes: int = DEFAULT_PROFILE.schedule.scan_interval_minutes
    batch_push_interval_minutes: int = DEFAULT_PROFILE.schedule.batch_push_interval_minutes


@dataclass(frozen=True)
class _ServiceTelemetry:
    """Mutable bag of counters kept in sync via the service lock.

    Frozen on the wire (snapshots are immutable); the service rebuilds
    a new instance whenever any field changes.
    """

    started_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_error: Optional[str] = None
    current_source: Optional[str] = None
    hits_total: int = 0
    pending_count: int = 0


class WatchServiceError(RuntimeError):
    """Raised on misuse of the lifecycle API (e.g. stop-from-runner-thread)."""


class WatchService:
    """Single-instance lifecycle façade for the watch loop.

    Args:
        runner_factory: zero-arg callable producing a fresh
            :class:`WatchRunner`. Indirected so tests can inject a
            stub. Each :meth:`start` after a :meth:`stop` allocates a
            new runner — :class:`WatchRunner` rejects revival.
    """

    def __init__(
        self,
        *,
        runner_factory: Callable[[], WatchRunner] = WatchRunner,
        schedule_provider: Optional[Callable[[], WatchProfile]] = None,
        enabled_rule_count_provider: Optional[Callable[[], int]] = None,
        scan_callback: Optional[TickCallback] = None,
        push_callback: Optional[TickCallback] = None,
    ) -> None:
        self._runner_factory = runner_factory
        self._schedule_provider = schedule_provider or (lambda: DEFAULT_PROFILE)
        self._enabled_rule_count_provider = enabled_rule_count_provider
        self._scan_callback = scan_callback
        self._push_callback = push_callback
        self._runner: Optional[WatchRunner] = None
        self._lock = threading.Lock()
        self._state: WatchServiceState = "stopped"
        self._telemetry = _ServiceTelemetry()
        self._listeners: list[Callable[[WatchSnapshot], None]] = []
        self._active_schedule: WatchSchedule = DEFAULT_PROFILE.schedule
        # Scheduled task handles owned by the watch loop; populated on
        # start, cancelled on stop. Stored as :class:`asyncio.Future`
        # references returned by ``runner.submit``.
        self._tick_futures: list = []

    # ----- lifecycle ----------------------------------------------------

    def start(self) -> None:
        """Spin up the background runner. Idempotent while running.

        Reads the latest :class:`WatchProfile` via the configured
        ``schedule_provider`` so a restart picks up GUI edits without
        the GUI having to reach into the service. The active schedule
        is stored on the service so :meth:`snapshot` can report it.
        """
        with self._lock:
            if self._runner is not None and self._runner.is_running():
                return
            self._state = "starting"
            try:
                profile = self._resolve_profile()
                if self._enabled_rule_count_provider is not None:
                    try:
                        enabled_rule_count = int(self._enabled_rule_count_provider())
                    except Exception as exc:  # noqa: BLE001
                        raise WatchServiceError(
                            f"watch start failed: unable to inspect enabled rules: {exc}"
                        ) from exc
                    if enabled_rule_count <= 0:
                        self._state = "stopped"
                        self._telemetry = _ServiceTelemetry(
                            started_at=self._telemetry.started_at,
                            last_run_at=self._telemetry.last_run_at,
                            last_error="watch start refused: no enabled rules",
                            current_source=self._telemetry.current_source,
                            hits_total=self._telemetry.hits_total,
                            pending_count=self._telemetry.pending_count,
                        )
                        self._notify_listeners_locked()
                        raise WatchServiceError(
                            "watch start refused: no enabled rules"
                        )
                runner = self._runner_factory()
                runner.start()
            except WatchServiceError:
                raise
            except Exception as exc:  # noqa: BLE001 — surface failure, stay stopped
                self._state = "stopped"
                self._telemetry = _ServiceTelemetry(
                    started_at=self._telemetry.started_at,
                    last_run_at=self._telemetry.last_run_at,
                    last_error=str(exc),
                    current_source=None,
                    hits_total=self._telemetry.hits_total,
                    pending_count=self._telemetry.pending_count,
                )
                logger.exception("WatchService.start failed")
                self._notify_listeners_locked()
                raise WatchServiceError(f"watch start failed: {exc}") from exc
            self._runner = runner
            self._active_schedule = profile.schedule
            self._state = "running"
            self._telemetry = _ServiceTelemetry(
                started_at=datetime.now(tz=timezone.utc),
                last_run_at=self._telemetry.last_run_at,
                last_error=None,
                current_source=self._telemetry.current_source,
                hits_total=self._telemetry.hits_total,
                pending_count=self._telemetry.pending_count,
            )
            # Schedule scan + push tick loops onto the runner. Each
            # loop is independent so a slow scan does not delay a
            # batch flush and vice versa.
            self._tick_futures = self._submit_tick_loops_locked(runner)
            self._notify_listeners_locked()
        logger.info(
            "WatchService started (scan=%dm, push=%dm)",
            self._active_schedule.scan_interval_minutes,
            self._active_schedule.batch_push_interval_minutes,
        )

    def stop(self, *, timeout: float = 5.0) -> None:
        """Tear down the runner cleanly. Idempotent."""
        with self._lock:
            runner = self._runner
            if runner is None:
                # Already stopped — keep telemetry as-is so the status
                # panel can show "上次错误" history even after a clean
                # shutdown.
                self._state = "stopped"
                self._notify_listeners_locked()
                return
            self._state = "stopping"
            self._tick_futures = []
            self._notify_listeners_locked()
        # Run the actual stop outside the lock so a slow shutdown does
        # not block snapshot() / is_running() polls.
        try:
            runner.stop(timeout=timeout)
        except WatchRunnerError as exc:
            with self._lock:
                self._state = "running"  # caller should retry
                logger.error("WatchService.stop misuse: %s", exc)
                self._telemetry = _ServiceTelemetry(
                    started_at=self._telemetry.started_at,
                    last_run_at=self._telemetry.last_run_at,
                    last_error=str(exc),
                    current_source=self._telemetry.current_source,
                    hits_total=self._telemetry.hits_total,
                    pending_count=self._telemetry.pending_count,
                )
                self._notify_listeners_locked()
            raise WatchServiceError(f"watch stop misuse: {exc}") from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("WatchService.stop encountered an error")
            with self._lock:
                self._telemetry = _ServiceTelemetry(
                    started_at=self._telemetry.started_at,
                    last_run_at=self._telemetry.last_run_at,
                    last_error=str(exc),
                    current_source=self._telemetry.current_source,
                    hits_total=self._telemetry.hits_total,
                    pending_count=self._telemetry.pending_count,
                )
        finally:
            with self._lock:
                self._runner = None
                self._state = "stopped"
                self._notify_listeners_locked()
        logger.info("WatchService stopped")

    def restart(self, *, timeout: float = 5.0) -> None:
        """Stop then start. Telemetry from the previous run is preserved.

        Useful as the contract for "运行中修改后需要 restart 才生效"
        — the GUI calls :meth:`restart` after the user saves new
        schedule / rule changes.
        """
        self.stop(timeout=timeout)
        self.start()

    # ----- introspection ------------------------------------------------

    def is_running(self) -> bool:
        with self._lock:
            return self._state == "running" and self._runner is not None and self._runner.is_running()

    # ----- schedule -----------------------------------------------------

    @property
    def current_schedule(self) -> WatchSchedule:
        """The schedule the service was started with.

        Returns the default schedule until :meth:`start` runs at least
        once. Read for the GUI status display so users can see the
        cadence the running loop is actually using (which may differ
        from the saved profile if they have edited but not restarted).
        """
        with self._lock:
            return self._active_schedule

    def _resolve_profile(self) -> WatchProfile:
        try:
            profile = self._schedule_provider()
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "WatchService.start: schedule_provider raised (%s); using defaults",
                exc,
            )
            return DEFAULT_PROFILE
        if not isinstance(profile, WatchProfile):
            logger.warning(
                "WatchService.start: schedule_provider returned %r; using defaults",
                type(profile).__name__,
            )
            return DEFAULT_PROFILE
        return profile

    # ----- tick loops --------------------------------------------------

    def _submit_tick_loops_locked(self, runner: WatchRunner):
        """Schedule scan + push tick coroutines on the runner.

        Caller must hold ``self._lock``. Returns the list of futures
        so :meth:`stop` can drop the references after the runner
        cancels its tasks.
        """
        futures = []
        if self._scan_callback is not None:
            futures.append(
                runner.submit(
                    self._tick_loop(
                        "scan",
                        self._scan_callback,
                        self._active_schedule.scan_interval_seconds,
                    )
                )
            )
        if self._push_callback is not None:
            futures.append(
                runner.submit(
                    self._tick_loop(
                        "push",
                        self._push_callback,
                        self._active_schedule.batch_push_interval_seconds,
                    )
                )
            )
        return futures

    async def _tick_loop(
        self,
        name: str,
        callback: TickCallback,
        interval_seconds: float,
    ) -> None:
        """Drive a single tick callback on a fixed cadence.

        First fire is immediate so the user gets feedback right after
        clicking "启动" instead of waiting a full interval. Errors
        from the callback are recorded in telemetry but do not break
        the loop — the next tick still fires.
        """
        try:
            while True:
                started_at = datetime.now(tz=timezone.utc)
                try:
                    await self._invoke_tick(callback)
                    self.update_telemetry(
                        last_run_at=started_at,
                        last_error=None,
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 — single tick isolation
                    logger.exception("WatchService.%s tick failed", name)
                    self.update_telemetry(
                        last_run_at=started_at,
                        last_error=str(exc),
                    )
                await asyncio.sleep(interval_seconds)
        except asyncio.CancelledError:
            logger.debug("WatchService.%s tick loop cancelled", name)
            raise

    @staticmethod
    async def _invoke_tick(callback: TickCallback) -> None:
        """Await a coroutine callback or run a sync one in a thread.

        Sync callbacks are bridged via :func:`asyncio.to_thread` so a
        slow-IO scan does not stall the watch event loop. Tests that
        pass a plain ``Mock`` get the ``to_thread`` path automatically.
        """
        if inspect.iscoroutinefunction(callback):
            result = callback()
        else:
            result = await asyncio.to_thread(callback)
        if asyncio.iscoroutine(result) or inspect.isawaitable(result):
            await result
        elif result is None:
            return
        else:
            # Defensive: unexpected return shape (e.g. a Future)
            try:
                await asyncio.ensure_future(result)  # type: ignore[arg-type]
            except TypeError:
                logger.warning(
                    "WatchService tick callback returned non-awaitable %r; ignoring",
                    type(result).__name__,
                )

    def snapshot(self) -> WatchSnapshot:
        with self._lock:
            return WatchSnapshot(
                state=self._state,
                started_at=self._telemetry.started_at,
                last_run_at=self._telemetry.last_run_at,
                last_error=self._telemetry.last_error,
                current_source=self._telemetry.current_source,
                hits_total=self._telemetry.hits_total,
                pending_count=self._telemetry.pending_count,
                scan_interval_minutes=self._active_schedule.scan_interval_minutes,
                batch_push_interval_minutes=self._active_schedule.batch_push_interval_minutes,
            )

    # ----- telemetry mutators (used by P3-3 / P3-4 wiring) -------------

    def update_telemetry(
        self,
        *,
        last_run_at: Optional[datetime] = None,
        last_error: Optional[str] = ...,  # type: ignore[assignment]
        current_source: Optional[str] = ...,  # type: ignore[assignment]
        hits_total: Optional[int] = None,
        pending_count: Optional[int] = None,
    ) -> None:
        """Patch the in-memory telemetry. ``...`` means "leave unchanged".

        Sentinel-based update so callers can clear ``last_error`` /
        ``current_source`` by passing ``None`` explicitly without
        accidentally clobbering them when they only want to update a
        counter.
        """
        with self._lock:
            t = self._telemetry
            self._telemetry = _ServiceTelemetry(
                started_at=t.started_at,
                last_run_at=last_run_at if last_run_at is not None else t.last_run_at,
                last_error=t.last_error if last_error is ... else last_error,
                current_source=t.current_source if current_source is ... else current_source,
                hits_total=hits_total if hits_total is not None else t.hits_total,
                pending_count=pending_count if pending_count is not None else t.pending_count,
            )
            self._notify_listeners_locked()

    # ----- listener pattern --------------------------------------------

    def add_listener(self, listener: Callable[[WatchSnapshot], None]) -> None:
        """Subscribe to state-change notifications.

        The GUI tab uses this to flip start/stop button state and to
        update the tray icon menu when watch lifecycle changes happen
        from a non-Tk thread (e.g. a programmatic ``restart``).

        Listeners run **synchronously under the service lock**, so they
        must be cheap and non-blocking. Errors are logged and swallowed
        so one buggy listener does not break the service.
        """
        with self._lock:
            self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[WatchSnapshot], None]) -> None:
        with self._lock:
            try:
                self._listeners.remove(listener)
            except ValueError:
                pass

    def _notify_listeners_locked(self) -> None:
        """Notify under-lock — caller must already hold ``self._lock``."""
        snapshot = WatchSnapshot(
            state=self._state,
            started_at=self._telemetry.started_at,
            last_run_at=self._telemetry.last_run_at,
            last_error=self._telemetry.last_error,
            current_source=self._telemetry.current_source,
            hits_total=self._telemetry.hits_total,
            pending_count=self._telemetry.pending_count,
            scan_interval_minutes=self._active_schedule.scan_interval_minutes,
            batch_push_interval_minutes=self._active_schedule.batch_push_interval_minutes,
        )
        for listener in list(self._listeners):
            try:
                listener(snapshot)
            except Exception:  # noqa: BLE001 — listener safety
                logger.exception("WatchService listener raised; ignoring")


__all__ = [
    "WatchService",
    "WatchServiceError",
    "WatchServiceState",
    "WatchSnapshot",
]
