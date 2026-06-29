from __future__ import annotations

from datetime import datetime, timedelta, timezone

from watch_runtime.system_alerts import SystemAlertDispatcher, SystemAlertEvent


def test_alert_dispatches_once_after_threshold_and_rate_limits():
    delivered = []
    now = datetime(2026, 6, 29, 10, tzinfo=timezone.utc)
    dispatcher = SystemAlertDispatcher(
        threshold=3,
        cooldown_seconds=3600,
        deliver=delivered.append,
        clock=lambda: now,
    )
    event = SystemAlertEvent(
        component="source",
        key="latest",
        status="degraded",
        category="cloudflare_challenge",
        detail="Cloudflare challenge response",
        consecutive_failures=3,
    )

    assert dispatcher.maybe_alert(event) is True
    assert dispatcher.maybe_alert(event) is False

    later = SystemAlertDispatcher(
        threshold=3,
        cooldown_seconds=3600,
        deliver=delivered.append,
        clock=lambda: now + timedelta(seconds=3601),
    )
    later._last_alert_at = dict(dispatcher._last_alert_at)

    assert later.maybe_alert(event) is True
    assert len(delivered) == 2


def test_recovery_alerts_after_degradation():
    delivered = []
    now = datetime(2026, 6, 29, 10, tzinfo=timezone.utc)
    dispatcher = SystemAlertDispatcher(
        threshold=3,
        cooldown_seconds=3600,
        deliver=delivered.append,
        clock=lambda: now,
    )
    dispatcher.maybe_alert(
        SystemAlertEvent(
            component="source",
            key="latest",
            status="degraded",
            category="cloudflare_challenge",
            detail="blocked",
            consecutive_failures=3,
        )
    )

    recovered = dispatcher.maybe_alert(
        SystemAlertEvent(
            component="source",
            key="latest",
            status="ok",
            category=None,
            detail="source recovered",
            consecutive_failures=0,
        )
    )

    assert recovered is True
    assert delivered[-1].status == "ok"
