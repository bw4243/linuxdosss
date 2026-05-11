"""Tests for /admin/notifier + /admin/push-log."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig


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


class TestNotifierStatus:
    def test_get_status_lists_three_channels(self, client, admin_token):
        resp = client.get("/admin/notifier", headers=_auth(admin_token))
        assert resp.status_code == 200
        names = {c["name"] for c in resp.json()["channels"]}
        assert names == {"webhook", "wecom_app", "email"}

    def test_get_status_unconfigured_unavailable(self, client, admin_token):
        resp = client.get("/admin/notifier", headers=_auth(admin_token))
        data = resp.json()["channels"]
        # By default no webhook URL → unavailable
        webhook = next(c for c in data if c["name"] == "webhook")
        assert webhook["available"] is False

    def test_webhook_url_masked_in_summary(self, client, admin_token):
        # Configure the webhook URL via settings, then verify GET masks it
        client.put(
            "/admin/settings/WECHAT_WEBHOOK",
            headers=_auth(admin_token),
            json={"value": "https://example.com/webhook/abc/123456"},
        )
        resp = client.get("/admin/notifier", headers=_auth(admin_token))
        webhook = next(
            c for c in resp.json()["channels"] if c["name"] == "webhook"
        )
        assert webhook["available"] is True
        masked = webhook["config_summary"]["url"]
        assert masked.startswith("***")
        assert "https://example.com/webhook/abc/123456" not in masked

    def test_get_status_viewer_forbidden(self, client, viewer_token):
        resp = client.get("/admin/notifier", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_put_webhook_updates_settings(self, client, admin_token):
        resp = client.put(
            "/admin/notifier/webhook",
            headers=_auth(admin_token),
            json={
                "url": "https://example.com/webhook/put",
                "message_type": "text",
                "enabled": True,
            },
        )
        assert resp.status_code == 200
        webhook = next(c for c in resp.json()["channels"] if c["name"] == "webhook")
        assert webhook["enabled"] is True
        assert webhook["available"] is True
        assert client.app.state.settings.get("WECHAT_WEBHOOK").endswith("/put")
        assert client.app.state.settings.get("WECOM_MESSAGE_TYPE") == "text"

    def test_enable_disable_email(self, client, admin_token):
        enabled = client.post("/admin/notifier/email/enable", headers=_auth(admin_token))
        assert enabled.status_code == 200
        assert client.app.state.settings.get("EMAIL_ENABLED") is True
        disabled = client.post("/admin/notifier/email/disable", headers=_auth(admin_token))
        assert disabled.status_code == 200
        assert client.app.state.settings.get("EMAIL_ENABLED") is False


class TestTestPush:
    def test_test_unknown_channel_404(self, client, admin_token):
        resp = client.post(
            "/admin/notifier/bogus/test", headers=_auth(admin_token)
        )
        assert resp.status_code == 404

    def test_test_webhook_delivers_via_mock_transport(self, client, admin_token, monkeypatch):
        sent: list[tuple] = []

        def fake_transport(url, body, headers):
            sent.append((url, body, headers))
            return 200

        # Configure URL + inject transport into the channel build
        client.put(
            "/admin/settings/WECHAT_WEBHOOK",
            headers=_auth(admin_token),
            json={"value": "https://example.com/webhook/test"},
        )

        from web_admin.services.notifier_service import NotifierService
        orig_build = NotifierService.build_channel

        def patched_build(self, name, **kwargs):
            # test_push always passes webhook_transport=None, so use
            # explicit overwrite rather than setdefault.
            if name == "webhook":
                kwargs["webhook_transport"] = fake_transport
            return orig_build(self, name, **kwargs)

        monkeypatch.setattr(NotifierService, "build_channel", patched_build)

        resp = client.post(
            "/admin/notifier/webhook/test", headers=_auth(admin_token)
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["delivered"] is True
        assert data["attempts"] >= 1
        assert sent  # transport invoked

    def test_test_webhook_failure_is_logged(self, client, admin_token, monkeypatch):
        def fake_transport(*args, **kwargs):
            return 500

        client.put(
            "/admin/settings/WECHAT_WEBHOOK",
            headers=_auth(admin_token),
            json={"value": "https://example.com/webhook/fail"},
        )

        from web_admin.services.notifier_service import NotifierService
        orig_build = NotifierService.build_channel

        def patched_build(self, name, **kwargs):
            if name == "webhook":
                kwargs["webhook_transport"] = fake_transport
            return orig_build(self, name, **kwargs)

        monkeypatch.setattr(NotifierService, "build_channel", patched_build)

        resp = client.post(
            "/admin/notifier/webhook/test", headers=_auth(admin_token)
        )
        assert resp.status_code == 200
        assert resp.json()["delivered"] is False
        # Check push log captured the failure
        log_resp = client.get(
            "/admin/push-log?channel=webhook", headers=_auth(admin_token)
        )
        entries = log_resp.json()["entries"]
        assert any(e["status"] == "failed" for e in entries)

        watch_log_resp = client.get(
            "/watch/push/log?channel=webhook", headers=_auth(admin_token)
        )
        assert watch_log_resp.status_code == 200
        assert any(e["status"] == "failed" for e in watch_log_resp.json()["entries"])

    def test_test_viewer_forbidden(self, client, viewer_token):
        resp = client.post(
            "/admin/notifier/webhook/test", headers=_auth(viewer_token)
        )
        assert resp.status_code == 403


class TestPushLog:
    def test_empty_log(self, client, admin_token):
        resp = client.get("/admin/push-log", headers=_auth(admin_token))
        assert resp.status_code == 200
        assert resp.json() == {"entries": []}

    def test_viewer_can_read(self, client, viewer_token):
        resp = client.get("/admin/push-log", headers=_auth(viewer_token))
        assert resp.status_code == 200
