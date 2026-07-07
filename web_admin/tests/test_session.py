"""Tests for /session/status and /session/verify endpoints."""

import json
import os
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from web_admin.config import WebAdminConfig
from web_admin.app import create_app
from web_admin.auth.models import Role
from web_admin.auth.service import create_user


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


@pytest.fixture
def viewer_token(client):
    create_user(client.app.state.config.db_path, "viewer", "viewer123", Role.viewer)
    resp = client.post("/auth/login", json={"username": "viewer", "password": "viewer123"})
    return resp.json()["access_token"]


@pytest.fixture
def operator_token(client):
    create_user(client.app.state.config.db_path, "operator", "operator123", Role.operator)
    resp = client.post("/auth/login", json={"username": "operator", "password": "operator123"})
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


# ── /session/verify ─────────────────────────────────────────────


def test_verify_success(client, token, tmp_path):
    """Valid cookies + successful API call -> valid True with user info."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "current_user_id": 42,
        "user": {"id": 42, "username": "testuser"},
    }
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {"_t": "tok", "_forum_session": "sess"}
    anti_cf.get.return_value = mock_resp

    with patch("web_admin.routers.session.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is True
    assert data["username"] == "testuser"
    assert data["user_id"] == 42
    anti_cf.get.assert_called_once_with("https://linux.do/session/current.json", timeout=10)


def test_verify_uses_shared_anti_cf_session(client, token):
    """Online verify should delegate CF-compatible requests to AntiCFSession."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "current_user": {"id": 42, "username": "testuser"},
    }
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {
        "_t": "tok",
        "_forum_session": "sess",
        "cf_clearance": "cf",
        "_rt": "rt",
    }
    anti_cf.get.return_value = mock_resp

    with patch("web_admin.routers.session.AntiCFSession", return_value=anti_cf) as session_cls:
        resp = client.get("/session/verify", headers=_auth(token))

    data = resp.json()
    assert data["valid"] is True
    assert data["username"] == "testuser"
    session_cls.assert_called_once()
    anti_cf.get.assert_called_once_with("https://linux.do/session/current.json", timeout=10)


def test_verify_expired_cookies(client, token):
    """API returns 401 -> valid False, message mentions expiry."""
    mock_resp = MagicMock()
    mock_resp.status_code = 401
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {"_t": "tok", "_forum_session": "sess"}
    anti_cf.get.return_value = mock_resp

    with patch("web_admin.routers.session.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert "过期" in data["message"]


def test_verify_no_local_cookies(client, token):
    """No cookie file on disk -> valid False, message about missing cookies."""
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {}
    anti_cf.sync_cookies_from_cdp.return_value = False

    with patch("web_admin.routers.session.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert "无有效 cookie" in data["message"]


def test_verify_syncs_from_open_browser_when_local_cookies_are_missing(client, token):
    """Missing API cookies should be imported from an open debugging browser before verify."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "current_user_id": 42,
        "user": {"id": 42, "username": "testuser"},
    }
    anti_cf = MagicMock()
    anti_cf.load_cookies.side_effect = [
        {},
        {"_t": "tok", "_forum_session": "sess"},
    ]
    anti_cf.sync_cookies_from_cdp.return_value = True
    anti_cf.get.return_value = mock_resp

    with patch("web_admin.routers.session.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))

    data = resp.json()
    assert data["valid"] is True
    assert data["username"] == "testuser"
    anti_cf.sync_cookies_from_cdp.assert_called_once()


def test_verify_network_error(client, token):
    """httpx.RequestError during verification -> valid False with error detail."""
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {"_t": "tok", "_forum_session": "sess"}
    anti_cf.get.side_effect = httpx.ConnectError("timeout")

    with patch("web_admin.routers.session.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert "timeout" in data["message"]


def test_verify_malformed_json_response(client, token):
    """API returns HTTP 200 with non-JSON body -> valid False, no crash."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.side_effect = json.JSONDecodeError("bad json", "", 0)
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {"_t": "tok", "_forum_session": "sess"}
    anti_cf.get.return_value = mock_resp

    with patch("web_admin.routers.session.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False


# ── /session/refresh ─────────────────────────────────────────────


def test_refresh_success(client, token):
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = ""
    mock_result.stderr = ""

    with patch("web_admin.routers.session.subprocess.run", return_value=mock_result) as mock_run:
        resp = client.post("/session/refresh", headers=_auth(token))
    data = resp.json()
    assert data["success"] is True
    assert data["browser_opened"] is False
    mock_run.assert_called_once()
    cmd = mock_run.call_args[0][0]
    assert cmd[0] == "python3"
    assert "--once" in cmd
    assert "--open-browser-on-failure" in cmd
    assert "--manual-timeout" in cmd
    assert "45" in cmd
    assert mock_run.call_args.kwargs["timeout"] == 75


def test_refresh_requires_operator_role(client, viewer_token):
    with patch("web_admin.routers.session.subprocess.run") as mock_run:
        resp = client.post("/session/refresh", headers=_auth(viewer_token))

    assert resp.status_code == 403
    mock_run.assert_not_called()


def test_refresh_allows_operator_role(client, operator_token):
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = ""
    mock_result.stderr = ""

    with patch("web_admin.routers.session.subprocess.run", return_value=mock_result):
        resp = client.post("/session/refresh", headers=_auth(operator_token))

    assert resp.status_code == 200
    assert resp.json()["success"] is True


def test_refresh_opens_browser_when_manual_login_is_needed(client, token):
    mock_result = MagicMock()
    mock_result.returncode = 2
    mock_result.stdout = "浏览器已打开，请完成登录后再次刷新"
    mock_result.stderr = ""

    with patch("web_admin.routers.session.subprocess.run", return_value=mock_result):
        resp = client.post("/session/refresh", headers=_auth(token))

    data = resp.json()
    assert data["success"] is False
    assert data["browser_opened"] is True
    assert "浏览器已打开" in data["message"]


def test_refresh_failure(client, token):
    mock_result = MagicMock()
    mock_result.returncode = 1
    mock_result.stderr = "cookie file not found"

    with patch("web_admin.routers.session.subprocess.run", return_value=mock_result):
        resp = client.post("/session/refresh", headers=_auth(token))
    data = resp.json()
    assert data["success"] is False
    assert "cookie file not found" in data["message"]


def test_refresh_timeout(client, token):
    import subprocess
    with patch("web_admin.routers.session.subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="x", timeout=60)):
        resp = client.post("/session/refresh", headers=_auth(token))
    data = resp.json()
    assert data["success"] is False
    assert "超时" in data["message"]
