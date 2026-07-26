"""Tests for /session/status and /session/verify endpoints."""

import asyncio
import json
import os
import threading
import time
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
        secret_key="test-secret-key-that-is-at-least-32-bytes",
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
         patch("web_admin.routers.session._API_COOKIES", tmp_path / "nope.json"), \
         patch("web_admin.routers.session._WORKER_PROFILE", tmp_path / "no-profile"), \
         patch("web_admin.routers.session._WORKER_SOCKET", tmp_path / "no.sock"):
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
         patch("web_admin.routers.session._API_COOKIES", api_file), \
         patch("web_admin.routers.session._WORKER_PROFILE", tmp_path / "no-profile"), \
         patch("web_admin.routers.session._WORKER_SOCKET", tmp_path / "no.sock"):
        resp = client.get("/session/status", headers=_auth(token))
    assert resp.json()["logged_in"] is False


def test_status_malformed_json(client, token, tmp_path):
    """Corrupt cookie file should not crash -- returns not-logged-in."""
    api_file = tmp_path / "cookies.json"
    api_file.write_text("NOT JSON {{{")
    with patch("web_admin.routers.session._BROWSER_COOKIES", tmp_path / "nope.json"), \
         patch("web_admin.routers.session._API_COOKIES", api_file), \
         patch("web_admin.routers.session._WORKER_PROFILE", tmp_path / "no-profile"), \
         patch("web_admin.routers.session._WORKER_SOCKET", tmp_path / "no.sock"):
        resp = client.get("/session/status", headers=_auth(token))
    assert resp.status_code == 200
    assert resp.json()["logged_in"] is False


def test_status_requires_auth(client):
    """Unauthenticated request -> 401."""
    resp = client.get("/session/status")
    assert resp.status_code == 401


# ── /session/verify ─────────────────────────────────────────────


def test_verify_success(client, token, tmp_path):
    """Worker-first probe OK -> valid True."""
    from web_admin.services.session_health import OnlineHealth

    worker_ok = OnlineHealth(
        cf_ready=True,
        forum_auth_ready=True,
        category="ok",
        detail="在线会话有效（经 Browser Worker 探针）",
        username="testuser",
        user_id=42,
    )
    with patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        return_value=worker_ok,
    ):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is True
    assert data["username"] == "testuser"
    assert data["user_id"] == 42
    assert data.get("category") == "ok"


def test_verify_uses_app_configured_worker_paths(tmp_path):
    """Session API must not fall back to an import-time/default Worker path."""
    from web_admin.services.session_health import OnlineHealth

    socket = tmp_path / "run" / "worker.sock"
    profile = tmp_path / "profile"
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret-key-that-is-at-least-32-bytes",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
        browser_worker_socket_path=str(socket),
        browser_worker_profile_path=str(profile),
    )

    def probe_from_config(self, **_kwargs):
        assert self.worker_socket_path == socket
        assert self.worker_profile_path == profile
        return OnlineHealth(
            cf_ready=True,
            forum_auth_ready=True,
            category="ok",
            detail="worker configured",
        )

    app = create_app(config)
    with TestClient(app) as configured_client, patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        new=probe_from_config,
    ):
        login = configured_client.post(
            "/auth/login", json={"username": "admin", "password": "admin123"}
        )
        response = configured_client.get(
            "/session/verify",
            headers=_auth(login.json()["access_token"]),
        )

    assert response.status_code == 200
    assert response.json()["valid"] is True


def test_health_marks_stale_worker_socket_unavailable(tmp_path):
    """A stale inode is not reported as a healthy Worker after RPC failure."""
    from web_admin.services.session_health import OnlineHealth, SessionHealthService

    socket = tmp_path / "worker.sock"
    socket.write_text("")
    service = SessionHealthService(
        api_cookie_path=tmp_path / "api-cookies.json",
        browser_cookie_path=tmp_path / "browser-cookies.json",
        worker_socket_path=socket,
        worker_profile_path=tmp_path / "profile",
    )
    unavailable = OnlineHealth(
        cf_ready=False,
        forum_auth_ready=False,
        category="worker_unavailable",
        detail="connection refused",
    )

    with patch.object(service, "_probe_online_via_worker", return_value=unavailable):
        health = service.build(include_online=True)

    assert health.online.category == "worker_unavailable"
    assert health.worker.socket_ok is False
    assert health.worker.detail == "connection refused"


@pytest.mark.asyncio
async def test_worker_probe_nested_loop_timeout_returns_without_waiting_for_worker(tmp_path, monkeypatch):
    """The active-loop bridge must honor its deadline rather than join its thread."""
    from browser_worker.models import FailureCategory, WorkerError, WorkerResponse
    from web_admin.services import session_health

    socket = tmp_path / "worker.sock"
    socket.write_text("")
    service = session_health.SessionHealthService(
        api_cookie_path=tmp_path / "api-cookies.json",
        browser_cookie_path=tmp_path / "browser-cookies.json",
        worker_socket_path=socket,
        worker_profile_path=tmp_path / "profile",
    )

    client_started = threading.Event()

    class SlowClient:
        async def call(self, request):
            client_started.set()
            await asyncio.sleep(0.2)
            return WorkerResponse(
                id=request.id,
                ok=False,
                error=WorkerError(FailureCategory.WORKER_UNAVAILABLE, "slow"),
            )

    monkeypatch.setattr(session_health, "WORKER_HEALTH_PROBE_TIMEOUT_SECONDS", 0.01)
    started = time.monotonic()
    with patch("browser_worker.client.BrowserWorkerClient", return_value=SlowClient()):
        result = service._probe_online_via_worker()
        assert await asyncio.to_thread(client_started.wait, 0.1)
    elapsed = time.monotonic() - started

    assert result is not None
    assert result.category == "worker_unavailable"
    assert result.detail == "Worker 探针超时"
    assert elapsed < 0.15


# ── worker probe_auth wiring (R1, task 07-26-watch) ─────────────


def _worker_probe_setup(tmp_path, probe_auth_handler, current_json_data=None):
    """Build a SessionHealthService plus a scripted fake worker client."""
    from browser_worker.models import WorkerResponse
    from web_admin.services.session_health import SessionHealthService

    socket = tmp_path / "worker.sock"
    socket.write_text("")
    service = SessionHealthService(
        api_cookie_path=tmp_path / "api-cookies.json",
        browser_cookie_path=tmp_path / "browser-cookies.json",
        worker_socket_path=socket,
        worker_profile_path=tmp_path / "profile",
    )

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def call(self, request):
            url = str(request.payload.get("url", ""))
            self.calls.append((request.method, url))
            if request.method == "fetch_source":
                return WorkerResponse(id=request.id, ok=True, result={"topics": []})
            if request.method == "fetch_json" and "notifications" in url:
                return WorkerResponse(
                    id=request.id, ok=True, result={"data": {"notifications": []}}
                )
            if request.method == "fetch_json" and "session/current" in url:
                return WorkerResponse(
                    id=request.id, ok=True, result={"data": current_json_data or {}}
                )
            if request.method == "probe_auth":
                return probe_auth_handler(request)
            raise AssertionError(f"unexpected worker call: {request.method} {url}")

    return service, FakeClient()


def test_worker_probe_auth_logged_out_is_auth_expired(tmp_path):
    """Ghost login: notifications 2xx but no current_user -> auth_expired."""
    from browser_worker.models import WorkerResponse

    service, fake_client = _worker_probe_setup(
        tmp_path,
        lambda request: WorkerResponse(
            id=request.id,
            ok=True,
            result={"logged_in": False, "user_id": None, "username": None},
        ),
    )
    with patch("browser_worker.client.BrowserWorkerClient", return_value=fake_client):
        result = service._probe_online_via_worker()

    assert result is not None
    assert result.category == "auth_expired"
    assert result.forum_auth_ready is False
    assert result.cf_ready is True
    assert "current_user" in result.detail


def test_worker_probe_auth_logged_in_returns_ok_with_profile(tmp_path):
    from browser_worker.models import WorkerResponse

    service, fake_client = _worker_probe_setup(
        tmp_path,
        lambda request: WorkerResponse(
            id=request.id,
            ok=True,
            result={"logged_in": True, "user_id": 42, "username": "tester"},
        ),
    )
    with patch("browser_worker.client.BrowserWorkerClient", return_value=fake_client):
        result = service._probe_online_via_worker()

    assert result is not None
    assert result.category == "ok"
    assert result.forum_auth_ready is True
    assert result.username == "tester"
    assert result.user_id == 42
    # Profile came from probe_auth; no separate current.json fetch happened.
    assert ("fetch_json", "https://linux.do/session/current.json") not in fake_client.calls


def test_worker_probe_auth_classified_error_is_not_a_logout(tmp_path):
    """CF/network classifications from probe_auth keep their own category."""
    from browser_worker.models import FailureCategory, WorkerError, WorkerResponse

    service, fake_client = _worker_probe_setup(
        tmp_path,
        lambda request: WorkerResponse(
            id=request.id,
            ok=False,
            error=WorkerError(FailureCategory.CHALLENGE_REQUIRED, "cf challenge"),
        ),
    )
    with patch("browser_worker.client.BrowserWorkerClient", return_value=fake_client):
        result = service._probe_online_via_worker()

    assert result is not None
    assert result.category == "challenge_required"
    assert result.forum_auth_ready is False
    assert "probe_auth" in result.detail


def test_worker_probe_auth_unsupported_worker_skips_verification(tmp_path):
    """Old worker without probe_auth: graceful skip keeps pre-R1 behavior so
    web_admin and worker deploy order does not matter."""
    from browser_worker.models import FailureCategory, WorkerError, WorkerResponse

    service, fake_client = _worker_probe_setup(
        tmp_path,
        lambda request: WorkerResponse(
            id=request.id,
            ok=False,
            error=WorkerError(
                FailureCategory.INVALID_REQUEST, "unsupported worker method: probe_auth"
            ),
        ),
        current_json_data={"current_user": {"id": 7, "username": "olduser"}},
    )
    with patch("browser_worker.client.BrowserWorkerClient", return_value=fake_client):
        result = service._probe_online_via_worker()

    assert result is not None
    assert result.category == "ok"
    assert result.forum_auth_ready is True
    assert result.username == "olduser"


def test_verify_api_fallback_when_worker_unavailable(client, token):
    """When worker probe is None, fall back to AntiCFSession API path."""
    notif_resp = MagicMock()
    notif_resp.status_code = 200
    notif_resp.json.return_value = {"notifications": []}
    profile_resp = MagicMock()
    profile_resp.status_code = 200
    profile_resp.json.return_value = {
        "current_user": {"id": 42, "username": "testuser"},
    }
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {
        "_t": "tok",
        "_forum_session": "sess",
        "cf_clearance": "cf",
        "_rt": "rt",
    }
    anti_cf.get.side_effect = [notif_resp, profile_resp]

    with patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        return_value=None,
    ), patch("web_admin.services.session_health.AntiCFSession", return_value=anti_cf) as session_cls:
        resp = client.get("/session/verify", headers=_auth(token))

    data = resp.json()
    assert data["valid"] is True
    assert data["username"] == "testuser"
    session_cls.assert_called_once()
    assert anti_cf.get.call_args_list[0].args[0] == (
        "https://linux.do/notifications.json?limit=1"
    )


def test_verify_expired_cookies(client, token):
    """notifications.json not_logged_in -> valid False, message mentions re-login."""
    mock_resp = MagicMock()
    mock_resp.status_code = 403
    mock_resp.json.return_value = {
        "error_type": "not_logged_in",
        "errors": ["You need to be logged in to do that."],
    }
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {"_t": "tok", "_forum_session": "sess"}
    anti_cf.get.return_value = mock_resp

    with patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        return_value=None,
    ), patch("web_admin.services.session_health.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert "过期" in data["message"] or "重新登录" in data["message"]
    anti_cf.get.assert_called_once_with(
        "https://linux.do/notifications.json?limit=1", timeout=10
    )


def test_verify_does_not_treat_session_current_404_as_expiry(client, token):
    """Inconclusive current.json lookups (non-2xx / non-JSON) never mark expiry.

    Contract updated by task 07-26-watch (ghost-login incident): the old
    contract here was "missing current.json is never expiry", which also
    covered the case of an explicit anonymous 200 response and thereby
    codified the ghost login. The flipped contract is split in two:
    * 200 JSON dict WITHOUT current_user  -> auth_expired (see
      test_verify_marks_anonymous_current_json_as_expired below);
    * network error / non-2xx / non-JSON  -> inconclusive, NOT expiry
      (this test), so transient failures cannot cause false re-login alerts.
    """
    notif_resp = MagicMock()
    notif_resp.status_code = 200
    notif_resp.json.return_value = {"notifications": []}
    current_resp = MagicMock()
    current_resp.status_code = 404
    current_resp.json.side_effect = json.JSONDecodeError("empty", "", 0)
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {"_t": "tok", "_forum_session": "sess"}
    anti_cf.get.side_effect = [notif_resp, current_resp]

    with patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        return_value=None,
    ), patch("web_admin.services.session_health.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is True
    assert data.get("username") in (None, "")


def test_verify_marks_anonymous_current_json_as_expired(client, token):
    """R1 flipped contract (task 07-26-watch): an explicit 200 JSON dict from
    session/current.json without a current_user is the ghost-login signature
    — server-side logout while local cookies still exist — and must be
    reported as auth_expired instead of a valid session."""
    notif_resp = MagicMock()
    notif_resp.status_code = 200
    notif_resp.json.return_value = {"notifications": []}
    current_resp = MagicMock()
    current_resp.status_code = 200
    current_resp.json.return_value = {"some": "anonymous-shape"}
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {"_t": "tok", "_forum_session": "sess"}
    anti_cf.get.side_effect = [notif_resp, current_resp]

    with patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        return_value=None,
    ), patch("web_admin.services.session_health.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert data.get("category") == "auth_expired"


def test_verify_no_local_cookies(client, token):
    """No cookie file on disk -> valid False, message about missing cookies."""
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {}
    anti_cf.sync_cookies_from_cdp.return_value = False

    with patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        return_value=None,
    ), patch("web_admin.services.session_health.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert "无有效 cookie" in data["message"]


def test_verify_syncs_from_open_browser_when_local_cookies_are_missing(client, token):
    """Missing API cookies should be imported from an open debugging browser before verify."""
    notif_resp = MagicMock()
    notif_resp.status_code = 200
    notif_resp.json.return_value = {"notifications": []}
    profile_resp = MagicMock()
    profile_resp.status_code = 200
    profile_resp.json.return_value = {
        "current_user_id": 42,
        "user": {"id": 42, "username": "testuser"},
    }
    anti_cf = MagicMock()
    anti_cf.load_cookies.side_effect = [
        {},
        {"_t": "tok", "_forum_session": "sess"},
    ]
    anti_cf.sync_cookies_from_cdp.return_value = True
    anti_cf.get.side_effect = [notif_resp, profile_resp]

    with patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        return_value=None,
    ), patch("web_admin.services.session_health.AntiCFSession", return_value=anti_cf):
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

    with patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        return_value=None,
    ), patch("web_admin.services.session_health.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False
    assert "timeout" in data["message"]


def test_verify_malformed_json_response(client, token):
    """Login probe returns HTTP 200 with non-JSON body -> valid False, no crash."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.side_effect = json.JSONDecodeError("bad json", "", 0)
    anti_cf = MagicMock()
    anti_cf.load_cookies.return_value = {"_t": "tok", "_forum_session": "sess"}
    anti_cf.get.return_value = mock_resp

    with patch(
        "web_admin.services.session_health.SessionHealthService._probe_online_via_worker",
        return_value=None,
    ), patch("web_admin.services.session_health.AntiCFSession", return_value=anti_cf):
        resp = client.get("/session/verify", headers=_auth(token))
    data = resp.json()
    assert data["valid"] is False


# ── /session/refresh ─────────────────────────────────────────────


def test_refresh_success(client, token):
    from web_admin.services.session_sync import SyncResult

    sync_result = SyncResult(
        success=True,
        source="worker",
        cookie_names=["_t", "_forum_session", "cf_clearance"],
        has_auth=True,
        has_cf=True,
        message="ok",
        online_valid=True,
    )
    with patch("web_admin.routers.session.sync_cookies", return_value=sync_result) as mock_sync:
        resp = client.post("/session/refresh", headers=_auth(token))
    data = resp.json()
    assert data["success"] is True
    assert data["source"] == "worker"
    assert data["online_valid"] is True
    mock_sync.assert_called_once()


def test_refresh_requires_operator_role(client, viewer_token):
    with patch("web_admin.routers.session.sync_cookies") as mock_sync:
        resp = client.post("/session/refresh", headers=_auth(viewer_token))

    assert resp.status_code == 403
    mock_sync.assert_not_called()


def test_refresh_allows_operator_role(client, operator_token):
    from web_admin.services.session_sync import SyncResult

    sync_result = SyncResult(success=True, source="cdp", message="ok", online_valid=True, has_auth=True, has_cf=True)
    with patch("web_admin.routers.session.sync_cookies", return_value=sync_result):
        resp = client.post("/session/refresh", headers=_auth(operator_token))

    assert resp.status_code == 200
    assert resp.json()["success"] is True


def test_refresh_opens_browser_when_manual_login_is_needed(client, token):
    from web_admin.services.session_sync import SyncResult

    sync_result = SyncResult(
        success=False,
        source="legacy",
        message="浏览器已打开，请完成登录后再次刷新",
        online_valid=False,
    )
    with patch("web_admin.routers.session.sync_cookies", return_value=sync_result):
        resp = client.post("/session/refresh", headers=_auth(token))

    data = resp.json()
    assert data["success"] is False
    assert data["browser_opened"] is True
    assert "浏览器已打开" in data["message"]


def test_refresh_failure(client, token):
    from web_admin.services.session_sync import SyncResult

    sync_result = SyncResult(
        success=False,
        source="none",
        message="cookie file not found",
        online_valid=False,
    )
    with patch("web_admin.routers.session.sync_cookies", return_value=sync_result):
        resp = client.post("/session/refresh", headers=_auth(token))
    data = resp.json()
    assert data["success"] is False
    assert "cookie file not found" in data["message"]


def test_refresh_timeout(client, token):
    from web_admin.services.session_sync import SyncResult

    sync_result = SyncResult(success=False, source="legacy", message="刷新超时")
    with patch("web_admin.routers.session.sync_cookies", return_value=sync_result):
        resp = client.post("/session/refresh", headers=_auth(token))
    data = resp.json()
    assert data["success"] is False
    assert "超时" in data["message"]


def test_health_endpoint_returns_local_online_worker(client, token):
    online = MagicMock()
    online.cf_ready = True
    online.forum_auth_ready = False
    online.category = "auth_expired"
    online.detail = "cookie 已过期，请重新登录"
    online.username = None
    online.user_id = None
    online.checked_at = "2026-07-13T00:00:00+00:00"
    online_dict = {
        "cf_ready": True,
        "forum_auth_ready": False,
        "category": "auth_expired",
        "detail": "cookie 已过期，请重新登录",
        "username": None,
        "user_id": None,
        "checked_at": "2026-07-13T00:00:00+00:00",
    }
    local_dict = {
        "has_auth_cookies": True,
        "has_cf_clearance": True,
        "sources": {"api": True, "browser_file": False, "worker_profile": False},
        "api_cookie_mtime": None,
        "cookie_names": ["_t", "_forum_session", "cf_clearance"],
    }
    worker_dict = {
        "socket_ok": True,
        "profile_has_cf": True,
        "profile_has_auth": False,
        "profile_cookie_names": ["cf_clearance"],
        "detail": "",
    }
    health = MagicMock()
    health.to_dict.return_value = {
        "local": local_dict,
        "online": online_dict,
        "worker": worker_dict,
        "checked_at": "2026-07-13T00:00:00+00:00",
    }
    with patch("web_admin.routers.session._health_service") as hs:
        hs.return_value.build.return_value = health
        resp = client.get("/session/health", headers=_auth(token))
    assert resp.status_code == 200
    data = resp.json()
    assert data["online"]["category"] == "auth_expired"
    assert data["local"]["has_auth_cookies"] is True
    assert data["worker"]["socket_ok"] is True
