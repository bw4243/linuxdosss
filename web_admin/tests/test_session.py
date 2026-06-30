"""Tests for /session/status and /session/verify endpoints."""

import json
import os
from unittest.mock import MagicMock, patch

import httpx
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


# ── /session/verify ─────────────────────────────────────────────


def test_verify_success(client, token, tmp_path):
    """Valid cookies + successful API call -> valid True with user info."""
    api_file = tmp_path / "cookies.json"
    api_file.write_text(json.dumps({"_t": "tok", "_forum_session": "sess"}))

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "current_user_id": 42,
        "user": {"id": 42, "username": "testuser"},
    }

    with patch("web_admin.routers.session._API_COOKIES", api_file), \
         patch("web_admin.routers.session._get_curl_cffi_requests", return_value=None), \
         patch("httpx.get", return_value=mock_resp):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is True
    assert data["username"] == "testuser"
    assert data["user_id"] == 42


def test_verify_prefers_curl_cffi_impersonation(client, token, tmp_path):
    """Online verify should use curl_cffi browser impersonation when available."""
    api_file = tmp_path / "cookies.json"
    api_file.write_text(json.dumps({
        "_t": "tok",
        "_forum_session": "sess",
        "cf_clearance": "cf",
        "_rt": "rt",
    }))

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "current_user": {"id": 42, "username": "testuser"},
    }
    curl_requests = MagicMock()
    curl_requests.get.return_value = mock_resp

    with patch("web_admin.routers.session._API_COOKIES", api_file), \
         patch("web_admin.routers.session._get_curl_cffi_requests", return_value=curl_requests), \
         patch("httpx.get") as httpx_get:
        resp = client.get("/session/verify", headers=_auth(token))

    data = resp.json()
    assert data["valid"] is True
    assert data["username"] == "testuser"
    assert curl_requests.get.call_args.kwargs["impersonate"] == "chrome120"
    assert curl_requests.get.call_args.kwargs["cookies"]["_rt"] == "rt"
    httpx_get.assert_not_called()


def test_verify_expired_cookies(client, token, tmp_path):
    """API returns 401 -> valid False, message mentions expiry."""
    api_file = tmp_path / "cookies.json"
    api_file.write_text(json.dumps({"_t": "tok", "_forum_session": "sess"}))

    mock_resp = MagicMock()
    mock_resp.status_code = 401

    with patch("web_admin.routers.session._API_COOKIES", api_file), \
         patch("web_admin.routers.session._get_curl_cffi_requests", return_value=None), \
         patch("httpx.get", return_value=mock_resp):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert "过期" in data["message"]


def test_verify_no_local_cookies(client, token, tmp_path):
    """No cookie file on disk -> valid False, message about missing cookies."""
    with patch("web_admin.routers.session._API_COOKIES", tmp_path / "nope.json"), \
         patch("web_admin.routers.session._sync_api_cookies_from_cdp", return_value=False):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert "无有效 cookie" in data["message"]


def test_verify_syncs_from_open_browser_when_local_cookies_are_missing(client, token, tmp_path):
    """Missing API cookies should be imported from an open debugging browser before verify."""
    api_file = tmp_path / "cookies.json"

    def fake_sync() -> bool:
        api_file.write_text(json.dumps({"_t": "tok", "_forum_session": "sess"}))
        return True

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "current_user_id": 42,
        "user": {"id": 42, "username": "testuser"},
    }

    with patch("web_admin.routers.session._API_COOKIES", api_file), \
         patch("web_admin.routers.session._sync_api_cookies_from_cdp", side_effect=fake_sync), \
         patch("web_admin.routers.session._get_curl_cffi_requests", return_value=None), \
         patch("httpx.get", return_value=mock_resp):
        resp = client.get("/session/verify", headers=_auth(token))

    data = resp.json()
    assert data["valid"] is True
    assert data["username"] == "testuser"


def test_verify_network_error(client, token, tmp_path):
    """httpx.RequestError during verification -> valid False with error detail."""
    api_file = tmp_path / "cookies.json"
    api_file.write_text(json.dumps({"_t": "tok", "_forum_session": "sess"}))

    with patch("web_admin.routers.session._API_COOKIES", api_file), \
         patch("web_admin.routers.session._get_curl_cffi_requests", return_value=None), \
         patch("httpx.get", side_effect=httpx.ConnectError("timeout")):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert "timeout" in data["message"]


def test_verify_malformed_json_response(client, token, tmp_path):
    """API returns HTTP 200 with non-JSON body -> valid False, no crash."""
    api_file = tmp_path / "cookies.json"
    api_file.write_text(json.dumps({"_t": "tok", "_forum_session": "sess"}))

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.side_effect = json.JSONDecodeError("bad json", "", 0)

    with patch("web_admin.routers.session._API_COOKIES", api_file), \
         patch("web_admin.routers.session._get_curl_cffi_requests", return_value=None), \
         patch("httpx.get", return_value=mock_resp):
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
