"""Tests for UI-5 in-app messages and SSE auth."""

from __future__ import annotations

import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

from web_admin.app import _push_log_and_message, create_app
from web_admin.auth.models import Role
from web_admin.auth.service import create_user
from web_admin.config import WebAdminConfig
from web_admin.routers.messages import _authenticate_sse
from web_admin.services.messages import InAppMessageService, SSEBroadcaster
from web_admin.services.push_log import PushLog
from content_watch.notifier import NotifyPayload


@pytest.fixture
def client(tmp_path):
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret-key-for-messages-32x",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
        watch_profile_path=str(tmp_path / "watch_profile.json"),
        watch_sources_path=str(tmp_path / "watch_sources.json"),
    )
    app = create_app(config)
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str = "pass123") -> str:
    resp = client.post("/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_broadcast_messages_have_per_user_read_and_delete_state(client):
    config = client.app.state.config
    create_user(config.db_path, "op1", "pass123", Role.operator)
    create_user(config.db_path, "op2", "pass123", Role.operator)
    token1 = _login(client, "op1")
    token2 = _login(client, "op2")

    created = client.app.state.messages.create_broadcast_messages(
        title="命中 A",
        body="body",
        category="hit",
        link="/hits/1",
    )

    assert {"admin", "op1", "op2"}.issubset(created)

    op1_payload = client.get("/me/messages", headers=_auth(token1)).json()
    op2_payload = client.get("/me/messages", headers=_auth(token2)).json()
    assert op1_payload["total"] == 1
    assert op2_payload["total"] == 1
    assert op1_payload["limit"] == 50
    assert op1_payload["offset"] == 0
    op1_messages = op1_payload["items"]
    op2_messages = op2_payload["items"]
    assert len(op1_messages) == 1
    assert len(op2_messages) == 1
    assert op1_messages[0]["id"] != op2_messages[0]["id"]

    resp = client.post(f"/me/messages/{op1_messages[0]['id']}/read", headers=_auth(token1))
    assert resp.status_code == 200
    assert client.get("/me/messages/unread-count", headers=_auth(token1)).json()["count"] == 0
    assert client.get("/me/messages/unread-count", headers=_auth(token2)).json()["count"] == 1

    resp = client.delete(f"/me/messages/{op1_messages[0]['id']}", headers=_auth(token1))
    assert resp.status_code == 200
    assert client.get("/me/messages", headers=_auth(token1)).json()["items"] == []
    assert client.get("/me/messages", headers=_auth(token1)).json()["total"] == 0
    assert len(client.get("/me/messages", headers=_auth(token2)).json()["items"]) == 1


def test_legacy_null_user_broadcast_is_materialized_before_mutation(client):
    config = client.app.state.config
    create_user(config.db_path, "op1", "pass123", Role.operator)
    create_user(config.db_path, "op2", "pass123", Role.operator)
    token1 = _login(client, "op1")
    token2 = _login(client, "op2")

    message_id = client.app.state.messages.create_message(
        title="legacy",
        body="legacy body",
        category="system",
        user=None,
    )

    resp = client.post(f"/me/messages/{message_id}/read", headers=_auth(token1))
    assert resp.status_code == 200

    op1_messages = client.get("/me/messages", headers=_auth(token1)).json()["items"]
    op2_messages = client.get("/me/messages", headers=_auth(token2)).json()["items"]
    assert op1_messages[0]["is_read"] is True
    assert op2_messages[0]["is_read"] is False
    assert op2_messages[0]["id"] != message_id


def test_push_hook_deduplicates_inapp_message_per_hit(client):
    config = client.app.state.config
    create_user(config.db_path, "op1", "pass123", Role.operator)
    messages = InAppMessageService(config.db_path)
    push_log = PushLog(config.db_path)
    broadcaster = SSEBroadcaster()

    for channel in ("webhook", "email"):
        _push_log_and_message(
            push_log,
            messages,
            broadcaster,
            hit_id=42,
            channel=channel,
            status="delivered",
            attempts=1,
            error=None,
            payload_title="same hit",
        )

    conn = sqlite3.connect(config.db_path)
    try:
        message_count = conn.execute(
            "SELECT COUNT(*) FROM web_admin_inapp_messages WHERE link = '/hits/42'"
        ).fetchone()[0]
        push_count = conn.execute("SELECT COUNT(*) FROM web_admin_push_log").fetchone()[0]
    finally:
        conn.close()

    assert message_count == 2  # seeded admin + op1, not duplicated per channel
    assert push_count == 2


def test_system_alert_hook_creates_broadcast_message(client):
    from watch_runtime.system_alerts import SystemAlertEvent
    from web_admin.app import _system_alert_message

    config = client.app.state.config
    create_user(config.db_path, "op1", "pass123", Role.operator)
    messages = InAppMessageService(config.db_path)
    broadcaster = SSEBroadcaster()

    _system_alert_message(
        messages,
        broadcaster,
        SystemAlertEvent(
            component="source",
            key="latest",
            status="degraded",
            category="cloudflare_challenge",
            detail="Cloudflare challenge response",
            consecutive_failures=3,
        ),
    )

    rows = messages.list_messages("op1")

    assert rows[0]["category"] == "system"
    assert rows[0]["title"] == "Watch degraded: latest"
    assert "cloudflare_challenge" in rows[0]["body"]


def test_list_messages_returns_paginated_shape(client):
    create_user(client.app.state.config.db_path, "op1", "pass123", Role.operator)
    token = _login(client, "op1")
    svc = client.app.state.messages
    for i in range(3):
        svc.create_message(title=f"m{i}", body=f"b{i}", category="info", user="op1")

    page1 = client.get("/me/messages?limit=2&offset=0", headers=_auth(token)).json()
    page2 = client.get("/me/messages?limit=2&offset=2", headers=_auth(token)).json()

    assert page1["total"] == 3
    assert page1["limit"] == 2
    assert page1["offset"] == 0
    assert len(page1["items"]) == 2
    assert page2["total"] == 3
    assert page2["offset"] == 2
    assert len(page2["items"]) == 1
    assert page1["items"][0]["id"] != page2["items"][0]["id"]


def test_web_admin_runtime_has_inapp_channel_without_external_notifier(client):
    runtime = client.app.state.watch_assembly.runtime()
    notifier = runtime["notifier"]

    result = notifier.notify(
        NotifyPayload(title="in-app only", body="body"),
        channel_filter={"inapp"},
    )

    assert result.delivered_count == 1


def test_web_admin_runtime_has_system_alert_dispatcher(client):
    runtime = client.app.state.watch_assembly.runtime()

    assert runtime["system_alert_dispatcher"] is not None


def test_login_sets_access_cookie_for_sse_and_access_token_query_is_rejected(client):
    access_token = _login(client, "admin", "admin123")

    login_response = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert "access_token=" in login_response.headers["set-cookie"]
    assert "HttpOnly" in login_response.headers["set-cookie"]

    request = _make_sse_cookie_request(client, access_token)
    assert _authenticate_sse(request) == "admin"

    # EventSource URLs must not carry the normal access token.
    rejected = _make_sse_query_request(client, access_token)
    assert _authenticate_sse(rejected) is None


def test_message_stream_rejects_revoked_authorization_token(client):
    access_token = _login(client, "admin", "admin123")

    revoked = client.post(
        "/auth/sessions/revoke-all",
        headers=_auth(access_token),
    )
    assert revoked.status_code == 200
    assert client.get("/auth/me", headers=_auth(access_token)).status_code == 401

    request = _make_sse_request(client, access_token)
    assert _authenticate_sse(request) is None


def _make_sse_request(client: TestClient, access_token: str):
    from starlette.requests import Request

    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/me/messages/stream",
            "headers": [(b"authorization", f"Bearer {access_token}".encode("ascii"))],
            "query_string": b"",
            "app": client.app,
            "server": ("testserver", 80),
            "scheme": "http",
            "client": ("testclient", 50000),
        }
    )


def _make_sse_cookie_request(client: TestClient, access_token: str):
    from starlette.requests import Request

    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/me/messages/stream",
            "headers": [(b"cookie", f"access_token={access_token}".encode("ascii"))],
            "query_string": b"",
            "app": client.app,
            "server": ("testserver", 80),
            "scheme": "http",
            "client": ("testclient", 50000),
        }
    )


def _make_sse_query_request(client: TestClient, access_token: str):
    from starlette.requests import Request

    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/me/messages/stream",
            "headers": [],
            "query_string": f"token={access_token}".encode("ascii"),
            "app": client.app,
            "server": ("testserver", 80),
            "scheme": "http",
            "client": ("testclient", 50000),
        }
    )
