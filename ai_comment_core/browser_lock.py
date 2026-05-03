"""BrowserLock — cross-flow mutex for the GUI selenium browser session.

Lives in ``ai_comment_core/`` (production core) rather than
``content_watch/`` because every flow that touches the browser session
(brush / like / AI reply / watch fallback) needs to acquire it; the
class is shared infrastructure, not a watch-only construct.

Why not ``threading.Lock`` directly?

- Browser flows nest naturally (e.g. ``_browse_selected_topics`` →
  ``browse_topic`` → ``_safe_get`` → ``_fetch_topic_payload``). A
  plain ``Lock`` would deadlock the same thread; a plain ``RLock``
  cannot expose ``locked()`` introspection or owner labels.
- We want diagnostic visibility ("who holds the browser right now,
  and for how long?") without having to sprinkle ``log.info`` calls at
  every call site.
- We want a soft "stale" warning during long waits so a stuck flow
  shows up in logs before someone files a "GUI hangs forever" bug.

Design:

- A ``threading.Lock`` plus manual depth + owner-thread bookkeeping
  for re-entry. The same thread re-entering bumps depth without
  touching the underlying lock; cross-thread acquire blocks normally.
- ``acquire(owner, timeout=N)`` returns ``True`` / ``False`` so call
  sites can decide whether to back off. ``acquired_by(owner, timeout)``
  is the recommended context-manager wrapper that raises
  :class:`BrowserLockTimeout` on failure.
- Stale warning fires once when the wait exceeds
  ``warn_after_seconds``; a second log entry is emitted on the final
  timeout if we never acquired.
- We deliberately do NOT force-release a stuck lock. A wedged
  selenium driver is a real failure that needs human attention; quietly
  stealing the lock would mask that.

P0-4 introduces only the lock itself plus a ``Bot._browser_lock``
attribute and a ``Bot.acquired_browser`` convenience wrapper. Existing
brush / like / AI paths are not yet wrapped — they run on a single
worker thread so they don't compete with each other today; the lock
becomes load-bearing once the watch sprint adds its second thread (P0-7
gui_collector).
"""

from __future__ import annotations

import logging
import threading
import time
from contextlib import contextmanager
from typing import Iterator, Optional

logger = logging.getLogger(__name__)


class BrowserLockTimeout(TimeoutError):
    """Raised by :meth:`BrowserLock.acquired_by` when acquire times out."""


class BrowserLock:
    """Cross-thread mutex with same-thread re-entry and owner tracking.

    Args:
        warn_after_seconds: emit a single warning when a cross-thread
            ``acquire`` has been waiting this long. Use a non-positive
            value to disable.
        name: surfaced in log messages so multiple lock instances stay
            distinguishable.
    """

    def __init__(
        self,
        *,
        warn_after_seconds: float = 60.0,
        name: str = "browser-lock",
    ) -> None:
        self._lock = threading.Lock()
        self._owner_thread: Optional[int] = None
        self._owner_label: Optional[str] = None
        self._owner_at: Optional[float] = None
        self._depth: int = 0
        self._meta = threading.Lock()
        self._warn_after = warn_after_seconds
        self._name = name

    # ----- core API -----------------------------------------------------

    def acquire(self, owner: str, *, timeout: float = 30.0) -> bool:
        """Acquire the lock. Returns True on success, False on timeout.

        Same-thread re-entry is free (just bumps a depth counter); the
        underlying ``threading.Lock`` is only contended across threads.
        """
        if not isinstance(owner, str) or not owner:
            raise ValueError("BrowserLock.acquire: owner must be a non-empty string")

        ident = threading.get_ident()
        # Same-thread re-entry: no need to touch the underlying lock.
        with self._meta:
            if self._owner_thread == ident:
                self._depth += 1
                self._owner_label = owner  # latest re-entrant label wins
                return True

        deadline = time.monotonic() + max(0.0, timeout)
        warn_at = (
            time.monotonic() + self._warn_after if self._warn_after > 0 else None
        )
        warned = False

        while True:
            now = time.monotonic()
            remaining = deadline - now
            # Acquire in chunks so we can interleave the warning check.
            chunk = max(0.0, min(0.25, remaining))
            if chunk > 0:
                acquired = self._lock.acquire(blocking=True, timeout=chunk)
            else:
                acquired = self._lock.acquire(blocking=False)

            if acquired:
                with self._meta:
                    self._owner_thread = ident
                    self._owner_label = owner
                    self._owner_at = time.monotonic()
                    self._depth = 1
                return True

            now = time.monotonic()
            if now >= deadline:
                self._warn(owner, kind="timed out")
                return False
            if warn_at is not None and not warned and now >= warn_at:
                self._warn(owner, kind="still waiting")
                warned = True

    def release(self, owner: str) -> None:
        """Release once. Must be called by the owning thread.

        A release from a non-owning thread is logged and ignored —
        crashing here would obscure the real bug (the wrong-thread call
        site) behind a stack trace from the lock.
        """
        ident = threading.get_ident()
        should_release_underlying = False
        with self._meta:
            if self._owner_thread != ident:
                logger.error(
                    "BrowserLock %s: release by thread %d but owner thread is %s "
                    "(label=%r); ignoring",
                    self._name,
                    ident,
                    self._owner_thread,
                    owner,
                )
                return
            self._depth -= 1
            if self._depth <= 0:
                self._owner_thread = None
                self._owner_label = None
                self._owner_at = None
                self._depth = 0
                should_release_underlying = True

        if should_release_underlying:
            try:
                self._lock.release()
            except RuntimeError as exc:
                logger.error(
                    "BrowserLock %s: underlying lock release failed: %s",
                    self._name,
                    exc,
                )

    @contextmanager
    def acquired_by(
        self,
        owner: str,
        *,
        timeout: float = 30.0,
    ) -> Iterator[None]:
        """Context-manager wrapper. Raises :class:`BrowserLockTimeout` on timeout."""
        if not self.acquire(owner, timeout=timeout):
            raise BrowserLockTimeout(
                f"BrowserLock {self._name}: {owner} could not acquire within {timeout}s"
            )
        try:
            yield
        finally:
            self.release(owner)

    # ----- introspection ------------------------------------------------

    @property
    def owner(self) -> Optional[str]:
        """Current owner label, or ``None`` if free."""
        with self._meta:
            return self._owner_label

    def is_held(self) -> bool:
        """True iff the lock is held by some thread."""
        with self._meta:
            return self._owner_thread is not None

    def held_for(self) -> Optional[float]:
        """Seconds since the current owner first acquired, or None."""
        with self._meta:
            if self._owner_at is None:
                return None
            return time.monotonic() - self._owner_at

    @property
    def name(self) -> str:
        return self._name

    # ----- internals ----------------------------------------------------

    def _warn(self, would_be_owner: str, *, kind: str) -> None:
        with self._meta:
            current_label = self._owner_label
            held = (
                time.monotonic() - self._owner_at
                if self._owner_at is not None
                else 0.0
            )
        logger.warning(
            "BrowserLock %s: %s %s; current owner %r held for %.1fs",
            self._name,
            would_be_owner,
            kind,
            current_label,
            held,
        )


__all__ = ["BrowserLock", "BrowserLockTimeout"]
