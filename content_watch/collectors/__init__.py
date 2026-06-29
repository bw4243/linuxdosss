"""content_watch.collectors — pluggable source-fetch backends (P1-1).

Two backends ship under this package:

- ``api_collector`` (P0-6): primary path, wraps
  :class:`ai_comment_core.api_scraper.LinuxDoAPIClient`.
- ``gui_collector`` (P0-7): fallback path, drives the GUI selenium
  session via the read-only helpers extracted in P0-5.

The :class:`Collector` protocol is the minimal contract both backends
must honour; :class:`CollectorDispatcher` chooses between them per
:class:`~ai_comment_core.monitor_source_parser.MonitorSource` based on
recent failure history (Plans.md §7: 3 consecutive API failures →
downgrade; retry every 30 min).

Source-level fallback rule (P1-1 DoD): a single ``fetch_topics`` call
falls back to the GUI collector at most **once**; the next call
honours the dispatcher's downgrade state but never recurses through
GUI → API → GUI within one call.
"""

from __future__ import annotations

import logging
import time
from typing import (
    Awaitable,
    Dict,
    List,
    Optional,
    Protocol,
    Tuple,
    runtime_checkable,
)

from ai_comment_core.api_scraper import Reply, TopicContent
from ai_comment_core.monitor_source_parser import MonitorSource

from content_watch.models import WatchCollectorKind, WatchItem

logger = logging.getLogger(__name__)


class CollectorFetchError(RuntimeError):
    """Raised when a collector fetch fails and the caller needs context.

    The dispatcher may attempt API → GUI one-shot fallback within a
    single ``fetch_topics`` call. If the final attempted collector still
    fails, upstream code (scanner / runner telemetry) needs to know which
    collector actually failed rather than guessing from current downgrade
    state. This exception preserves that last-attempted ``collector_kind``
    while remaining a ``RuntimeError`` for existing callers/tests.
    """

    def __init__(
        self,
        message: str,
        *,
        collector_kind: WatchCollectorKind,
        cause: BaseException,
        category: str = "unknown",
    ) -> None:
        super().__init__(message)
        self.collector_kind = collector_kind
        self.cause = cause
        self.category = category


@runtime_checkable
class Collector(Protocol):
    """Minimal async surface every collector backend implements.

    The string ``KIND`` is one of the values allowed by
    :data:`content_watch.models.WatchCollectorKind` so a ``WatchRun``
    built from ``collector.KIND`` is well-typed.
    """

    KIND: WatchCollectorKind

    def fetch_topics(
        self, source: MonitorSource
    ) -> Awaitable[Tuple[List[WatchItem], str]]:
        ...

    def fetch_topic_content(
        self, topic_id: int, *, max_replies: int | None = None
    ) -> Awaitable[Optional[TopicContent]]:
        ...

    def fetch_topic_replies(
        self, topic_id: int
    ) -> Awaitable[List[Reply]]:
        ...


class CollectorDispatcher:
    """Pick API / GUI per source and handle one-shot fallback.

    State per source key:

    - ``_fail_counts[key]``    consecutive failures on the *primary*
      collector. Reset to 0 after any success on the primary.
    - ``_downgraded_at[key]``  ``time.monotonic()`` timestamp captured
      when ``_fail_counts[key]`` first reached the threshold. While
      this entry is fresher than ``retry_minutes``, ``get_collector``
      returns the GUI collector for the source. After the retry
      window elapses the key is cleared and the dispatcher tries the
      API again, ready to re-downgrade if it fails afresh.

    GUI collector is optional: when ``None`` (e.g. headless / tests)
    the dispatcher simply always returns the API collector and never
    falls back.
    """

    def __init__(
        self,
        api_collector: Collector,
        gui_collector: Optional[Collector] = None,
        *,
        failure_threshold: int = 3,
        retry_minutes: int = 30,
        clock: Optional[callable] = None,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError(
                f"failure_threshold must be >= 1, got {failure_threshold}"
            )
        if retry_minutes < 1:
            raise ValueError(f"retry_minutes must be >= 1, got {retry_minutes}")
        self._api = api_collector
        self._gui = gui_collector
        self._failure_threshold = failure_threshold
        self._retry_seconds = retry_minutes * 60
        self._fail_counts: Dict[str, int] = {}
        self._downgraded_at: Dict[str, float] = {}
        self._clock = clock or time.monotonic

    # ----- selection ----------------------------------------------------

    def get_collector(self, source: MonitorSource) -> Collector:
        """Return whichever collector should service this source.

        The decision is purely based on the dispatcher's downgrade
        state for ``source.key``; it has no side effects so callers
        can use it both for the actual fetch and for telemetry /
        logging without skewing failure counts.
        """
        if self._gui is None:
            return self._api
        key = source.key
        if key in self._downgraded_at:
            elapsed = self._clock() - self._downgraded_at[key]
            if elapsed >= self._retry_seconds:
                # Retry window elapsed → clear and try API again. If
                # the API still fails this round, mark_failure() will
                # re-downgrade on the same threshold.
                self._downgraded_at.pop(key, None)
                self._fail_counts[key] = 0
                logger.info(
                    "Dispatcher: retry window elapsed for %r, retrying API",
                    key,
                )
                return self._api
            return self._gui
        return self._api

    # ----- fetch with one-shot fallback ---------------------------------

    async def fetch_topics(
        self, source: MonitorSource
    ) -> Tuple[List[WatchItem], str, WatchCollectorKind]:
        """Fetch topics for one source, falling back to GUI at most once.

        Returns ``(items, method, collector_kind)``:

        - ``items``           the raw :class:`WatchItem` list (empty
          on a successful but empty source — not a failure).
        - ``method``          collector-specific marker (``json``,
          ``html``, ``browser``, ``failed``); the scanner records
          this on :class:`~content_watch.models.WatchRun`.
        - ``collector_kind``  which collector actually produced the
          items, so ``WatchRun.collector`` is faithful to reality.

        Failure semantics:

        - The primary collector raises → record failure, fall back
          to GUI iff configured, return GUI's result. Re-raise if
          GUI also fails.
        - The primary returns ``method == "failed"`` (the API
          collector marks total source-fetch loss this way) → treat
          identically to an exception for failure-counting and
          fallback purposes.
        - GUI fallback is **one-shot**: a single ``fetch_topics``
          call never tries API → GUI → API. Subsequent calls honour
          the updated downgrade state.
        """
        primary = self.get_collector(source)
        primary_kind = primary.KIND
        try:
            items, method = await primary.fetch_topics(source)
        except Exception as exc:  # noqa: BLE001 — we re-raise after logging
            self._record_failure(source, primary)
            return await self._fallback_or_reraise(source, primary, exc)

        if method == "failed":
            self._record_failure(source, primary)
            fallback = self._fallback_collector(primary)
            if fallback is None:
                return items, method, primary_kind
            return await self._do_fallback(source, primary, fallback)

        self._record_success(source, primary)
        return items, method, primary_kind

    # ----- internals ----------------------------------------------------

    def _fallback_collector(self, primary: Collector) -> Optional[Collector]:
        """Pick the *other* collector iff one-shot fallback is allowed.

        Fallback is only valid in the API → GUI direction; once we
        are on GUI we don't loop back to API within one call.
        """
        if primary is self._api and self._gui is not None:
            return self._gui
        return None

    async def _fallback_or_reraise(
        self,
        source: MonitorSource,
        primary: Collector,
        primary_exc: BaseException,
    ) -> Tuple[List[WatchItem], str, WatchCollectorKind]:
        fallback = self._fallback_collector(primary)
        if fallback is None:
            if isinstance(primary_exc, CollectorFetchError):
                raise primary_exc
            raise CollectorFetchError(
                str(primary_exc) or primary_exc.__class__.__name__,
                collector_kind=primary.KIND,
                cause=primary_exc,
                category=getattr(primary_exc, "category", "unknown"),
            ) from primary_exc
        return await self._do_fallback(source, primary, fallback)

    async def _do_fallback(
        self,
        source: MonitorSource,
        primary: Collector,
        fallback: Collector,
    ) -> Tuple[List[WatchItem], str, WatchCollectorKind]:
        logger.warning(
            "Dispatcher: %s collector failed on %r, falling back to %s",
            primary.KIND,
            source.key,
            fallback.KIND,
        )
        # NOTE: a single fetch_topics call performs one fallback. We
        # do NOT wrap this call in another try/except that would loop
        # back to the API — Plans.md P1-1 DoD pins one-shot fallback.
        try:
            items, method = await fallback.fetch_topics(source)
        except Exception as exc:  # noqa: BLE001 — preserve final collector kind
            raise CollectorFetchError(
                str(exc) or exc.__class__.__name__,
                collector_kind=fallback.KIND,
                cause=exc,
                category=getattr(exc, "category", "unknown"),
            ) from exc
        return items, method, fallback.KIND

    def _record_success(
        self, source: MonitorSource, collector: Collector
    ) -> None:
        # Only success on the primary (API) clears downgrade state;
        # success on the GUI fallback should not falsely advertise
        # that the API has recovered.
        if collector is not self._api:
            return
        self._fail_counts[source.key] = 0
        self._downgraded_at.pop(source.key, None)

    def _record_failure(
        self, source: MonitorSource, collector: Collector
    ) -> None:
        if collector is not self._api:
            # GUI fallback failures aren't counted here; the dispatcher
            # has nothing else to fall back to and the caller will
            # surface the error via the raised exception.
            return
        if self._gui is None:
            # No fallback available — track the count for telemetry
            # but never enter downgrade state.
            self._fail_counts[source.key] = (
                self._fail_counts.get(source.key, 0) + 1
            )
            return
        count = self._fail_counts.get(source.key, 0) + 1
        self._fail_counts[source.key] = count
        if count >= self._failure_threshold and source.key not in self._downgraded_at:
            self._downgraded_at[source.key] = self._clock()
            logger.warning(
                "Dispatcher: %r downgraded to GUI after %d API failures",
                source.key,
                count,
            )


def get_collector(
    dispatcher: CollectorDispatcher, source: MonitorSource
) -> Collector:
    """Free-function form of :meth:`CollectorDispatcher.get_collector`.

    Kept as a small convenience for call sites that already hold the
    dispatcher and only want the selection (e.g. logging which
    collector *would* run without paying for a fetch).
    """
    return dispatcher.get_collector(source)


__all__ = [
    "Collector",
    "CollectorDispatcher",
    "CollectorFetchError",
    "get_collector",
]
