from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

from web_admin.services.watch_operator import build_operator_events


class _Store:
    def list_recent_runs(self, *, limit: int = 50):
        return []

    def list_recent_cdkey_runs(self, *, limit: int = 50):
        return []

    def list_recent_cdkey_claim_events(self, *, limit: int = 50):
        return [
            {
                "id": 7,
                "event_at": datetime(2026, 6, 9, 8, 2, tzinfo=timezone.utc).isoformat(),
                "detection_id": 5,
                "event_type": "duplicate_or_already_claimed",
                "source": "auto",
                "status": "duplicate_or_already_claimed",
                "summary": "already claimed",
                "receive_uuid": "11111111-2222-3333-4444-555555555555",
                "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
                "topic_title": "CDKey",
                "topic_url": "https://linux.do/t/1",
                "source_key": "latest",
            }
        ]

    def list_cdkey_detections(self, *, limit: int = 50, **_filters):
        return [
            {
                "id": 11,
                "receive_uuid": "22222222-2222-2222-2222-222222222222",
                "receive_url": "https://cdk.linux.do/receive/22222222-2222-2222-2222-222222222222",
                "topic_title": "失败 CDKey",
                "topic_url": "https://linux.do/t/2",
                "source_key": "latest",
                "push_status": "push_failed",
                "pushed_at": None,
                "last_seen_at": "2026-06-09T08:03:00+00:00",
                "updated_at": "2026-06-09T08:04:00+00:00",
                "error": "push boom",
            }
        ]

    def get_cdkey_settings(self):
        return {
            "enabled": False,
            "mode": "push_only",
            "risk_acknowledged": False,
        }


def test_operator_events_use_store_settings_without_gate_db_defaults(tmp_path):
    with patch(
        "scripts.check_cdkey_auto_claim_gate._default_cdkey_settings",
        side_effect=AssertionError("request path must not initialise default gate DB"),
    ):
        events = build_operator_events(store=_Store(), repo_root=tmp_path)

    gate = next(event for event in events if event["kind"] == "cdkey_gate")
    assert gate["status"] == "blocked"
    assert "auto_claim_default=False" in gate["detail"]


def test_operator_events_filter_cdkey_claims_by_source_key(tmp_path):
    events = build_operator_events(
        store=_Store(),
        repo_root=tmp_path,
        kind="cdkey_claim",
        source_key="latest",
    )

    assert len(events) == 1
    assert events[0]["kind"] == "cdkey_claim"
    assert events[0]["source_key"] == "latest"


def test_operator_events_map_known_claim_terminal_states_to_warning(tmp_path):
    events = build_operator_events(
        store=_Store(),
        repo_root=tmp_path,
        kind="cdkey_claim",
    )

    assert events[0]["status"] == "warning"


def test_operator_events_include_cdkey_push_failures(tmp_path):
    events = build_operator_events(
        store=_Store(),
        repo_root=tmp_path,
        kind="cdkey_push",
        source_key="latest",
        status="error",
    )

    assert len(events) == 1
    assert events[0]["kind"] == "cdkey_push"
    assert events[0]["target_type"] == "cdkey_detection"
    assert events[0]["target_id"] == 11
    assert events[0]["detail"] == "push boom"
