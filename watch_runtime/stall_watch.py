"""Watch stall detection (07-26 incident follow-up).

Between 07-16 and 07-26 the production watch loop sat dead for ten days
without anyone noticing. The self-heal task bounds recoverable outages;
this module covers the "someone must be told when it does not recover"
half: a periodic Web Admin task evaluates the freshness of the newest
*successful* ``watch_runs`` row and raises a rate-limited system alert
(in-app + configured external channels) when it exceeds the configured
threshold.

Pure logic lives here so it is trivially unit-testable; the periodic
task itself is an asyncio task inside ``web_admin.app`` lifespan (it
must work even when the watch service is stopped — that is precisely
the failure it detects).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .system_alerts import SystemAlertDispatcher, SystemAlertEvent

logger = logging.getLogger(__name__)

STATE_UNKNOWN = "unknown"
STATE_OK = "ok"
STATE_STALLED = "stalled"


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def evaluate_stall(
    last_ok_at: Optional[datetime],
    now: datetime,
    threshold_minutes: int,
) -> str:
    """Classify watch freshness.

    Returns:
        ``"ok"``      — fresh success record, or alerting disabled
                        (``threshold_minutes <= 0``).
        ``"unknown"`` — no successful run has ever been recorded (cold
                        start); never alerts so a fresh install stays
                        quiet.
        ``"stalled"`` — newest successful run is older than the
                        threshold.
    """
    if int(threshold_minutes) <= 0:
        return STATE_OK
    if last_ok_at is None:
        return STATE_UNKNOWN
    age = _as_utc(now) - _as_utc(last_ok_at)
    if age > timedelta(minutes=int(threshold_minutes)):
        return STATE_STALLED
    return STATE_OK


def build_stall_event(
    state: str,
    *,
    last_ok_at: Optional[datetime],
    threshold_minutes: int,
) -> Optional[SystemAlertEvent]:
    """Map a stall state to a system alert event (or ``None``).

    ``unknown`` produces no event. ``ok`` produces a recovery event —
    the dispatcher only delivers it when a stall alert is currently
    open, so steady-state ok checks stay silent.
    """
    if state == STATE_STALLED:
        last_text = _as_utc(last_ok_at).isoformat() if last_ok_at is not None else "never"
        return SystemAlertEvent(
            component="watch",
            key="stall",
            status="error",
            category="stalled",
            detail=(
                f"no successful watch scan since {last_text} "
                f"(threshold {int(threshold_minutes)} min)"
            ),
            consecutive_failures=1,
            notify_external=True,
        )
    if state == STATE_OK:
        return SystemAlertEvent(
            component="watch",
            key="stall",
            status="ok",
            category=None,
            detail="watch scans are succeeding again",
            consecutive_failures=0,
            notify_external=True,
        )
    return None


def run_stall_check(
    *,
    store: Any,
    dispatcher: SystemAlertDispatcher,
    threshold_minutes: int,
    now: Optional[datetime] = None,
) -> str:
    """One evaluation round: query, classify, dispatch.

    Returns the evaluated state so callers/tests can observe it. The
    dispatcher owns dedup/cooldown, so calling this every few minutes
    is safe.
    """
    current = now if now is not None else datetime.now(tz=timezone.utc)
    last_ok = store.latest_ok_watch_run_at()
    state = evaluate_stall(last_ok, current, threshold_minutes)
    event = build_stall_event(
        state, last_ok_at=last_ok, threshold_minutes=threshold_minutes
    )
    if event is not None:
        dispatcher.maybe_alert(event)
    return state


__all__ = [
    "STATE_OK",
    "STATE_STALLED",
    "STATE_UNKNOWN",
    "build_stall_event",
    "evaluate_stall",
    "run_stall_check",
]
