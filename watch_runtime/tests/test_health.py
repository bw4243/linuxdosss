from __future__ import annotations

from datetime import datetime, timezone

from watch_runtime.health import (
    SourceHealthState,
    WatchHealthSnapshot,
    overall_health_status,
)


def test_overall_health_is_degraded_when_any_enabled_source_is_degraded():
    snapshot = WatchHealthSnapshot(
        sources={
            "latest": SourceHealthState(
                source_key="latest",
                enabled=True,
                status="degraded",
                last_success_at=None,
                last_failure_at=datetime(2026, 6, 29, tzinfo=timezone.utc),
                consecutive_failures=3,
                last_error_category="cloudflare_challenge",
                last_error_detail="Cloudflare challenge response",
            )
        },
        cookie={},
        notifiers={},
        scheduler={"running": True},
    )

    assert overall_health_status(snapshot) == "degraded"


def test_overall_health_is_ok_when_enabled_sources_are_ok():
    snapshot = WatchHealthSnapshot(
        sources={
            "latest": SourceHealthState(
                source_key="latest",
                enabled=True,
                status="ok",
                last_success_at=datetime(2026, 6, 29, tzinfo=timezone.utc),
                last_failure_at=None,
                consecutive_failures=0,
                last_error_category=None,
                last_error_detail=None,
            )
        },
        cookie={"last_probe": {"ok": True}},
        notifiers={},
        scheduler={"running": True},
    )

    assert overall_health_status(snapshot) == "ok"
