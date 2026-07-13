"""Tests for audit middleware + /admin/audit-log."""

from __future__ import annotations

import os

import jwt
import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig
from web_admin.services.audit_log import AuditLogQueue


@pytest.fixture
def client(tmp_path):
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
    )
    app = create_app(config)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_token(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    return resp.json()["access_token"]


@pytest.fixture
def viewer_token(client):
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role
    create_user(client.app.state.config.db_path, "v", "p", Role.viewer)
    resp = client.post("/auth/login", json={"username": "v", "password": "p"})
    return resp.json()["access_token"]


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _audit_rows(client, admin_token, **params):
    resp = client.get(
        "/admin/audit-log",
        headers=_auth(admin_token),
        params=params,
    )
    assert resp.status_code == 200
    return resp.json()["entries"]


class TestAuditMiddleware:
    def test_login_failure_recorded(self, client, admin_token):
        client.post("/auth/login", json={"username": "admin", "password": "wrong"})
        rows = _audit_rows(client, admin_token, target_kind="auth", action="login")
        assert any(
            r["path"] == "/auth/login"
            and r["status_code"] == 401
            and r["user"] == "admin"
            for r in rows
        )

    def test_settings_put_recorded(self, client, admin_token):
        resp = client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers=_auth(admin_token),
            json={"value": 48.0},
        )
        assert resp.status_code == 200
        rows = _audit_rows(client, admin_token, target_kind="setting")
        assert rows
        latest = rows[0]
        assert latest["target_id"] == "WATCH_DEDUP_COOLDOWN_HOURS"
        assert latest["user"] == "admin"
        assert latest["role"] == "admin"
        assert latest["status_code"] == 200
        assert "48" in (latest["payload"] or "")
        # Phase 2 keeps audit lightweight: no before/after snapshots.
        assert latest["before"] is None
        assert latest["after"] is None

    def test_password_masked_in_payload(self, client, admin_token):
        # Login attempt body contains "password" → middleware should mask
        client.post(
            "/auth/login",
            json={"username": "admin", "password": "supersecret"},
        )
        rows = _audit_rows(client, admin_token, target_kind="auth", action="login")
        for r in rows:
            assert "supersecret" not in (r["payload"] or "")
        # The masked stub appears in at least one of those rows
        assert any('"****"' in (r["payload"] or "") for r in rows)

    def test_get_not_recorded(self, client, admin_token):
        # GET /admin/settings — should NOT enter audit log
        client.get("/admin/settings", headers=_auth(admin_token))
        rows = _audit_rows(client, admin_token, target_kind="setting")
        assert all(r["method"] != "GET" for r in rows)

    def test_request_id_in_response_header(self, client, admin_token):
        resp = client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers=_auth(admin_token),
            json={"value": 36.0},
        )
        assert resp.status_code == 200
        assert "X-Request-ID" in resp.headers
        rid = resp.headers["X-Request-ID"]
        rows = _audit_rows(client, admin_token, target_kind="setting")
        assert any(r["request_id"] == rid for r in rows)

    def test_rejected_forged_token_does_not_spoof_audit_identity(self, client, admin_token):
        forged = jwt.encode(
            {"sub": "admin", "role": "admin"},
            "wrong-secret",
            algorithm="HS256",
        )

        resp = client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers=_auth(forged),
            json={"value": 12.0},
        )

        assert resp.status_code == 401
        rows = _audit_rows(client, admin_token, target_kind="setting")
        latest = next(r for r in rows if r["status_code"] == 401)
        assert latest["user"] is None
        assert latest["role"] is None

    def test_empty_bearer_token_is_rejected_without_500(self, client, admin_token):
        resp = client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers={"Authorization": "Bearer "},
            json={"value": 12.0},
        )

        assert resp.status_code == 401
        rows = _audit_rows(client, admin_token, target_kind="setting")
        latest = next(r for r in rows if r["status_code"] == 401)
        assert latest["user"] is None
        assert latest["role"] is None


class TestAuditLogQuery:
    def test_filter_by_user(self, client, admin_token):
        # Generate an event as admin
        client.put(
            "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
            headers=_auth(admin_token),
            json={"value": 24.0},
        )
        rows = _audit_rows(client, admin_token, user_filter="admin")
        assert rows
        assert all(r["user"] == "admin" for r in rows)

    def test_admin_only(self, client, viewer_token):
        resp = client.get("/admin/audit-log", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_unauthenticated_rejected(self, client):
        assert client.get("/admin/audit-log").status_code == 401

    def test_limit_clamp(self, client, admin_token):
        # Generate 5 events
        for i in range(5):
            client.put(
                "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
                headers=_auth(admin_token),
                json={"value": 10.0 + i},
            )
        rows = _audit_rows(client, admin_token, limit=2)
        assert len(rows) <= 2

    def test_offset_and_total(self, client, admin_token):
        for i in range(5):
            client.put(
                "/admin/settings/WATCH_DEDUP_COOLDOWN_HOURS",
                headers=_auth(admin_token),
                json={"value": 20.0 + i},
            )
        resp = client.get(
            "/admin/audit-log",
            headers=_auth(admin_token),
            params={"limit": 2, "offset": 0, "user": "admin"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["limit"] == 2
        assert body["offset"] == 0
        assert body["total"] >= 5
        assert len(body["entries"]) == 2

        page2 = client.get(
            "/admin/audit-log",
            headers=_auth(admin_token),
            params={"limit": 2, "offset": 2, "user": "admin"},
        ).json()
        assert page2["offset"] == 2
        assert page2["total"] == body["total"]
        assert len(page2["entries"]) == 2
        assert {e["id"] for e in body["entries"]}.isdisjoint(
            {e["id"] for e in page2["entries"]}
        )


class TestAuditLogQueue:
    def test_record_only_enqueues_until_drain(self):
        class Sink:
            def __init__(self):
                self.records = []

            def record(self, **kwargs):
                self.records.append(kwargs)

        sink = Sink()
        queue = AuditLogQueue(sink)  # type: ignore[arg-type]
        queue.record(
            user="admin",
            role="admin",
            method="PUT",
            path="/admin/settings/X",
            target_kind="setting",
            target_id="X",
            action="put",
            status_code=200,
            payload='{"value":"****"}',
            request_id="rid",
        )

        assert sink.records == []
        assert queue.drain()
        assert sink.records[0]["request_id"] == "rid"

    def test_shutdown_flushes_worker_queue(self):
        class Sink:
            def __init__(self):
                self.records = []

            def record(self, **kwargs):
                self.records.append(kwargs)

        sink = Sink()
        queue = AuditLogQueue(sink)  # type: ignore[arg-type]
        queue.start()
        queue.record(
            user=None,
            role=None,
            method="POST",
            path="/auth/login",
            target_kind="auth",
            target_id=None,
            action="login",
            status_code=401,
        )

        assert queue.shutdown()
        assert len(sink.records) == 1

    def test_shutdown_flushes_without_worker(self):
        class Sink:
            def __init__(self):
                self.records = []

            def record(self, **kwargs):
                self.records.append(kwargs)

        sink = Sink()
        queue = AuditLogQueue(sink)  # type: ignore[arg-type]
        queue.record(
            user="admin",
            role="admin",
            method="PUT",
            path="/admin/settings/X",
            target_kind="setting",
            target_id="X",
            action="put",
            status_code=200,
        )

        assert queue.shutdown()
        assert len(sink.records) == 1
