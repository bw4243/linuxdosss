"""Tests for auth: login, protected routes, role enforcement."""

import os

import pytest
from fastapi.testclient import TestClient

from web_admin.config import WebAdminConfig
from web_admin.app import create_app


@pytest.fixture
def client(tmp_path):
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret-key-with-at-least-32-bytes",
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


def _create_user(client, admin_token, username, password, role):
    """Helper to create a user via direct DB access (no endpoint for this)."""
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role
    config = client.app.state.config
    create_user(config.db_path, username, password, Role(role))


# --- Login tests ---

def test_login_success(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_wrong_password(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401


def test_login_nonexistent_user(client):
    resp = client.post("/auth/login", json={"username": "nobody", "password": "x"})
    assert resp.status_code == 401


# --- /auth/me tests ---

def test_me_authenticated(client, admin_token):
    resp = client.get("/auth/me", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "admin"
    assert data["role"] == "admin"


def test_me_no_token(client):
    resp = client.get("/auth/me")
    assert resp.status_code == 401


def test_me_invalid_token(client):
    resp = client.get("/auth/me", headers={"Authorization": "Bearer invalid.token.here"})
    assert resp.status_code == 401


# --- Logout ---

def test_logout(client, admin_token):
    resp = client.post("/auth/logout", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200


# --- Role enforcement ---

def test_role_enforcement(client, admin_token):
    """Test that require_role dependency works via a test route."""
    from web_admin.auth.dependencies import require_role
    from web_admin.auth.models import Role, User
    from fastapi import Depends

    # Add a test-only route
    @client.app.get("/test-operator-only")
    def operator_route(user: User = Depends(require_role(Role.admin, Role.operator))):
        return {"user": user.username}

    @client.app.get("/test-admin-only")
    def admin_route(user: User = Depends(require_role(Role.admin))):
        return {"user": user.username}

    # Admin can access admin-only
    resp = client.get("/test-admin-only", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200

    # Admin can access operator route
    resp = client.get("/test-operator-only", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200

    # Create a viewer user and test they get 403
    _create_user(client, admin_token, "viewer1", "pass123", "viewer")
    viewer_resp = client.post("/auth/login", json={"username": "viewer1", "password": "pass123"})
    viewer_token = viewer_resp.json()["access_token"]

    resp = client.get("/test-admin-only", headers={"Authorization": f"Bearer {viewer_token}"})
    assert resp.status_code == 403

    resp = client.get("/test-operator-only", headers={"Authorization": f"Bearer {viewer_token}"})
    assert resp.status_code == 403


def test_operator_role_access(client, admin_token):
    """Operator can access operator routes but not admin-only."""
    from web_admin.auth.dependencies import require_role
    from web_admin.auth.models import Role, User
    from fastapi import Depends

    @client.app.get("/test-admin-only-2")
    def admin_route2(user: User = Depends(require_role(Role.admin))):
        return {"user": user.username}

    _create_user(client, admin_token, "op1", "pass123", "operator")
    op_resp = client.post("/auth/login", json={"username": "op1", "password": "pass123"})
    op_token = op_resp.json()["access_token"]

    resp = client.get("/test-admin-only-2", headers={"Authorization": f"Bearer {op_token}"})
    assert resp.status_code == 403


# --- Seed admin ---

def test_seed_admin_created(client):
    """Admin user is seeded on startup."""
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200


def test_seed_admin_fails_in_production_without_credentials(tmp_path, monkeypatch):
    """In non-dev mode, missing admin credentials must raise."""
    monkeypatch.delenv("WEB_ADMIN_ADMIN_USER", raising=False)
    monkeypatch.delenv("WEB_ADMIN_ADMIN_PASSWORD", raising=False)
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="prod-secret-key-32chars-long!!!!",
        dev_mode=False,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
    )
    from web_admin.database import DatabaseInitError
    with pytest.raises((RuntimeError, DatabaseInitError)):
        app = create_app(config)
        with TestClient(app):
            pass
