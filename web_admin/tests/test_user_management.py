"""Tests for user management: admin CRUD + self password change."""

import os

import pytest
from fastapi.testclient import TestClient

from web_admin.config import WebAdminConfig
from web_admin.app import create_app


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
def prod_client(tmp_path):
    """Client with dev_mode=False for password strength tests."""
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret-prod",
        dev_mode=False,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
    )
    os.environ["WEB_ADMIN_ADMIN_USER"] = "admin"
    os.environ["WEB_ADMIN_ADMIN_PASSWORD"] = "adminpass123"
    app = create_app(config)
    with TestClient(app) as c:
        yield c
    os.environ.pop("WEB_ADMIN_ADMIN_USER", None)
    os.environ.pop("WEB_ADMIN_ADMIN_PASSWORD", None)


@pytest.fixture
def admin_token(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    return resp.json()["access_token"]


@pytest.fixture
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


def _login(client, username, password):
    resp = client.post("/auth/login", json={"username": username, "password": password})
    return resp.json()["access_token"]


# --- List users ---

def test_list_users(client, admin_headers):
    resp = client.get("/admin/users", headers=admin_headers)
    assert resp.status_code == 200
    users = resp.json()
    assert len(users) >= 1
    assert users[0]["username"] == "admin"
    assert "password_hash" not in users[0]


# --- Create user ---

def test_create_user(client, admin_headers):
    resp = client.post("/admin/users", headers=admin_headers, json={
        "username": "newuser", "password": "pass123", "role": "operator"
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["username"] == "newuser"
    assert data["role"] == "operator"
    assert data["is_active"] is True


def test_create_user_duplicate(client, admin_headers):
    client.post("/admin/users", headers=admin_headers, json={
        "username": "dup", "password": "pass123", "role": "viewer"
    })
    resp = client.post("/admin/users", headers=admin_headers, json={
        "username": "dup", "password": "pass123", "role": "viewer"
    })
    assert resp.status_code == 409


# --- Update role ---

def test_update_role(client, admin_headers):
    client.post("/admin/users", headers=admin_headers, json={
        "username": "roleuser", "password": "pass123", "role": "viewer"
    })
    resp = client.put("/admin/users/roleuser/role", headers=admin_headers, json={"role": "operator"})
    assert resp.status_code == 200
    assert resp.json()["role"] == "operator"


def test_update_role_not_found(client, admin_headers):
    resp = client.put("/admin/users/ghost/role", headers=admin_headers, json={"role": "admin"})
    assert resp.status_code == 404


# --- Reset password (admin) ---

def test_admin_reset_password(client, admin_headers):
    client.post("/admin/users", headers=admin_headers, json={
        "username": "pwuser", "password": "oldpass", "role": "viewer"
    })
    resp = client.put("/admin/users/pwuser/password", headers=admin_headers, json={"password": "newpass"})
    assert resp.status_code == 200
    # Verify new password works
    login_resp = client.post("/auth/login", json={"username": "pwuser", "password": "newpass"})
    assert login_resp.status_code == 200


# --- Deactivate user ---

def test_deactivate_user(client, admin_headers):
    client.post("/admin/users", headers=admin_headers, json={
        "username": "deactuser", "password": "pass123", "role": "viewer"
    })
    resp = client.delete("/admin/users/deactuser", headers=admin_headers)
    assert resp.status_code == 200
    # Verify cannot login
    login_resp = client.post("/auth/login", json={"username": "deactuser", "password": "pass123"})
    assert login_resp.status_code == 401


def test_cannot_deactivate_self(client, admin_headers):
    resp = client.delete("/admin/users/admin", headers=admin_headers)
    assert resp.status_code == 409


# --- Self password change ---

def test_self_password_change(client, admin_headers):
    client.post("/admin/users", headers=admin_headers, json={
        "username": "selfpw", "password": "oldpass", "role": "viewer"
    })
    token = _login(client, "selfpw", "oldpass")
    resp = client.put("/auth/password", headers={"Authorization": f"Bearer {token}"}, json={
        "old_password": "oldpass", "new_password": "newpass"
    })
    assert resp.status_code == 200
    # Verify new password works
    login_resp = client.post("/auth/login", json={"username": "selfpw", "password": "newpass"})
    assert login_resp.status_code == 200


def test_self_password_change_wrong_old(client, admin_headers):
    client.post("/admin/users", headers=admin_headers, json={
        "username": "selfpw2", "password": "oldpass", "role": "viewer"
    })
    token = _login(client, "selfpw2", "oldpass")
    resp = client.put("/auth/password", headers={"Authorization": f"Bearer {token}"}, json={
        "old_password": "wrong", "new_password": "newpass"
    })
    assert resp.status_code == 401


# --- Password strength validation (production mode) ---

def test_password_strength_create(prod_client):
    token = _login(prod_client, "admin", "adminpass123")
    headers = {"Authorization": f"Bearer {token}"}
    resp = prod_client.post("/admin/users", headers=headers, json={
        "username": "weakpw", "password": "short", "role": "viewer"
    })
    assert resp.status_code == 422


def test_password_strength_self_change(prod_client):
    token = _login(prod_client, "admin", "adminpass123")
    resp = prod_client.put("/auth/password", headers={"Authorization": f"Bearer {token}"}, json={
        "old_password": "adminpass123", "new_password": "short"
    })
    assert resp.status_code == 422


def test_password_strength_admin_reset(prod_client):
    token = _login(prod_client, "admin", "adminpass123")
    headers = {"Authorization": f"Bearer {token}"}
    prod_client.post("/admin/users", headers=headers, json={
        "username": "target", "password": "longpassword", "role": "viewer"
    })
    resp = prod_client.put("/admin/users/target/password", headers=headers, json={"password": "short"})
    assert resp.status_code == 422


# --- RBAC enforcement ---

def test_non_admin_cannot_list_users(client, admin_headers):
    client.post("/admin/users", headers=admin_headers, json={
        "username": "viewer1", "password": "pass123", "role": "viewer"
    })
    token = _login(client, "viewer1", "pass123")
    resp = client.get("/admin/users", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


def test_non_admin_cannot_create_user(client, admin_headers):
    client.post("/admin/users", headers=admin_headers, json={
        "username": "op1", "password": "pass123", "role": "operator"
    })
    token = _login(client, "op1", "pass123")
    resp = client.post("/admin/users", headers={"Authorization": f"Bearer {token}"}, json={
        "username": "hacker", "password": "pass123", "role": "admin"
    })
    assert resp.status_code == 403


def test_non_admin_cannot_deactivate(client, admin_headers):
    client.post("/admin/users", headers=admin_headers, json={
        "username": "op2", "password": "pass123", "role": "operator"
    })
    token = _login(client, "op2", "pass123")
    resp = client.delete("/admin/users/admin", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403
