"""Tests for watch management API endpoints."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig


# --- Mock objects ---


@dataclass(frozen=True)
class FakeWatchSnapshot:
    state: str = "stopped"
    started_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_error: Optional[str] = None
    current_source: Optional[str] = None
    hits_total: int = 0
    pending_count: int = 0
    scan_interval_minutes: int = 10
    batch_push_interval_minutes: int = 60


@dataclass(frozen=True)
class FakeSchedule:
    scan_interval_minutes: int = 10
    batch_push_interval_minutes: int = 60


@dataclass(frozen=True)
class FakeProfile:
    schema_version: int = 1
    schedule: FakeSchedule = FakeSchedule()

    def to_payload(self):
        return {
            "schema_version": self.schema_version,
            "schedule": {
                "scan_interval_minutes": self.schedule.scan_interval_minutes,
                "batch_push_interval_minutes": self.schedule.batch_push_interval_minutes,
            },
        }


@dataclass(frozen=True)
class FakeRule:
    name: str = "test-rule"
    enabled: bool = True
    source_expr: str = "latest"
    include_keywords: tuple = ("python",)
    exclude_keywords: tuple = ()
    regex_patterns: tuple = ()
    author_blacklist: tuple = ()
    threshold: float = 1.0
    weight: float = 1.0
    matching_mode: str = "keyword"
    llm_prompt: Optional[str] = None
    llm_must_match_keywords: bool = False


def _make_mock_assembly():
    assembly = MagicMock()
    store = MagicMock()
    service = MagicMock()

    store.list_rules.return_value = [FakeRule()]
    store.get_rule_by_name.return_value = None
    store.upsert_rule.return_value = 1
    store.delete_rule.return_value = True
    store.list_author_allowlist_entries.return_value = [
        {
            "id": 1,
            "username": "Alice",
            "username_normalized": "alice",
            "user_id": 42,
            "enabled": True,
            "note": "trusted",
            "created_at": "2026-06-30T00:00:00+00:00",
            "updated_at": "2026-06-30T00:00:00+00:00",
            "last_verified_at": "2026-06-30T00:00:00+00:00",
        }
    ]
    store.upsert_author_allowlist_entry.return_value = 1
    store.get_author_allowlist_entry.return_value = (
        store.list_author_allowlist_entries.return_value[0]
    )
    store.update_author_allowlist_entry.return_value = True
    store.delete_author_allowlist_entry.return_value = True

    service.snapshot.return_value = FakeWatchSnapshot()
    service.start.return_value = None
    service.stop.return_value = None
    service.restart.return_value = None

    assembly.store.return_value = store
    assembly.service.return_value = service
    assembly.schedule_load.return_value = FakeProfile()
    assembly.schedule_save.return_value = None
    assembly.close.return_value = None

    return assembly


# --- Fixtures ---


@pytest.fixture
def mock_assembly():
    return _make_mock_assembly()


@pytest.fixture
def client(tmp_path, mock_assembly, monkeypatch):
    import os

    # These tests assert exact call counts on the mock assembly's service;
    # keep the lifespan autostart (WATCH_AUTOSTART, task 07-26-watch) out of
    # the way. Autostart itself is covered by test_watch_autostart.py.
    monkeypatch.setenv("WATCH_AUTOSTART", "false")
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret-key-with-32-bytes-minimum",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
    )
    # Patch the WatchRuntimeAssembly creation in lifespan
    with patch("web_admin.app.WatchRuntimeAssembly", return_value=mock_assembly):
        with patch("web_admin.app.WatchRuntimeConfig"):
            app = create_app(config)
            with TestClient(app) as c:
                yield c


@pytest.fixture
def admin_token(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    return resp.json()["access_token"]


@pytest.fixture
def operator_token(client):
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role

    config = client.app.state.config
    create_user(config.db_path, "operator1", "pass123", Role.operator)
    resp = client.post("/auth/login", json={"username": "operator1", "password": "pass123"})
    return resp.json()["access_token"]


@pytest.fixture
def viewer_token(client):
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role

    config = client.app.state.config
    create_user(config.db_path, "viewer1", "pass123", Role.viewer)
    resp = client.post("/auth/login", json={"username": "viewer1", "password": "pass123"})
    return resp.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# --- Author allowlist tests ---


class TestAuthorAllowlistAPI:
    def test_list_author_allowlist_as_viewer(self, client, viewer_token):
        resp = client.get("/watch/author-allowlist", headers=_auth(viewer_token))

        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["username"] == "Alice"
        assert data[0]["username_normalized"] == "alice"
        assert data[0]["user_id"] == 42
        assert data[0]["enabled"] is True

    def test_list_author_allowlist_unauthenticated(self, client):
        resp = client.get("/watch/author-allowlist")

        assert resp.status_code == 401

    def test_resolve_author_allowlist_identity(self, client, operator_token):
        with patch("web_admin.routers.watch._resolve_author_allowlist_user") as resolver:
            resolver.return_value = ("Alice", 42, "2026-06-30T00:00:00+00:00")
            resp = client.post(
                "/watch/author-allowlist/resolve",
                json={"username": "alice", "user_id": 42},
                headers=_auth(operator_token),
            )

        assert resp.status_code == 200
        assert resp.json() == {
            "username": "Alice",
            "user_id": 42,
            "verified_at": "2026-06-30T00:00:00+00:00",
        }

    def test_create_author_allowlist_as_operator(
        self, client, operator_token, mock_assembly
    ):
        with patch("web_admin.routers.watch._resolve_author_allowlist_user") as resolver:
            resolver.return_value = ("Alice", 42, "2026-06-30T00:00:00+00:00")
            resp = client.post(
                "/watch/author-allowlist",
                json={"username": "alice", "note": "trusted", "enabled": True},
                headers=_auth(operator_token),
            )

        assert resp.status_code == 201
        assert resp.json()["username"] == "Alice"
        mock_assembly.store().upsert_author_allowlist_entry.assert_called_once()

    def test_create_author_allowlist_as_viewer_forbidden(self, client, viewer_token):
        resp = client.post(
            "/watch/author-allowlist",
            json={"username": "alice"},
            headers=_auth(viewer_token),
        )

        assert resp.status_code == 403

    def test_patch_author_allowlist_note_without_resolve(
        self, client, operator_token, mock_assembly
    ):
        with patch("web_admin.routers.watch._resolve_author_allowlist_user") as resolver:
            resp = client.patch(
                "/watch/author-allowlist/1",
                json={"note": "updated", "enabled": False},
                headers=_auth(operator_token),
            )

        assert resp.status_code == 200
        resolver.assert_not_called()
        mock_assembly.store().update_author_allowlist_entry.assert_called_once()

    def test_delete_author_allowlist_as_operator(
        self, client, operator_token, mock_assembly
    ):
        resp = client.delete("/watch/author-allowlist/1", headers=_auth(operator_token))

        assert resp.status_code == 204
        mock_assembly.store().delete_author_allowlist_entry.assert_called_once_with(1)


# --- Rules CRUD tests ---


class TestListRules:
    def test_list_rules_as_viewer(self, client, viewer_token):
        resp = client.get("/watch/rules", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "test-rule"

    def test_list_rules_unauthenticated(self, client):
        resp = client.get("/watch/rules")
        assert resp.status_code == 401


class TestCreateRule:
    def test_create_rule_as_operator(self, client, operator_token, mock_assembly):
        body = {
            "name": "new-rule",
            "enabled": True,
            "source_expr": "latest",
            "include_keywords": ["test"],
            "threshold": 2.0,
            "weight": 1.5,
        }
        with patch("web_admin.routers.watch._validate_rule_data") as mock_validate:
            mock_validate.return_value = FakeRule(
                name="new-rule", threshold=2.0, weight=1.5, include_keywords=("test",)
            )
            resp = client.post("/watch/rules", json=body, headers=_auth(operator_token))
        assert resp.status_code == 201
        assert resp.json()["name"] == "new-rule"

    def test_create_rule_as_viewer_forbidden(self, client, viewer_token):
        body = {"name": "x", "source_expr": "latest"}
        resp = client.post("/watch/rules", json=body, headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_create_duplicate_rule(self, client, admin_token, mock_assembly):
        mock_assembly.store().get_rule_by_name.return_value = FakeRule()
        body = {"name": "test-rule", "source_expr": "latest"}
        resp = client.post("/watch/rules", json=body, headers=_auth(admin_token))
        assert resp.status_code == 409

    def test_create_keyword_rule_requires_matcher(self, client, operator_token):
        body = {
            "name": "empty-keyword",
            "enabled": True,
            "source_expr": "latest",
            "matching_mode": "keyword",
            "include_keywords": [],
            "exclude_keywords": [],
            "regex_patterns": [],
            "author_blacklist": [],
            "threshold": 1.0,
        }

        resp = client.post("/watch/rules", json=body, headers=_auth(operator_token))

        assert resp.status_code == 422
        assert "keyword rule must define at least one matcher" in resp.json()["detail"]


class TestUpdateRule:
    def test_update_rule_as_admin(self, client, admin_token, mock_assembly):
        mock_assembly.store().get_rule_by_name.return_value = FakeRule()
        body = {"enabled": False}
        with patch("web_admin.routers.watch._validate_rule_data") as mock_validate:
            mock_validate.return_value = FakeRule(enabled=False)
            resp = client.put("/watch/rules/test-rule", json=body, headers=_auth(admin_token))
        assert resp.status_code == 200

    def test_update_nonexistent_rule(self, client, admin_token, mock_assembly):
        mock_assembly.store().get_rule_by_name.return_value = None
        resp = client.put("/watch/rules/nope", json={"enabled": True}, headers=_auth(admin_token))
        assert resp.status_code == 404

    def test_update_rule_as_viewer_forbidden(self, client, viewer_token):
        resp = client.put("/watch/rules/x", json={"enabled": True}, headers=_auth(viewer_token))
        assert resp.status_code == 403


class TestDeleteRule:
    def test_delete_rule_as_admin(self, client, admin_token, mock_assembly):
        mock_assembly.store().delete_rule.return_value = True
        resp = client.delete("/watch/rules/test-rule", headers=_auth(admin_token))
        assert resp.status_code == 204

    def test_delete_rule_as_operator_forbidden(self, client, operator_token):
        resp = client.delete("/watch/rules/test-rule", headers=_auth(operator_token))
        assert resp.status_code == 403

    def test_delete_nonexistent_rule(self, client, admin_token, mock_assembly):
        mock_assembly.store().delete_rule.return_value = False
        resp = client.delete("/watch/rules/nope", headers=_auth(admin_token))
        assert resp.status_code == 404

    def test_delete_rule_as_viewer_forbidden(self, client, viewer_token):
        resp = client.delete("/watch/rules/x", headers=_auth(viewer_token))
        assert resp.status_code == 403


# --- Schedule tests ---


class TestSchedule:
    def test_get_schedule(self, client, viewer_token):
        resp = client.get("/watch/schedule", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["scan_interval_minutes"] == 10
        assert data["batch_push_interval_minutes"] == 60

    def test_update_schedule_as_operator(self, client, operator_token, mock_assembly):
        from content_watch.watch_profile import WatchProfile, WatchSchedule

        real_profile = WatchProfile(schema_version=1, schedule=WatchSchedule())
        mock_assembly.schedule_load.return_value = real_profile
        resp = client.put(
            "/watch/schedule",
            json={"scan_interval_minutes": 5, "batch_push_interval_minutes": 30},
            headers=_auth(operator_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["scan_interval_minutes"] == 5
        assert data["batch_push_interval_minutes"] == 30

    def test_update_schedule_as_viewer_forbidden(self, client, viewer_token):
        resp = client.put(
            "/watch/schedule",
            json={"scan_interval_minutes": 5},
            headers=_auth(viewer_token),
        )
        assert resp.status_code == 403


# --- Lifecycle tests ---


class TestLifecycle:
    def test_get_status(self, client, viewer_token):
        resp = client.get("/watch/status", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["running"] is False
        assert data["hits_total"] == 0

    def test_status_includes_health_summary(self, client, viewer_token, mock_assembly):
        mock_assembly.health_snapshot.return_value = {
            "overall_status": "degraded",
            "sources": {
                "latest": {
                    "source_key": "latest",
                    "status": "degraded",
                    "consecutive_failures": 3,
                    "last_error_category": "cloudflare_challenge",
                    "last_error_detail": "Cloudflare challenge response",
                }
            },
            "cookie": {
                "has_cf_clearance": True,
                "last_probe": {
                    "ok": False,
                    "category": "cloudflare_challenge",
                    "detail": "Cloudflare challenge response",
                    "status_code": 403,
                },
            },
            "notifiers": {},
            "scheduler": {},
        }

        resp = client.get("/watch/status", headers=_auth(viewer_token))

        assert resp.status_code == 200
        data = resp.json()
        assert data["health"]["overall_status"] == "degraded"
        assert data["health"]["cookie"]["last_probe"]["category"] == "cloudflare_challenge"

    def test_start_as_operator(self, client, operator_token, mock_assembly):
        resp = client.post("/watch/start", headers=_auth(operator_token))
        assert resp.status_code == 200
        mock_assembly.service().start.assert_called_once()

    def test_stop_as_admin(self, client, admin_token, mock_assembly):
        resp = client.post("/watch/stop", headers=_auth(admin_token))
        assert resp.status_code == 200
        mock_assembly.service().stop.assert_called_once()

    def test_restart_as_operator(self, client, operator_token, mock_assembly):
        resp = client.post("/watch/restart", headers=_auth(operator_token))
        assert resp.status_code == 200
        mock_assembly.service().restart.assert_called_once()

    def test_watch_reload_endpoint_reports_reloaded(self, client, operator_token, mock_assembly):
        mock_assembly.reload_runtime.return_value = None

        resp = client.post("/watch/reload", headers=_auth(operator_token))

        assert resp.status_code == 200
        assert resp.json()["status"] == "reloaded"
        mock_assembly.reload_runtime.assert_called_once()

    def test_start_as_viewer_forbidden(self, client, viewer_token):
        resp = client.post("/watch/start", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_stop_as_viewer_forbidden(self, client, viewer_token):
        resp = client.post("/watch/stop", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_status_unauthenticated(self, client):
        resp = client.get("/watch/status")
        assert resp.status_code == 401


# --- Observability tests ---


class TestRunHistory:
    def test_list_runs(self, client, viewer_token, mock_assembly):
        from datetime import datetime, timezone

        mock_run = MagicMock()
        mock_run.run_at = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        mock_run.source_key = "src1"
        mock_run.collector = "api"
        mock_run.fetched_count = 10
        mock_run.hit_count = 2
        mock_run.notify_count = 1
        mock_run.error = None
        mock_assembly.store().list_recent_runs.return_value = [mock_run]

        resp = client.get("/watch/runs", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["source_key"] == "src1"
        assert data[0]["hit_count"] == 2

    def test_list_runs_with_source_key(self, client, viewer_token, mock_assembly):
        mock_assembly.store().list_recent_runs.return_value = []
        resp = client.get("/watch/runs?source_key=foo&limit=10", headers=_auth(viewer_token))
        assert resp.status_code == 200
        mock_assembly.store().list_recent_runs.assert_called_with(source_key="foo", limit=10)

    def test_list_runs_unauthenticated(self, client):
        resp = client.get("/watch/runs")
        assert resp.status_code == 401


class TestOperatorEvents:
    def test_list_operator_events_combines_recent_activity(
        self, client, viewer_token, mock_assembly
    ):
        store = mock_assembly.store.return_value
        keyword_run = type(
            "Run",
            (),
            {
                "run_at": datetime(2026, 6, 9, 8, 0, tzinfo=timezone.utc),
                "source_key": "latest",
                "collector": "api",
                "fetched_count": 20,
                "hit_count": 2,
                "notify_count": 1,
                "error": None,
            },
        )()
        store.list_recent_runs.return_value = [keyword_run]
        store.list_recent_cdkey_runs.return_value = [
            {
                "run_at": "2026-06-09T08:01:00+00:00",
                "task_key": "cdkey::latest",
                "source_key": "latest",
                "collector": "api",
                "fetched_count": 20,
                "candidate_count": 3,
                "detected_count": 1,
                "pushed_count": 1,
                "claimed_count": 0,
                "error": None,
            }
        ]
        store.list_recent_cdkey_claim_events.return_value = [
            {
                "id": 7,
                "event_at": "2026-06-09T08:02:00+00:00",
                "detection_id": 5,
                "event_type": "risk_stop",
                "source": "system",
                "status": "blocked_by_risk_control",
                "summary": "blocked",
                "receive_uuid": None,
                "receive_url": None,
                "topic_title": None,
                "topic_url": None,
            }
        ]

        resp = client.get("/watch/operator/events", headers=_auth(viewer_token))

        assert resp.status_code == 200
        data = resp.json()
        assert [item["kind"] for item in data["items"][:3]] == [
            "cdkey_claim",
            "cdkey_scan",
            "keyword_scan",
        ]
        assert data["items"][0]["status"] == "blocked"
        assert any(item["kind"] == "cdkey_gate" for item in data["items"])

    def test_list_operator_events_filters_kind_source_and_status(
        self, client, viewer_token, mock_assembly
    ):
        store = mock_assembly.store.return_value
        keyword_run = type(
            "Run",
            (),
            {
                "run_at": datetime(2026, 6, 9, 8, 0, tzinfo=timezone.utc),
                "source_key": "latest",
                "collector": "api",
                "fetched_count": 20,
                "hit_count": 2,
                "notify_count": 1,
                "error": None,
            },
        )()
        store.list_recent_runs.return_value = [keyword_run]
        store.list_recent_cdkey_runs.return_value = [
            {
                "run_at": "2026-06-09T08:01:00+00:00",
                "task_key": "cdkey::latest",
                "source_key": "latest",
                "collector": "api",
                "fetched_count": 20,
                "candidate_count": 3,
                "detected_count": 1,
                "pushed_count": 0,
                "claimed_count": 0,
                "error": "scan boom",
            }
        ]
        store.list_recent_cdkey_claim_events.return_value = []

        resp = client.get(
            "/watch/operator/events?kind=cdkey_scan&source_key=latest&status=error&limit=1",
            headers=_auth(viewer_token),
        )

        assert resp.status_code == 200
        data = resp.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["kind"] == "cdkey_scan"
        assert data["items"][0]["source_key"] == "latest"
        assert data["items"][0]["status"] == "error"


class TestKeywordFeedbackSummary:
    def test_get_keyword_feedback_summary_as_viewer(
        self, client, viewer_token, mock_assembly
    ):
        store = mock_assembly.store.return_value
        store.keyword_feedback_summary.return_value = {
            "good": 2,
            "bad": 1,
            "unreviewed": 3,
            "unreviewed_hits": [
                {
                    "id": 9,
                    "rule_name": "linuxdo-cdkey",
                    "topic_id": 2331323,
                    "source_key": "latest",
                    "title": "分享 CDKey",
                    "last_seen_at": "2026-06-09T08:00:00+00:00",
                    "judge_status": "approved",
                }
            ],
            "false_negative_candidates": [
                {
                    "id": 20,
                    "created_at": "2026-06-09T07:00:00+00:00",
                    "source_key": "latest",
                    "topic_id": 2331324,
                    "title": "疑似漏报",
                    "stage": "unmatched_sample",
                    "disposition": "unmatched",
                    "rule_name": "linuxdo-cdkey",
                    "semantic_status": "rejected",
                }
            ],
        }

        resp = client.get(
            (
                "/watch/operator/keyword-feedback-summary?limit=5"
                "&rule_name=linuxdo-cdkey&source_key=latest&judge_status=approved"
            ),
            headers=_auth(viewer_token),
        )

        assert resp.status_code == 200
        assert resp.json()["good"] == 2
        assert resp.json()["unreviewed_hits"][0]["id"] == 9
        assert resp.json()["false_negative_candidates"][0]["id"] == 20
        store.keyword_feedback_summary.assert_called_once_with(
            limit=5,
            rule_name="linuxdo-cdkey",
            source_key="latest",
            judge_status="approved",
            false_negative_limit=10,
        )

    def test_get_keyword_feedback_summary_requires_auth(self, client):
        resp = client.get("/watch/operator/keyword-feedback-summary")

        assert resp.status_code == 401


class TestHitHistory:
    def test_list_hits(self, client, viewer_token, mock_assembly):
        mock_assembly.store().list_recent_hits_with_details.return_value = [
            {
                "id": 7,
                "rule_name": "my-rule",
                "topic_id": 42,
                "source_key": "latest",
                "title": "Test Topic",
                "first_seen_at": "2026-01-01T10:00:00+00:00",
                "last_seen_at": "2026-01-01T11:00:00+00:00",
                "status": "notified",
                "score": 3.5,
                "judge_status": "approved",
            }
        ]
        mock_assembly.store().count_hits.return_value = 1

        resp = client.get("/watch/hits", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["offset"] == 0
        assert data["limit"] == 50
        assert len(data["items"]) == 1
        assert data["items"][0]["rule_name"] == "my-rule"
        assert data["items"][0]["id"] == 7
        assert data["items"][0]["topic_id"] == 42
        assert data["items"][0]["source_key"] == "latest"
        assert data["items"][0]["title"] == "Test Topic"
        assert data["items"][0]["score"] == 3.5
        assert data["items"][0]["judge_status"] == "approved"

    def test_list_hits_preserves_historical_rule_name(self, client, viewer_token, mock_assembly):
        mock_assembly.store().list_recent_hits_with_details.return_value = [
            {
                "id": 8,
                "rule_name": "edited-rule",
                "topic_id": 43,
                "source_key": "latest",
                "title": "Old Hash Topic",
                "first_seen_at": "2026-01-01T10:00:00+00:00",
                "last_seen_at": "2026-01-01T11:00:00+00:00",
                "status": "pending",
                "score": 2.5,
                "judge_status": None,
            }
        ]
        mock_assembly.store().count_hits.return_value = 1

        resp = client.get("/watch/hits", headers=_auth(viewer_token))

        assert resp.status_code == 200
        data = resp.json()
        assert data["items"][0]["rule_name"] == "edited-rule"
        assert data["items"][0]["id"] == 8

    def test_list_hits_displays_author_allowlist_rule_name(
        self, client, viewer_token, mock_assembly
    ):
        mock_assembly.store().list_recent_hits_with_details.return_value = [
            {
                "id": 9,
                "rule_name": "__author_allowlist__:42",
                "topic_id": 44,
                "source_key": "latest",
                "title": "Allowlisted Author Topic",
                "first_seen_at": "2026-01-01T10:00:00+00:00",
                "last_seen_at": "2026-01-01T11:00:00+00:00",
                "status": "pending",
                "score": 1.0,
                "judge_status": None,
            }
        ]
        mock_assembly.store().count_hits.return_value = 1

        resp = client.get("/watch/hits", headers=_auth(viewer_token))

        assert resp.status_code == 200
        data = resp.json()
        assert data["items"][0]["rule_name"] == "关注作者"

    def test_list_hits_with_offset(self, client, viewer_token, mock_assembly):
        mock_assembly.store().list_recent_hits_with_details.return_value = [
            {
                "id": 55,
                "rule_name": "rule-b",
                "topic_id": 100,
                "source_key": "latest",
                "title": "Offset Topic",
                "first_seen_at": "2026-01-02T10:00:00+00:00",
                "last_seen_at": "2026-01-02T11:00:00+00:00",
                "status": "notified",
                "score": 2.0,
                "judge_status": None,
            }
        ]
        mock_assembly.store().count_hits.return_value = 75

        resp = client.get("/watch/hits?limit=50&offset=50", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 75
        assert data["offset"] == 50
        assert data["limit"] == 50
        assert len(data["items"]) == 1
        mock_assembly.store().list_recent_hits_with_details.assert_called_with(limit=50, offset=50)

    def test_list_hits_empty_offset(self, client, viewer_token, mock_assembly):
        mock_assembly.store().list_recent_hits_with_details.return_value = []
        mock_assembly.store().count_hits.return_value = 30

        resp = client.get("/watch/hits?offset=100", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 30
        assert data["offset"] == 100
        assert data["items"] == []

    @pytest.mark.parametrize("query", ["?limit=0", "?limit=201", "?offset=-1"])
    def test_list_hits_invalid_pagination(self, client, viewer_token, query):
        resp = client.get(f"/watch/hits{query}", headers=_auth(viewer_token))
        assert resp.status_code == 422

    def test_list_hits_unauthenticated(self, client):
        resp = client.get("/watch/hits")
        assert resp.status_code == 401


def test_list_eval_observations_requires_viewer(client, viewer_token):
    store = client.app.state.watch_assembly.store()
    store.list_eval_observations.return_value = [
        {
            "id": 1,
            "created_at": "2026-06-07T00:00:00+00:00",
            "source_key": "latest",
            "topic_id": 301,
            "url": "https://linux.do/t/x/301",
            "title": "Possible missed item",
            "excerpt": "",
            "stage": "unmatched_sample",
            "disposition": "unmatched",
            "rule_name": None,
            "rule_hash": None,
            "first_pass_score": None,
            "second_pass_score": None,
            "matched_rules": [],
            "reasons": [],
            "semantic_status": None,
            "semantic_confidence": None,
            "semantic_reason": None,
        }
    ]

    resp = client.get("/watch/eval/observations", headers=_auth(viewer_token))

    assert resp.status_code == 200
    assert resp.json()["items"][0]["topic_id"] == 301
    store.list_eval_observations.assert_called_with(
        stage=None,
        source_key=None,
        limit=50,
        offset=0,
    )


def test_post_eval_feedback(client, admin_token):
    store = client.app.state.watch_assembly.store()
    store.upsert_eval_feedback.return_value = {
        "observation_id": 302,
        "user": "admin",
        "label": "relevant",
        "note": "missed by giveaway rule",
        "created_at": "2026-06-07T00:00:00+00:00",
    }

    resp = client.post(
        "/watch/eval/observations/302/feedback",
        json={"label": "relevant", "note": "missed by giveaway rule"},
        headers=_auth(admin_token),
    )

    assert resp.status_code == 200
    assert resp.json()["observation_id"] == 302
    assert resp.json()["label"] == "relevant"
    store.upsert_eval_feedback.assert_called_with(
        observation_id=302,
        user="admin",
        label="relevant",
        note="missed by giveaway rule",
    )


class TestSummary:
    def test_get_summary(self, client, viewer_token, mock_assembly):
        from datetime import datetime, timezone

        mock_summary = MagicMock()
        mock_summary.rule_name = "my-rule"
        mock_summary.enabled = True
        mock_summary.hits_total = 5
        mock_summary.last_seen_at = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        mock_assembly.store().list_rule_summaries.return_value = [mock_summary]

        resp = client.get("/watch/summary", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "my-rule"
        assert data[0]["hit_count"] == 5
        assert data[0]["last_hit_at"] is not None

    def test_get_summary_unauthenticated(self, client):
        resp = client.get("/watch/summary")
        assert resp.status_code == 401


class TestExport:
    def test_export_rules(self, client, viewer_token, mock_assembly):
        mock_assembly.store().list_rules.return_value = [FakeRule()]
        resp = client.get("/watch/export", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["version"] == 1
        assert isinstance(data["rules"], list)
        assert len(data["rules"]) == 1

    def test_export_unauthenticated(self, client):
        resp = client.get("/watch/export")
        assert resp.status_code == 401


class TestImport:
    def test_import_rules_as_operator(self, client, operator_token, mock_assembly):
        body = {"rules": [{"name": "imported", "source_expr": "latest"}]}
        resp = client.post("/watch/import", json=body, headers=_auth(operator_token))
        assert resp.status_code == 200
        assert resp.json()["imported"] == 1

    def test_import_rules_as_viewer_forbidden(self, client, viewer_token):
        body = {"rules": [{"name": "x", "source_expr": "latest"}]}
        resp = client.post("/watch/import", json=body, headers=_auth(viewer_token))
        assert resp.status_code == 403


class TestSources:
    def test_get_sources(self, client, viewer_token, mock_assembly):
        mock_assembly.config.sources_raw_override = "latest"
        resp = client.get("/watch/sources", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["raw"] == "latest"
        assert isinstance(data["normalized"], list)
        assert data["schema_version"] == 2
        assert data["sources"][0]["key"] == "latest"

    def test_update_sources(self, client, operator_token, mock_assembly):
        mock_assembly.config.sources_raw_override = "latest"
        mock_assembly.update_sources_profile = MagicMock()
        resp = client.put("/watch/sources", json={"raw": "tag:lottery"}, headers=_auth(operator_token))
        assert resp.status_code == 200
        profile = mock_assembly.update_sources_profile.call_args.args[0]
        assert profile.enabled_raw() == "tag:lottery"

    def test_update_sources_viewer_forbidden(self, client, viewer_token):
        resp = client.put("/watch/sources", json={"raw": "latest"}, headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_update_sources_blank_falls_back_to_latest(self, client, operator_token, mock_assembly):
        mock_assembly.config.sources_raw_override = "latest"
        mock_assembly.update_sources_profile = MagicMock()
        resp = client.put("/watch/sources", json={"raw": "   "}, headers=_auth(operator_token))
        assert resp.status_code == 200
        profile = mock_assembly.update_sources_profile.call_args.args[0]
        assert profile.enabled_raw() == "latest"

    def test_update_sources_v2_profile(self, client, operator_token, mock_assembly):
        mock_assembly.update_sources_profile = MagicMock()
        resp = client.put(
            "/watch/sources",
            json={
                "sources": [
                    {"raw": "latest", "enabled": True, "interval_minutes": 5},
                    {"raw": "tag:deals", "enabled": False, "interval_minutes": 30},
                ]
            },
            headers=_auth(operator_token),
        )
        assert resp.status_code == 200
        profile = mock_assembly.update_sources_profile.call_args.args[0]
        assert profile.enabled_raw() == "latest"
        assert profile.sources[0].interval_minutes == 5
        data = resp.json()
        assert data["sources"][1]["enabled"] is False
        assert data["sources"][1]["health_status"] == "disabled"

    def test_patch_source_interval(self, client, operator_token, mock_assembly):
        from watch_runtime.sources_store import profile_from_sources

        mock_assembly.sources_profile.return_value = profile_from_sources(
            [
                {"raw": "latest", "enabled": True},
                {"raw": "tag:deals", "enabled": True},
            ]
        )
        mock_assembly.update_sources_profile = MagicMock()
        resp = client.patch(
            "/watch/sources/tag:deals",
            json={"enabled": False, "interval_minutes": 30},
            headers=_auth(operator_token),
        )
        assert resp.status_code == 200
        profile = mock_assembly.update_sources_profile.call_args.args[0]
        assert profile.sources[1].enabled is False
        assert profile.sources[1].interval_minutes == 30

    def test_sources_health_reports_last_error(self, client, viewer_token, mock_assembly):
        from watch_runtime.sources_store import profile_from_sources

        mock_run = MagicMock()
        mock_run.run_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        mock_run.error = "boom"
        mock_assembly.sources_profile.return_value = profile_from_sources(
            [{"raw": "latest", "enabled": True, "interval_minutes": 5}]
        )
        mock_assembly.store().list_recent_runs.return_value = [mock_run]

        resp = client.get("/watch/sources/health", headers=_auth(viewer_token))

        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["key"] == "latest"
        assert data[0]["health_status"] == "error"
        assert data[0]["last_error"] == "boom"

    def test_sources_health_reports_consecutive_failures(self, client, viewer_token, mock_assembly):
        from watch_runtime.sources_store import profile_from_sources

        mock_run = MagicMock()
        mock_run.run_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        mock_run.error = None
        mock_assembly.sources_profile.return_value = profile_from_sources(
            [{"raw": "latest", "enabled": True, "interval_minutes": 5}]
        )
        mock_assembly.store().list_recent_runs.return_value = [mock_run]

        with patch("watch_runtime.ticks.get_source_health", return_value={"latest": 2}):
            resp = client.get("/watch/sources/health", headers=_auth(viewer_token))

        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["key"] == "latest"
        assert data[0]["health_status"] == "degraded"
        assert data[0]["consecutive_failures"] == 2

    def test_sources_health_includes_runtime_error_category(self, client, viewer_token, mock_assembly):
        from watch_runtime.sources_store import profile_from_sources

        mock_run = MagicMock()
        mock_run.run_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        mock_run.error = "Cloudflare challenge response"
        mock_assembly.sources_profile.return_value = profile_from_sources(
            [{"raw": "latest", "enabled": True, "interval_minutes": 5}]
        )
        mock_assembly.store().list_recent_runs.return_value = [mock_run]
        mock_assembly.health_snapshot.return_value = {
            "sources": {
                "latest": {
                    "last_error_category": "cloudflare_challenge",
                    "last_success_at": "2026-01-01T00:00:00+00:00",
                    "last_failure_at": "2026-01-01T01:00:00+00:00",
                }
            }
        }

        resp = client.get("/watch/sources/health", headers=_auth(viewer_token))

        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["last_error_category"] == "cloudflare_challenge"
        assert data[0]["last_success_at"] == "2026-01-01T00:00:00+00:00"
        assert data[0]["last_failure_at"] == "2026-01-01T01:00:00+00:00"


class TestLogs:
    def test_get_logs(self, client, viewer_token):
        resp = client.get("/watch/logs", headers=_auth(viewer_token))
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_get_logs_unauthenticated(self, client):
        resp = client.get("/watch/logs")
        assert resp.status_code == 401

    def test_watch_runtime_info_log_reaches_buffer(self, client, viewer_token):
        """End-to-end: emitting an INFO log on watch_runtime must surface
        in /watch/logs. Guards against the previous bug where the
        handler had setLevel(INFO) but the logger still inherited
        WARNING from root, silently dropping the record.
        """
        import logging

        from web_admin._log_buffer import reset_for_tests, install_log_handler

        reset_for_tests()
        install_log_handler()
        logging.getLogger("watch_runtime").info("probe-XYZ-marker")

        resp = client.get("/watch/logs", headers=_auth(viewer_token))
        assert resp.status_code == 200
        messages = [entry["message"] for entry in resp.json()]
        assert any("probe-XYZ-marker" in m for m in messages), messages

    def test_install_log_handler_is_idempotent(self, client, viewer_token):
        import logging

        from web_admin._log_buffer import (
            reset_for_tests,
            install_log_handler,
            WatchLogHandler,
        )

        reset_for_tests()
        install_log_handler()
        install_log_handler()
        install_log_handler()

        target = logging.getLogger("watch_runtime")
        watch_handlers = [
            h for h in target.handlers
            if getattr(h, WatchLogHandler._MARKER, False)
        ]
        assert len(watch_handlers) == 1, watch_handlers

        logging.getLogger("watch_runtime").info("probe-once-please")
        resp = client.get("/watch/logs", headers=_auth(viewer_token))
        matches = [
            e for e in resp.json() if "probe-once-please" in e["message"]
        ]
        assert len(matches) == 1, matches


class TestScheduleRestart:
    def test_schedule_update_restarts_running_service(self, client, operator_token, mock_assembly):
        from unittest.mock import MagicMock as MM
        mock_profile = MM()
        mock_profile.schedule.scan_interval_minutes = 5
        mock_profile.schedule.batch_push_interval_minutes = 10
        mock_assembly.schedule_load.return_value = mock_profile
        mock_assembly.schedule_save.return_value = None
        mock_assembly.service().is_running.return_value = True
        mock_assembly.service().restart.return_value = None

        with patch("content_watch.watch_profile.replace_schedule", return_value=mock_profile):
            resp = client.put(
                "/watch/schedule",
                json={"scan_interval_minutes": 10},
                headers=_auth(operator_token),
            )
        assert resp.status_code == 200
        assert resp.json()["restart_status"] == "restarted"
        mock_assembly.service().restart.assert_called()

    def test_schedule_update_when_not_running(self, client, operator_token, mock_assembly):
        from unittest.mock import MagicMock as MM
        mock_profile = MM()
        mock_profile.schedule.scan_interval_minutes = 5
        mock_profile.schedule.batch_push_interval_minutes = 10
        mock_assembly.schedule_load.return_value = mock_profile
        mock_assembly.schedule_save.return_value = None
        mock_assembly.service().is_running.return_value = False

        with patch("content_watch.watch_profile.replace_schedule", return_value=mock_profile):
            resp = client.put(
                "/watch/schedule",
                json={"scan_interval_minutes": 10},
                headers=_auth(operator_token),
            )
        assert resp.status_code == 200
        assert resp.json()["restart_status"] == "not_running"
        mock_assembly.service().restart.assert_not_called()

    def test_schedule_update_running_but_restart_fails(self, client, operator_token, mock_assembly):
        from unittest.mock import MagicMock as MM
        mock_profile = MM()
        mock_profile.schedule.scan_interval_minutes = 5
        mock_profile.schedule.batch_push_interval_minutes = 10
        mock_assembly.schedule_load.return_value = mock_profile
        mock_assembly.schedule_save.return_value = None
        mock_assembly.service().is_running.return_value = True
        mock_assembly.service().restart.side_effect = RuntimeError("kaboom")

        with patch("content_watch.watch_profile.replace_schedule", return_value=mock_profile):
            resp = client.put(
                "/watch/schedule",
                json={"scan_interval_minutes": 10},
                headers=_auth(operator_token),
            )
        # Schedule was saved, so HTTP stays 200; but the field surfaces failure
        assert resp.status_code == 200
        assert resp.json()["restart_status"] == "failed"


class TestStatusFallback:
    def test_status_returns_503_when_runtime_error(self, client, viewer_token, mock_assembly):
        """When assembly.service() raises WatchRuntimeError (e.g. settings
        load fails), the route must return 503 with last_error rather
        than letting the exception bubble up as 500.
        """
        from watch_runtime.assembly import WatchRuntimeError

        mock_assembly.service.side_effect = WatchRuntimeError("boom")
        mock_assembly.last_error = "boom"

        resp = client.get("/watch/status", headers=_auth(viewer_token))
        assert resp.status_code == 503
        detail = resp.json()["detail"]
        assert detail["state"] == "error"
        assert "boom" in detail["last_error"]


class TestRouterDecoupling:
    """Static guards: Web Admin must not import from GUI modules and
    must not reach into private assembly attributes.
    """

    def test_no_gui_imports_in_routers(self):
        from pathlib import Path

        router_path = Path(__file__).resolve().parent.parent / "routers" / "watch.py"
        text = router_path.read_text(encoding="utf-8")
        assert "from watch_tab_controller" not in text, (
            "Web Admin router must not depend on GUI module watch_tab_controller"
        )
        assert "from watch_tab_exports" not in text, (
            "Web Admin router must not depend on GUI module watch_tab_exports (except via export endpoint)"
        )

    def test_no_private_assembly_access_in_routers(self):
        from pathlib import Path

        router_path = Path(__file__).resolve().parent.parent / "routers" / "watch.py"
        text = router_path.read_text(encoding="utf-8")
        assert "assembly._config" not in text, (
            "Web Admin router must use the public assembly.config property"
        )


class TestRuleValidation:
    """Validation now flows through WatchRule.__post_init__, not GUI."""

    def test_create_rule_with_empty_name_returns_422(self, client, admin_token, mock_assembly):
        body = {"name": "  ", "source_expr": "latest"}
        # the path is /watch/rules but Pydantic requires non-empty name only at WatchRule level
        # here we POST with a whitespace-only name (Pydantic accepts; WatchRule rejects)
        resp = client.post("/watch/rules", json=body, headers=_auth(admin_token))
        assert resp.status_code == 422

    def test_create_rule_with_negative_threshold_returns_422(self, client, admin_token, mock_assembly):
        mock_assembly.store().get_rule_by_name.return_value = None
        body = {"name": "ok-name", "source_expr": "latest", "threshold": -1.0}
        resp = client.post("/watch/rules", json=body, headers=_auth(admin_token))
        assert resp.status_code == 422


class TestRulePatchRename:
    """PATCH /watch/rules/{name} supports rename via body.new_name."""

    def test_patch_without_new_name_acts_like_put(self, client, operator_token, mock_assembly):
        existing = FakeRule(name="alpha", enabled=True, source_expr="latest")
        # Only the path-name lookup should hit; the rename collision check
        # must NOT execute (no new_name supplied).
        mock_assembly.store().get_rule_by_name.return_value = existing
        resp = client.patch(
            "/watch/rules/alpha",
            json={"enabled": False},
            headers=_auth(operator_token),
        )
        assert resp.status_code == 200
        # delete must not happen on a no-rename PATCH
        mock_assembly.store().delete_rule.assert_not_called()

    def test_patch_with_same_new_name_acts_like_put(self, client, operator_token, mock_assembly):
        existing = FakeRule(name="alpha", enabled=True, source_expr="latest")
        mock_assembly.store().get_rule_by_name.return_value = existing
        resp = client.patch(
            "/watch/rules/alpha",
            json={"new_name": "alpha", "enabled": False},
            headers=_auth(operator_token),
        )
        assert resp.status_code == 200
        mock_assembly.store().delete_rule.assert_not_called()

    def test_patch_rename_when_target_free(self, client, operator_token, mock_assembly):
        existing = FakeRule(name="alpha", enabled=True, source_expr="latest")
        # First lookup returns existing; second (rename collision check) returns None
        mock_assembly.store().get_rule_by_name.side_effect = [existing, None]
        resp = client.patch(
            "/watch/rules/alpha",
            json={"new_name": "beta"},
            headers=_auth(operator_token),
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "beta"
        mock_assembly.store().delete_rule.assert_called_once_with("alpha")
        mock_assembly.store().upsert_rule.assert_called()

    def test_patch_rename_to_existing_returns_409(self, client, operator_token, mock_assembly):
        existing = FakeRule(name="alpha", enabled=True, source_expr="latest")
        clash = FakeRule(name="beta", enabled=True, source_expr="latest")
        mock_assembly.store().get_rule_by_name.side_effect = [existing, clash]
        resp = client.patch(
            "/watch/rules/alpha",
            json={"new_name": "beta"},
            headers=_auth(operator_token),
        )
        assert resp.status_code == 409
        mock_assembly.store().delete_rule.assert_not_called()

    def test_patch_rename_with_blank_new_name_returns_422(self, client, operator_token, mock_assembly):
        existing = FakeRule(name="alpha", enabled=True, source_expr="latest")
        mock_assembly.store().get_rule_by_name.return_value = existing
        resp = client.patch(
            "/watch/rules/alpha",
            json={"new_name": "   "},
            headers=_auth(operator_token),
        )
        # Explicit whitespace-only new_name is malformed: user supplied a
        # value but it would rename to nothing. 422 is correct, and the
        # old row must NOT be deleted.
        assert resp.status_code == 422
        mock_assembly.store().delete_rule.assert_not_called()

    def test_patch_rename_to_invalid_name_returns_422(self, client, operator_token, mock_assembly):
        # New name that survives strip but is rejected by WatchRule
        # (e.g. all-whitespace inside the dataclass _require_non_empty).
        # Here we use a single valid name but with negative threshold to
        # confirm 422 path on the renamed-construct flow.
        existing = FakeRule(name="alpha", enabled=True, source_expr="latest")
        mock_assembly.store().get_rule_by_name.side_effect = [existing, None]
        resp = client.patch(
            "/watch/rules/alpha",
            json={"new_name": "beta", "threshold": -1.0},
            headers=_auth(operator_token),
        )
        assert resp.status_code == 422
        mock_assembly.store().delete_rule.assert_not_called()

    def test_patch_as_viewer_forbidden(self, client, viewer_token):
        resp = client.patch(
            "/watch/rules/alpha",
            json={"new_name": "beta"},
            headers=_auth(viewer_token),
        )
        assert resp.status_code == 403

    def test_patch_nonexistent_returns_404(self, client, operator_token, mock_assembly):
        mock_assembly.store().get_rule_by_name.return_value = None
        resp = client.patch(
            "/watch/rules/nope",
            json={"new_name": "beta"},
            headers=_auth(operator_token),
        )
        assert resp.status_code == 404


class TestCDKeyAPI:
    def test_get_cdkey_settings_as_viewer(self, client, viewer_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.get_cdkey_settings.return_value = {
            "enabled": False,
            "sources": "latest",
            "scan_interval_minutes": 2,
            "mode": "push_only",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "claim_failure_cooldown_minutes": 60,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": False,
        }

        resp = client.get("/watch/cdkey/settings", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()["mode"] == "push_only"
        assert resp.json()["configured_interval_minutes"] == 2
        assert resp.json()["global_scan_interval_minutes"] == 10
        assert resp.json()["effective_min_interval_minutes"] == 10
        assert resp.json()["bounded_by_global_scan"] is True
        assert "全局 watch 扫描周期" in resp.json()["cadence_note"]
        store.get_cdkey_settings.assert_called_once()

    def test_update_cdkey_settings_as_operator(self, client, operator_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.save_cdkey_settings.return_value = {
            "enabled": True,
            "sources": "latest",
            "scan_interval_minutes": 1,
            "mode": "push_only",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "claim_failure_cooldown_minutes": 60,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": False,
        }

        resp = client.put(
            "/watch/cdkey/settings",
            headers=_auth(operator_token),
            json={"enabled": True, "scan_interval_minutes": 1},
        )

        assert resp.status_code == 200
        assert resp.json()["enabled"] is True
        store.save_cdkey_settings.assert_called_once_with(
            {"enabled": True, "scan_interval_minutes": 1}
        )

    def test_update_cdkey_settings_reloads_runtime_after_save(
        self, client, operator_token, mock_assembly
    ):
        store = mock_assembly.store.return_value
        store.save_cdkey_settings.return_value = {
            "enabled": True,
            "sources": "latest",
            "scan_interval_minutes": 2,
            "mode": "push_only",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "claim_failure_cooldown_minutes": 60,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": False,
        }

        resp = client.put(
            "/watch/cdkey/settings",
            json={"enabled": True},
            headers=_auth(operator_token),
        )

        assert resp.status_code == 200
        mock_assembly.reload_runtime.assert_called_once()

    def test_viewer_cannot_update_cdkey_settings(self, client, viewer_token):
        resp = client.put(
            "/watch/cdkey/settings",
            headers=_auth(viewer_token),
            json={"enabled": True},
        )

        assert resp.status_code == 403

    def test_update_cdkey_settings_rejects_invalid_mode(
        self,
        client,
        operator_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.save_cdkey_settings.return_value = {
            "enabled": False,
            "sources": "latest",
            "scan_interval_minutes": 2,
            "mode": "auto_claim",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "claim_failure_cooldown_minutes": 60,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": True,
        }

        resp = client.put(
            "/watch/cdkey/settings",
            headers=_auth(operator_token),
            json={"mode": "claim_everything"},
        )

        assert resp.status_code == 422
        assert "mode must be push_only or auto_claim" in resp.json()["detail"]
        store.save_cdkey_settings.assert_not_called()

    def test_update_cdkey_settings_rejects_auto_claim_without_risk_ack(
        self,
        client,
        operator_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.get_cdkey_settings.return_value = {
            "enabled": False,
            "sources": "latest",
            "scan_interval_minutes": 2,
            "mode": "push_only",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "claim_failure_cooldown_minutes": 60,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": False,
        }

        resp = client.put(
            "/watch/cdkey/settings",
            headers=_auth(operator_token),
            json={"mode": "auto_claim"},
        )

        assert resp.status_code == 422
        assert "auto_claim requires risk_acknowledged=true" in resp.json()["detail"]
        store.save_cdkey_settings.assert_not_called()

    def test_update_cdkey_settings_rejects_auto_claim_without_submitted_risk_ack(
        self,
        client,
        operator_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.get_cdkey_settings.return_value = {
            "enabled": False,
            "sources": "latest",
            "scan_interval_minutes": 2,
            "mode": "push_only",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "claim_failure_cooldown_minutes": 60,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": True,
        }
        store.save_cdkey_settings.return_value = {
            "enabled": False,
            "sources": "latest",
            "scan_interval_minutes": 2,
            "mode": "auto_claim",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "claim_failure_cooldown_minutes": 60,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": True,
        }

        resp = client.put(
            "/watch/cdkey/settings",
            headers=_auth(operator_token),
            json={"mode": "auto_claim"},
        )

        assert resp.status_code == 422
        assert "auto_claim requires risk_acknowledged=true" in resp.json()["detail"]
        store.save_cdkey_settings.assert_not_called()

    def test_update_cdkey_settings_rejects_auto_claim_when_gate_is_no_go(
        self,
        client,
        operator_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.save_cdkey_settings.return_value = {
            "enabled": False,
            "sources": "latest",
            "scan_interval_minutes": 2,
            "mode": "auto_claim",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "claim_failure_cooldown_minutes": 60,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": True,
        }

        resp = client.put(
            "/watch/cdkey/settings",
            headers=_auth(operator_token),
            json={"mode": "auto_claim", "risk_acknowledged": True},
        )

        assert resp.status_code == 422
        assert "auto_claim requires release gate decision=go" in resp.json()["detail"]
        store.save_cdkey_settings.assert_not_called()

    def test_update_cdkey_settings_allows_auto_claim_with_submitted_risk_ack_and_go_gate(
        self,
        client,
        operator_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.save_cdkey_settings.return_value = {
            "enabled": False,
            "sources": "latest",
            "scan_interval_minutes": 2,
            "mode": "auto_claim",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "claim_failure_cooldown_minutes": 60,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": True,
        }

        with patch(
            "web_admin.services.watch_operator.cdkey_gate_summary",
            return_value={
                "decision": "go",
                "blockers": [],
                "has_live_har": True,
                "auto_claim_default_enabled": False,
            },
        ):
            resp = client.put(
                "/watch/cdkey/settings",
                headers=_auth(operator_token),
                json={"mode": "auto_claim", "risk_acknowledged": True},
            )

        assert resp.status_code == 200
        assert resp.json()["risk_acknowledged"] is True
        store.save_cdkey_settings.assert_called_once_with(
            {"mode": "auto_claim", "risk_acknowledged": True}
        )

    def test_list_cdkey_history_as_viewer(self, client, viewer_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.list_cdkey_detections.return_value = [
            {
                "id": 1,
                "receive_uuid": "11111111-2222-3333-4444-555555555555",
                "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
                "topic_id": 1,
                "topic_url": "https://linux.do/t/1",
                "topic_title": "CDKey",
                "source_key": "latest",
                "found_in": "body",
                "first_seen_at": "2026-06-08T10:00:00+00:00",
                "last_seen_at": "2026-06-08T10:00:00+00:00",
                "push_status": "pushed",
                "pushed_at": "2026-06-08T10:00:00+00:00",
                "claim_status": "not_attempted",
                "claim_attempted_at": None,
                "claim_result_summary": None,
                "error": None,
                "created_at": "2026-06-08T10:00:00+00:00",
                "updated_at": "2026-06-08T10:00:00+00:00",
            }
        ]

        resp = client.get("/watch/cdkey/history?offset=10&limit=25", headers=_auth(viewer_token))

        assert resp.status_code == 200
        data = resp.json()
        assert data["items"][0]["push_status"] == "pushed"
        assert data["offset"] == 10
        assert data["limit"] == 25
        store.list_cdkey_detections.assert_called_once_with(
            limit=25,
            offset=10,
            push_status=None,
            claim_status=None,
            source_key=None,
            query=None,
        )

    def test_list_cdkey_history_passes_filters(self, client, viewer_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.list_cdkey_detections.return_value = []

        resp = client.get(
            (
                "/watch/cdkey/history?push_status=push_failed"
                "&claim_status=claim_failed&source_key=latest&q=abc"
            ),
            headers=_auth(viewer_token),
        )

        assert resp.status_code == 200
        store.list_cdkey_detections.assert_called_once_with(
            limit=50,
            offset=0,
            push_status="push_failed",
            claim_status="claim_failed",
            source_key="latest",
            query="abc",
        )

    def test_list_cdkey_runs_as_viewer(self, client, viewer_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.list_recent_cdkey_runs.return_value = [{
            "run_at": "2026-06-08T10:00:00+00:00",
            "task_key": "cdkey::latest",
            "source_key": "latest",
            "collector": "api",
            "fetched_count": 5,
            "candidate_count": 2,
            "detected_count": 1,
            "pushed_count": 1,
            "claimed_count": 1,
            "error": None,
        }]

        resp = client.get("/watch/cdkey/runs", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()[0]["claimed_count"] == 1
        store.list_recent_cdkey_runs.assert_called_once_with(limit=20)

    def test_list_cdkey_claim_events_as_viewer(self, client, viewer_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.list_recent_cdkey_claim_events.return_value = [{
            "id": 1,
            "event_at": "2026-06-09T01:00:00+00:00",
            "detection_id": 1,
            "event_type": "blocked_by_risk_control",
            "source": "auto",
            "status": "blocked_by_risk_control",
            "summary": "登录或风控拦截",
            "receive_uuid": "11111111-2222-3333-4444-555555555555",
            "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
            "topic_title": "分享 CDKey",
            "topic_url": "https://linux.do/t/1",
        }]

        resp = client.get("/watch/cdkey/claim-events", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()[0]["event_type"] == "blocked_by_risk_control"
        assert resp.json()[0]["topic_title"] == "分享 CDKey"
        store.list_recent_cdkey_claim_events.assert_called_once_with(limit=20)

    def test_get_cdkey_summary_as_viewer(self, client, viewer_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.count_cdkey_manual_claim_queue.return_value = 2
        store.cdkey_detection_status_summary.return_value = {
            "detections_total": 9,
            "push_failed": 2,
            "claim_failed": 1,
            "risk_blocked": 3,
        }
        store.list_recent_cdkey_runs.return_value = [{
            "run_at": "2026-06-09T01:00:00+00:00",
            "task_key": "cdkey::latest",
            "source_key": "latest",
            "collector": "api",
            "fetched_count": 30,
            "candidate_count": 1,
            "detected_count": 1,
            "pushed_count": 1,
            "claimed_count": 0,
            "error": "scan boom",
        }]
        store.list_recent_cdkey_claim_events.return_value = [{
            "id": 1,
            "event_at": "2026-06-09T01:10:00+00:00",
            "detection_id": 1,
            "event_type": "risk_stop",
            "source": "system",
            "status": "blocked_by_risk_control",
            "summary": "stopped current claim run after risk-control block",
            "receive_uuid": None,
            "receive_url": None,
            "topic_title": None,
            "topic_url": None,
        }]

        resp = client.get("/watch/cdkey/summary", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()["manual_claim_queue_count"] == 2
        assert resp.json()["latest_scan_error"] == "scan boom"
        assert resp.json()["latest_claim_event"]["event_type"] == "risk_stop"
        assert resp.json()["gate"]["decision"] == "no_go"
        assert resp.json()["gate"]["has_live_har"] is False
        assert resp.json()["gate"]["auto_claim_default_enabled"] is False
        assert resp.json()["detections_total"] == 9
        assert resp.json()["push_failed_count"] == 2
        assert resp.json()["claim_failed_count"] == 1
        assert resp.json()["risk_blocked_count"] == 3

    def test_get_cdkey_summary_reports_manual_claim_not_ready_without_risk_ack(
        self,
        client,
        viewer_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.count_cdkey_manual_claim_queue.return_value = 0
        store.cdkey_detection_status_summary.return_value = {
            "detections_total": 0,
            "push_failed": 0,
            "claim_failed": 0,
            "risk_blocked": 0,
        }
        store.list_recent_cdkey_runs.return_value = []
        store.list_recent_cdkey_claim_events.return_value = []
        store.get_cdkey_settings.return_value = {"risk_acknowledged": False}
        mock_assembly.runtime.return_value = {"cdkey_claim_executor": MagicMock()}

        resp = client.get("/watch/cdkey/summary", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()["manual_claim_ready"] is False
        assert resp.json()["manual_claim_blockers"] == [
            "risk_acknowledgement_required"
        ]

    def test_get_cdkey_summary_reports_manual_claim_not_ready_without_executor(
        self,
        client,
        viewer_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.count_cdkey_manual_claim_queue.return_value = 0
        store.cdkey_detection_status_summary.return_value = {
            "detections_total": 0,
            "push_failed": 0,
            "claim_failed": 0,
            "risk_blocked": 0,
        }
        store.list_recent_cdkey_runs.return_value = []
        store.list_recent_cdkey_claim_events.return_value = []
        store.get_cdkey_settings.return_value = {"risk_acknowledged": True}
        mock_assembly.runtime.return_value = {}

        resp = client.get("/watch/cdkey/summary", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()["manual_claim_ready"] is False
        assert resp.json()["manual_claim_blockers"] == [
            "claim_executor_unavailable"
        ]

    def test_get_cdkey_summary_reports_manual_claim_blocked_when_runtime_fails(
        self,
        client,
        viewer_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.count_cdkey_manual_claim_queue.return_value = 0
        store.cdkey_detection_status_summary.return_value = {
            "detections_total": 0,
            "push_failed": 0,
            "claim_failed": 0,
            "risk_blocked": 0,
        }
        store.list_recent_cdkey_runs.return_value = []
        store.list_recent_cdkey_claim_events.return_value = []
        store.get_cdkey_settings.return_value = {"risk_acknowledged": True}
        mock_assembly.runtime.side_effect = RuntimeError("runtime boom")

        resp = client.get("/watch/cdkey/summary", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()["manual_claim_ready"] is False
        assert resp.json()["manual_claim_blockers"] == [
            "claim_executor_unavailable"
        ]

    def test_get_cdkey_summary_reports_manual_claim_ready(
        self,
        client,
        viewer_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.count_cdkey_manual_claim_queue.return_value = 0
        store.cdkey_detection_status_summary.return_value = {
            "detections_total": 0,
            "push_failed": 0,
            "claim_failed": 0,
            "risk_blocked": 0,
        }
        store.list_recent_cdkey_runs.return_value = []
        store.list_recent_cdkey_claim_events.return_value = []
        store.get_cdkey_settings.return_value = {"risk_acknowledged": True}
        mock_assembly.runtime.return_value = {"cdkey_claim_executor": MagicMock()}

        resp = client.get("/watch/cdkey/summary", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()["manual_claim_ready"] is True
        assert resp.json()["manual_claim_blockers"] == []

    def test_get_cdkey_summary_reports_latest_candidate_miss_as_info(
        self,
        client,
        viewer_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.count_cdkey_manual_claim_queue.return_value = 0
        store.cdkey_detection_status_summary.return_value = {
            "detections_total": 0,
            "push_failed": 0,
            "claim_failed": 0,
            "risk_blocked": 0,
        }
        store.list_recent_cdkey_runs.return_value = [{
            "run_at": "2026-06-09T01:00:00+00:00",
            "task_key": "cdkey::latest",
            "source_key": "latest",
            "collector": "api",
            "fetched_count": 30,
            "candidate_count": 1,
            "detected_count": 0,
            "pushed_count": 0,
            "claimed_count": 0,
            "error": None,
        }]
        store.list_recent_cdkey_claim_events.return_value = []

        resp = client.get("/watch/cdkey/summary", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()["health"]["severity"] == "info"
        assert (
            "cdkey_candidates_without_detection"
            in resp.json()["health"]["warnings"]
        )
        assert (
            "cdkey_repeated_candidates_without_detection"
            not in resp.json()["health"]["warnings"]
        )

    def test_get_cdkey_summary_warns_on_repeated_candidate_misses(
        self,
        client,
        viewer_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.count_cdkey_manual_claim_queue.return_value = 0
        store.cdkey_detection_status_summary.return_value = {
            "detections_total": 0,
            "push_failed": 0,
            "claim_failed": 0,
            "risk_blocked": 0,
        }
        store.list_recent_cdkey_runs.return_value = [
            {
                "run_at": "2026-06-09T01:02:00+00:00",
                "task_key": "cdkey::latest",
                "source_key": "latest",
                "collector": "api",
                "fetched_count": 30,
                "candidate_count": 1,
                "detected_count": 0,
                "pushed_count": 0,
                "claimed_count": 0,
                "error": None,
            },
            {
                "run_at": "2026-06-09T01:01:00+00:00",
                "task_key": "cdkey::latest",
                "source_key": "latest",
                "collector": "api",
                "fetched_count": 30,
                "candidate_count": 1,
                "detected_count": 0,
                "pushed_count": 0,
                "claimed_count": 0,
                "error": None,
            },
            {
                "run_at": "2026-06-09T01:00:00+00:00",
                "task_key": "cdkey::latest",
                "source_key": "latest",
                "collector": "api",
                "fetched_count": 30,
                "candidate_count": 1,
                "detected_count": 0,
                "pushed_count": 0,
                "claimed_count": 0,
                "error": None,
            },
        ]
        store.list_recent_cdkey_claim_events.return_value = []

        resp = client.get("/watch/cdkey/summary", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()["health"]["severity"] == "warning"
        assert (
            "cdkey_repeated_candidates_without_detection"
            in resp.json()["health"]["warnings"]
        )
        store.list_recent_cdkey_runs.assert_called_once_with(limit=10)

    def test_manual_cdkey_claim_requires_operator(self, client, viewer_token):
        resp = client.post("/watch/cdkey/1/claim", headers=_auth(viewer_token))

        assert resp.status_code == 403

    def test_manual_cdkey_claim_returns_503_without_executor(
        self,
        client,
        operator_token,
        mock_assembly,
    ):
        mock_assembly.runtime.return_value = {}

        resp = client.post("/watch/cdkey/1/claim", headers=_auth(operator_token))

        assert resp.status_code == 503
        assert "cdkey claim executor unavailable" in resp.json()["detail"]

    def test_manual_cdkey_claim_requires_risk_acknowledgement(
        self,
        client,
        operator_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        mock_assembly.runtime.return_value = {"cdkey_claim_executor": MagicMock()}
        store.get_cdkey_settings.return_value = {"risk_acknowledged": False}
        store.get_cdkey_detection.return_value = {"id": 1, "claim_status": "not_attempted"}

        resp = client.post("/watch/cdkey/1/claim", headers=_auth(operator_token))

        assert resp.status_code == 422
        assert "risk_acknowledged" in resp.json()["detail"]

    def test_manual_cdkey_claim_enqueues_detection(
        self,
        client,
        operator_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        mock_assembly.runtime.return_value = {"cdkey_claim_executor": MagicMock()}
        store.get_cdkey_settings.return_value = {"risk_acknowledged": True}
        store.get_cdkey_detection.return_value = {"id": 1, "claim_status": "not_attempted"}
        store.enqueue_cdkey_manual_claim.return_value = True

        resp = client.post("/watch/cdkey/1/claim", headers=_auth(operator_token))

        assert resp.status_code == 200
        assert resp.json()["status"] == "queued"
        store.enqueue_cdkey_manual_claim.assert_called_once_with(1)

    def test_manual_cdkey_claim_queues_when_executor_available(
        self,
        client,
        operator_token,
        mock_assembly,
    ):
        store = mock_assembly.store.return_value
        store.get_cdkey_detection.return_value = {
            "id": 1,
            "receive_uuid": "11111111-2222-3333-4444-555555555555",
            "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
            "topic_id": 1,
            "topic_url": "https://linux.do/t/1",
            "topic_title": "CDKey",
            "source_key": "latest",
            "found_in": "body",
            "first_seen_at": "2026-06-08T10:00:00+00:00",
            "last_seen_at": "2026-06-08T10:00:00+00:00",
            "push_status": "pushed",
            "pushed_at": "2026-06-08T10:00:00+00:00",
            "claim_status": "not_attempted",
            "claim_attempted_at": None,
            "claim_result_summary": None,
            "error": None,
        }
        store.get_cdkey_settings.return_value = {"risk_acknowledged": True}
        store.enqueue_cdkey_manual_claim.return_value = True
        executor = MagicMock()
        executor.claim = AsyncMock(return_value=("claimed", "领取成功"))
        mock_assembly.runtime.return_value = {"cdkey_claim_executor": executor}

        resp = client.post("/watch/cdkey/1/claim", headers=_auth(operator_token))

        assert resp.status_code == 200
        assert resp.json() == {
            "id": 1,
            "status": "queued",
            "detail": "manual claim queued",
        }
        executor.claim.assert_not_called()
        store.get_cdkey_detection.assert_called_once_with(1)
        store.enqueue_cdkey_manual_claim.assert_called_once_with(1)
