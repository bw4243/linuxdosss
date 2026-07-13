from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from ai_comment_core import anti_cf_session
from ai_comment_core.anti_cf_session import AntiCFSession, choose_impersonate


def test_choose_impersonate_prefers_env(monkeypatch) -> None:
    monkeypatch.setenv("CURL_IMPERSONATE", "chrome116")

    assert choose_impersonate("Mozilla/5.0 Chrome/148.0.0.0") == "chrome116"


def test_choose_impersonate_caps_to_supported_chrome_version(monkeypatch) -> None:
    monkeypatch.delenv("CURL_IMPERSONATE", raising=False)

    assert choose_impersonate("Mozilla/5.0 Chrome/148.0.0.0") == "chrome146"


def test_choose_impersonate_falls_back_when_ua_missing(monkeypatch) -> None:
    monkeypatch.delenv("CURL_IMPERSONATE", raising=False)

    assert choose_impersonate("") == "chrome120"


def test_load_cookies_returns_flat_cookie_dict(tmp_path: Path) -> None:
    cookie_path = tmp_path / "cookies.json"
    cookie_path.write_text(json.dumps({"_t": "tok", "_forum_session": "sess"}))

    session = AntiCFSession(cookie_path)

    assert session.load_cookies() == {"_t": "tok", "_forum_session": "sess"}
    assert session.has_auth_cookies() is True


def test_sync_cookies_from_cdp_writes_complete_linuxdo_cookie_set(
    monkeypatch, tmp_path: Path
) -> None:
    cookie_path = tmp_path / "cookies.json"
    monkeypatch.setattr(
        anti_cf_session,
        "load_cookies_from_cdp",
        lambda _endpoint, domain="linux.do": {
            "_t": "tok",
            "_forum_session": "sess",
            "cf_clearance": "cf",
            "_rt": "rt",
        },
    )
    session = AntiCFSession(cookie_path, cdp_endpoint="http://127.0.0.1:9222")

    assert session.sync_cookies_from_cdp() is True
    assert json.loads(cookie_path.read_text())["_rt"] == "rt"


def test_get_prefers_curl_cffi_with_complete_cookies(monkeypatch, tmp_path: Path) -> None:
    cookie_path = tmp_path / "cookies.json"
    cookie_path.write_text(json.dumps({
        "_t": "tok",
        "_forum_session": "sess",
        "cf_clearance": "cf",
        "_rt": "rt",
    }))
    response = MagicMock(status_code=200)
    curl_requests = MagicMock()
    curl_requests.get.return_value = response
    monkeypatch.setattr(anti_cf_session, "get_curl_cffi_requests", lambda: curl_requests)
    monkeypatch.setenv("CURL_IMPERSONATE", "chrome120")
    session = AntiCFSession(cookie_path)

    assert session.get("https://linux.do/session/current.json") is response

    kwargs = curl_requests.get.call_args.kwargs
    assert kwargs["cookies"]["_rt"] == "rt"
    assert kwargs["impersonate"] == "chrome120"
    assert kwargs["headers"]["X-Requested-With"] == "XMLHttpRequest"


def test_get_falls_back_to_httpx_when_curl_cffi_unavailable(
    monkeypatch, tmp_path: Path
) -> None:
    cookie_path = tmp_path / "cookies.json"
    cookie_path.write_text(json.dumps({"_t": "tok", "_forum_session": "sess"}))
    response = MagicMock(status_code=200)
    httpx_get = MagicMock(return_value=response)
    monkeypatch.setattr(anti_cf_session, "get_curl_cffi_requests", lambda: None)
    monkeypatch.setattr(anti_cf_session.httpx, "get", httpx_get)
    session = AntiCFSession(cookie_path)

    assert session.get("https://linux.do/session/current.json") is response

    kwargs = httpx_get.call_args.kwargs
    assert kwargs["cookies"]["_t"] == "tok"
    assert kwargs["follow_redirects"] is True
