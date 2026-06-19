"""Tests for /session/status endpoint."""

import json
import os
from unittest.mock import patch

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
def token(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    return resp.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ── /session/status ──────────────────────────────────────────────


def test_status_no_cookies(client, token, tmp_path):
    """When no cookie files exist, logged_in is False."""
    with patch("web_admin.routers.session._BROWSER_COOKIES", tmp_path / "nope.json"), \
         patch("web_admin.routers.session._API_COOKIES", tmp_path / "nope.json"):
        resp = client.get("/session/status", headers=_auth(token))
    assert resp.status_code == 200
    data = resp.json()
    assert data["logged_in"] is False
    assert data["has_cf_clearance"] is False
    assert data["cookie_sources"]["browser"] is False
    assert data["cookie_sources"]["api"] is False


def test_status_valid_api_cookies(client, token, tmp_path):
    """Valid _t + _forum_session in API cookies -> logged_in True."""
    api_file = tmp_path / "cookies.json"
    api_file.write_text(json.dumps({
        "_t": "abc123",
        "_forum_session": "sess456",
        "cf_clearance": "cf_xyz",
    }))
    with patch("web_admin.routers.session._BROWSER_COOKIES", tmp_path / "nope.json"), \
         patch("web_admin.routers.session._API_COOKIES", api_file):
        resp = client.get("/session/status", headers=_auth(token))
    data = resp.json()
    assert data["logged_in"] is True
    assert data["has_cf_clearance"] is True
    assert data["cookie_sources"]["api"] is True
    assert data["cookie_sources"]["browser"] is False


def test_status_valid_browser_cookies_only(client, token, tmp_path):
    """Valid cookies only in browser source."""
    browser_file = tmp_path / "cookies.json"
    browser_file.write_text(json.dumps({
        "_t": "tok",
        "_forum_session": "sess",
    }))
    with patch("web_admin.routers.session._BROWSER_COOKIES", browser_file), \
         patch("web_admin.routers.session._API_COOKIES", tmp_path / "nope.json"):
        resp = client.get("/session/status", headers=_auth(token))
    data = resp.json()
    assert data["logged_in"] is True
    assert data["cookie_sources"]["browser"] is True
    assert data["cookie_sources"]["api"] is False


def test_status_partial_cookies(client, token, tmp_path):
    """Only _t without _forum_session -> not logged in."""
    api_file = tmp_path / "cookies.json"
    api_file.write_text(json.dumps({"_t": "only_t"}))
    with patch("web_admin.routers.session._BROWSER_COOKIES", tmp_path / "nope.json"), \
         patch("web_admin.routers.session._API_COOKIES", api_file):
        resp = client.get("/session/status", headers=_auth(token))
    assert resp.json()["logged_in"] is False


def test_status_malformed_json(client, token, tmp_path):
    """Corrupt cookie file should not crash -- returns not-logged-in."""
    api_file = tmp_path / "cookies.json"
    api_file.write_text("NOT JSON {{{")
    with patch("web_admin.routers.session._BROWSER_COOKIES", tmp_path / "nope.json"), \
         patch("web_admin.routers.session._API_COOKIES", api_file):
        resp = client.get("/session/status", headers=_auth(token))
    assert resp.status_code == 200
    assert resp.json()["logged_in"] is False


def test_status_requires_auth(client):
    """Unauthenticated request -> 401."""
    resp = client.get("/session/status")
    assert resp.status_code == 401
