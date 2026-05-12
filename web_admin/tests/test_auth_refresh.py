"""Tests for JWT refresh token flow + multi-device sessions."""

import os
import time

import pytest
from fastapi.testclient import TestClient

from web_admin.config import WebAdminConfig
from web_admin.app import create_app


@pytest.fixture
def config(tmp_path):
    return WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret-key-32chars-long!!!!",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
    )


@pytest.fixture
def client(config):
    app = create_app(config)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def refresh_client(config):
    """Client with refresh feature enabled."""
    app = create_app(config)
    with TestClient(app) as c:
        # Enable refresh via settings
        settings = c.app.state.settings
        settings.set("WEB_ADMIN_REFRESH_ENABLED", True)
        settings.set("WEB_ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES", 15)
        settings.set("WEB_ADMIN_REFRESH_TOKEN_EXPIRE_DAYS", 14)
        settings.set("WEB_ADMIN_REFRESH_ROTATE", True)
        yield c


@pytest.fixture
def admin_token(refresh_client):
    resp = refresh_client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    return resp.json()["access_token"]


# --- Feature flag OFF: backward compat ---

def test_flag_off_login_no_session(client):
    """With refresh disabled, login returns only access_token (no session metadata)."""
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data.get("session_id") is None
    assert "refresh_token" not in resp.cookies


def test_flag_off_refresh_endpoint_fails(client):
    """With refresh disabled, /auth/refresh returns 401."""
    resp = client.post("/auth/refresh")
    assert resp.status_code == 401


def test_refresh_disabled_after_login_rejects_existing_cookie(refresh_client):
    """Disabling refresh after rollout rejects old refresh cookies and clears them."""
    login_resp = refresh_client.post(
        "/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_resp.status_code == 200
    assert refresh_client.cookies.get("refresh_token") is not None

    refresh_client.app.state.settings.set("WEB_ADMIN_REFRESH_ENABLED", False)

    resp = refresh_client.post("/auth/refresh")

    assert resp.status_code == 401
    assert resp.json()["detail"] == "Refresh token disabled"
    set_cookie = resp.headers.get("set-cookie", "")
    assert "refresh_token=" in set_cookie
    assert "Max-Age=0" in set_cookie


# --- Feature flag ON ---

def test_login_returns_session_metadata(refresh_client):
    resp = refresh_client.post(
        "/auth/login",
        json={"username": "admin", "password": "admin123", "device_label": "test-device"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["session_id"] is not None
    assert data["expires_at"] is not None
    # Check refresh cookie is set
    assert "refresh_token" in resp.cookies


def test_refresh_returns_new_access_token(refresh_client):
    # Login to get refresh cookie
    login_resp = refresh_client.post(
        "/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_resp.status_code == 200
    old_access = login_resp.json()["access_token"]

    # Use refresh endpoint
    refresh_resp = refresh_client.post("/auth/refresh")
    assert refresh_resp.status_code == 200
    data = refresh_resp.json()
    assert "access_token" in data
    assert data["access_token"] != old_access
    assert data["session_id"] is not None


def test_refresh_rotation_reuse_detection(refresh_client):
    """After rotation, using the old refresh token triggers reuse detection."""
    # Login
    login_resp = refresh_client.post(
        "/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_resp.status_code == 200
    # Save the original refresh cookie
    original_cookie = refresh_client.cookies.get("refresh_token")
    assert original_cookie is not None

    # First refresh: should succeed and rotate
    resp1 = refresh_client.post("/auth/refresh")
    assert resp1.status_code == 200

    # Clear cookies and set only the OLD cookie to simulate reuse
    refresh_client.cookies.clear()
    refresh_client.cookies.set("refresh_token", original_cookie)

    # Second use of old token: reuse detection → 401
    resp2 = refresh_client.post("/auth/refresh")
    assert resp2.status_code == 401
    assert "reuse" in resp2.json()["detail"].lower()


def test_access_token_expiry_then_refresh(refresh_client):
    """Access token with very short expiry → 401 → refresh → new access works."""
    # Enable very short access token
    settings = refresh_client.app.state.settings
    settings.set("WEB_ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES", 1)

    # Login
    login_resp = refresh_client.post(
        "/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_resp.status_code == 200
    access_token = login_resp.json()["access_token"]

    # Manually create a token that's already expired
    from web_admin.auth.tokens import create_access_token
    config = refresh_client.app.state.config
    expired_token = create_access_token(
        "admin", "admin", 0, config.secret_key, expire_minutes=0
    )

    # Wait a moment for it to be expired
    time.sleep(1)

    # Expired token should fail
    resp = refresh_client.get("/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert resp.status_code == 401

    # Refresh should work
    refresh_resp = refresh_client.post("/auth/refresh")
    assert refresh_resp.status_code == 200
    new_access = refresh_resp.json()["access_token"]

    # New access token should work
    resp = refresh_client.get("/auth/me", headers={"Authorization": f"Bearer {new_access}"})
    assert resp.status_code == 200


def test_session_list(refresh_client, admin_token):
    """GET /auth/sessions lists active sessions."""
    resp = refresh_client.get("/auth/sessions", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    sessions = resp.json()
    assert len(sessions) >= 1
    assert "id" in sessions[0]
    assert "expires_at" in sessions[0]


def test_session_delete(refresh_client, admin_token):
    """DELETE /auth/sessions/{id} revokes a session."""
    # List sessions
    resp = refresh_client.get("/auth/sessions", headers={"Authorization": f"Bearer {admin_token}"})
    sessions = resp.json()
    assert len(sessions) >= 1
    session_id = sessions[0]["id"]

    # Delete it
    resp = refresh_client.delete(
        f"/auth/sessions/{session_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200

    # Should no longer appear in list
    resp = refresh_client.get("/auth/sessions", headers={"Authorization": f"Bearer {admin_token}"})
    remaining_ids = [s["id"] for s in resp.json()]
    assert session_id not in remaining_ids


def test_session_revoke_all(refresh_client):
    """POST /auth/sessions/revoke-all revokes all sessions and increments token_version."""
    # Login twice to create multiple sessions
    resp1 = refresh_client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    token1 = resp1.json()["access_token"]
    resp2 = refresh_client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    token2 = resp2.json()["access_token"]

    # Revoke all using token2
    resp = refresh_client.post(
        "/auth/sessions/revoke-all",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert resp.status_code == 200

    # Old token1 should now be invalid (token_version incremented)
    resp = refresh_client.get("/auth/me", headers={"Authorization": f"Bearer {token1}"})
    assert resp.status_code == 401


def test_password_change_revokes_tokens(refresh_client):
    """Password change increments token_version, old access tokens fail."""
    # Login
    login_resp = refresh_client.post(
        "/auth/login", json={"username": "admin", "password": "admin123"}
    )
    old_token = login_resp.json()["access_token"]

    # Change password
    resp = refresh_client.put(
        "/auth/password",
        json={"old_password": "admin123", "new_password": "newpass456"},
        headers={"Authorization": f"Bearer {old_token}"},
    )
    assert resp.status_code == 200

    # Old token should now fail
    resp = refresh_client.get("/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert resp.status_code == 401

    # Login with new password should work
    resp = refresh_client.post(
        "/auth/login", json={"username": "admin", "password": "newpass456"}
    )
    assert resp.status_code == 200


def test_deactivate_revokes_tokens(refresh_client, admin_token):
    """Deactivating a user revokes their tokens."""
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role

    config = refresh_client.app.state.config
    create_user(config.db_path, "victim", "pass123", Role.viewer)

    # Login as victim
    victim_resp = refresh_client.post(
        "/auth/login", json={"username": "victim", "password": "pass123"}
    )
    victim_token = victim_resp.json()["access_token"]

    # Admin deactivates victim
    resp = refresh_client.delete(
        "/admin/users/victim",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200

    # Victim's token should fail
    resp = refresh_client.get("/auth/me", headers={"Authorization": f"Bearer {victim_token}"})
    assert resp.status_code == 401


def test_revocation_epoch(refresh_client):
    """TOKEN_REVOCATION_EPOCH increment invalidates all tokens with iat < epoch."""
    # Login
    login_resp = refresh_client.post(
        "/auth/login", json={"username": "admin", "password": "admin123"}
    )
    old_token = login_resp.json()["access_token"]

    # Set revocation epoch to future
    import time as _time
    future_epoch = int(_time.time()) + 9999
    settings = refresh_client.app.state.settings
    settings.set("WEB_ADMIN_TOKEN_REVOCATION_EPOCH", future_epoch)

    # Old token should fail
    resp = refresh_client.get("/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert resp.status_code == 401
    assert "revoked by server policy" in resp.json()["detail"].lower()


def test_admin_list_user_sessions(refresh_client, admin_token):
    """GET /admin/users/{username}/sessions returns sessions for admin."""
    resp = refresh_client.get(
        "/admin/users/admin/sessions",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_admin_revoke_user_sessions(refresh_client, admin_token):
    """POST /admin/users/{username}/revoke-sessions revokes all sessions."""
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role

    config = refresh_client.app.state.config
    create_user(config.db_path, "target", "pass123", Role.operator)

    # Login as target
    target_resp = refresh_client.post(
        "/auth/login", json={"username": "target", "password": "pass123"}
    )
    target_token = target_resp.json()["access_token"]

    # Admin revokes target's sessions
    resp = refresh_client.post(
        "/admin/users/target/revoke-sessions",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200

    # Target's token should fail
    resp = refresh_client.get("/auth/me", headers={"Authorization": f"Bearer {target_token}"})
    assert resp.status_code == 401


def test_viewer_cannot_revoke_others(refresh_client, admin_token):
    """Viewer cannot access admin session endpoints."""
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role

    config = refresh_client.app.state.config
    create_user(config.db_path, "viewer1", "pass123", Role.viewer)

    viewer_resp = refresh_client.post(
        "/auth/login", json={"username": "viewer1", "password": "pass123"}
    )
    viewer_token = viewer_resp.json()["access_token"]

    # Viewer cannot list admin sessions
    resp = refresh_client.get(
        "/admin/users/admin/sessions",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 403

    # Viewer cannot revoke admin sessions
    resp = refresh_client.post(
        "/admin/users/admin/revoke-sessions",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert resp.status_code == 403


def test_logout_revokes_session(refresh_client):
    """POST /auth/logout revokes the refresh session."""
    # Login
    login_resp = refresh_client.post(
        "/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_resp.status_code == 200

    # Logout
    logout_resp = refresh_client.post("/auth/logout")
    assert logout_resp.status_code == 200

    # Refresh should fail now
    refresh_resp = refresh_client.post("/auth/refresh")
    assert refresh_resp.status_code == 401


def test_metrics_include_session_counters(refresh_client):
    """GET /metrics includes session metrics."""
    # Login to generate some metrics
    refresh_client.post("/auth/login", json={"username": "admin", "password": "admin123"})

    resp = refresh_client.get("/metrics")
    assert resp.status_code == 200
    text = resp.text
    assert "web_admin_sessions_active" in text
    assert "web_admin_sessions_created_total" in text


def test_operator_cannot_access_admin_sessions(refresh_client, admin_token):
    """Operator cannot access admin session endpoints (only admin can)."""
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role

    config = refresh_client.app.state.config
    create_user(config.db_path, "op1", "pass123", Role.operator)

    op_resp = refresh_client.post(
        "/auth/login", json={"username": "op1", "password": "pass123"}
    )
    op_token = op_resp.json()["access_token"]

    # Operator cannot list admin sessions
    resp = refresh_client.get(
        "/admin/users/admin/sessions",
        headers={"Authorization": f"Bearer {op_token}"},
    )
    assert resp.status_code == 403

    # Operator cannot revoke admin sessions
    resp = refresh_client.post(
        "/admin/users/admin/revoke-sessions",
        headers={"Authorization": f"Bearer {op_token}"},
    )
    assert resp.status_code == 403


def test_metrics_all_four_session_counters(refresh_client):
    """Integration: login + refresh produces all 4 web_admin_sessions_* metrics."""
    # Login to create a session
    refresh_client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    # Refresh to generate refresh attempt metric
    refresh_client.post("/auth/refresh")
    # Logout to generate revoked metric
    refresh_client.post("/auth/logout")

    resp = refresh_client.get("/metrics")
    assert resp.status_code == 200
    text = resp.text
    assert "web_admin_sessions_active" in text
    assert "web_admin_sessions_created_total" in text
    assert "web_admin_sessions_revoked_total" in text
    assert "web_admin_refresh_attempts_total" in text
