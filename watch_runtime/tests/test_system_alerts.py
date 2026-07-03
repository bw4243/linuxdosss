from __future__ import annotations

from datetime import datetime, timedelta, timezone

from watch_runtime.system_alerts import SystemAlertDispatcher, SystemAlertEvent


def test_degraded_alert_dispatches_once_until_recovery_even_after_cooldown():
    delivered = []
    now = datetime(2026, 6, 29, 10, tzinfo=timezone.utc)
    current_time = {"value": now}
    dispatcher = SystemAlertDispatcher(
        threshold=3,
        cooldown_seconds=3600,
        deliver=delivered.append,
        clock=lambda: current_time["value"],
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

    current_time["value"] = now + timedelta(seconds=3601)

    assert dispatcher.maybe_alert(event) is False
    assert len(delivered) == 1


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


def test_degraded_alert_can_dispatch_again_after_recovery():
    delivered = []
    now = datetime(2026, 6, 29, 10, tzinfo=timezone.utc)
    current_time = {"value": now}
    dispatcher = SystemAlertDispatcher(
        threshold=3,
        cooldown_seconds=3600,
        deliver=delivered.append,
        clock=lambda: current_time["value"],
    )
    degraded = SystemAlertEvent(
        component="source",
        key="latest",
        status="degraded",
        category="cloudflare_challenge",
        detail="blocked",
        consecutive_failures=3,
    )
    recovered = SystemAlertEvent(
        component="source",
        key="latest",
        status="ok",
        category=None,
        detail="source recovered",
        consecutive_failures=0,
    )

    assert dispatcher.maybe_alert(degraded) is True
    assert dispatcher.maybe_alert(recovered) is True
    current_time["value"] = now + timedelta(seconds=3601)

    assert dispatcher.maybe_alert(degraded) is True
    assert [event.status for event in delivered] == ["degraded", "ok", "degraded"]
