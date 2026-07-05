from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from ai_comment_core import anti_cf_session
import refresh_api_cookies


def test_once_flag_refreshes_once(monkeypatch, tmp_path: Path) -> None:
    calls: list[tuple[Path, str]] = []

    def fake_refresh(profile_dir: Path, proxy: str = "") -> bool:
        calls.append((profile_dir, proxy))
        return True

    profile = tmp_path / "profile"
    monkeypatch.setattr(refresh_api_cookies, "sync_cookies_from_cdp", lambda: False)
    monkeypatch.setattr(refresh_api_cookies, "refresh_cookies", fake_refresh)
    monkeypatch.setattr(
        sys,
        "argv",
        ["refresh_api_cookies.py", "--once", "--profile", str(profile)],
    )

    with pytest.raises(SystemExit) as exc:
        refresh_api_cookies.main()

    assert exc.value.code == 0
    assert calls == [(profile, "")]


def test_once_flag_uses_cdp_sync_before_headless_refresh(monkeypatch) -> None:
    calls: list[str] = []

    monkeypatch.setattr(
        refresh_api_cookies,
        "sync_cookies_from_cdp",
        lambda: calls.append("cdp") or True,
    )
    monkeypatch.setattr(
        refresh_api_cookies,
        "refresh_cookies",
        lambda *_args, **_kwargs: calls.append("headless") or True,
    )
    monkeypatch.setattr(sys, "argv", ["refresh_api_cookies.py", "--once"])

    with pytest.raises(SystemExit) as exc:
        refresh_api_cookies.main()

    assert exc.value.code == 0
    assert calls == ["cdp"]


def test_once_flag_opens_login_browser_when_refresh_fails(monkeypatch, tmp_path: Path) -> None:
    calls: list[tuple[str, Path]] = []
    profile = tmp_path / "profile"

    monkeypatch.setattr(refresh_api_cookies, "sync_cookies_from_cdp", lambda: False)
    monkeypatch.setattr(
        refresh_api_cookies,
        "refresh_cookies",
        lambda *_args, **_kwargs: False,
    )

    def fake_open(profile_dir: Path) -> bool:
        calls.append(("open", profile_dir))
        return True

    monkeypatch.setattr(refresh_api_cookies, "open_login_browser", fake_open)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "refresh_api_cookies.py",
            "--once",
            "--open-browser-on-failure",
            "--profile",
            str(profile),
        ],
    )

    with pytest.raises(SystemExit) as exc:
        refresh_api_cookies.main()

    assert exc.value.code == 2
    assert calls == [("open", profile)]


def test_once_flag_waits_for_manual_browser_cookie_sync(
    monkeypatch, tmp_path: Path
) -> None:
    calls: list[tuple[str, Path | int]] = []
    profile = tmp_path / "profile"

    monkeypatch.setattr(refresh_api_cookies, "sync_cookies_from_cdp", lambda: False)
    monkeypatch.setattr(
        refresh_api_cookies,
        "refresh_cookies",
        lambda *_args, **_kwargs: False,
    )

    def fake_open(profile_dir: Path) -> bool:
        calls.append(("open", profile_dir))
        return True

    def fake_wait(timeout: int) -> bool:
        calls.append(("wait", timeout))
        return True

    monkeypatch.setattr(refresh_api_cookies, "open_login_browser", fake_open)
    monkeypatch.setattr(refresh_api_cookies, "wait_for_manual_cookie_sync", fake_wait)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "refresh_api_cookies.py",
            "--once",
            "--open-browser-on-failure",
            "--manual-timeout",
            "30",
            "--profile",
            str(profile),
        ],
    )

    with pytest.raises(SystemExit) as exc:
        refresh_api_cookies.main()

    assert exc.value.code == 0
    assert calls == [("open", profile), ("wait", 30)]


def test_load_cookies_from_cdp_suppresses_websocket_origin(monkeypatch) -> None:
    ws = MagicMock()
    ws.recv.return_value = (
        '{"id": 1, "result": {"cookies": ['
        '{"domain": ".linux.do", "name": "_t", "value": "tok"},'
        '{"domain": "linux.do", "name": "_forum_session", "value": "sess"},'
        '{"domain": ".example.com", "name": "_t", "value": "wrong"}'
        "]}}"
    )
    create_connection = MagicMock(return_value=ws)

    monkeypatch.setattr(anti_cf_session, "browser_websocket_url", lambda _endpoint: "ws://debug")
    monkeypatch.setattr("websocket.create_connection", create_connection)

    cookies = refresh_api_cookies._load_cookies_from_cdp("http://127.0.0.1:9222")

    assert cookies == {"_t": "tok", "_forum_session": "sess"}
    create_connection.assert_called_once_with("ws://debug", timeout=5, suppress_origin=True)
    ws.close.assert_called_once()


def test_open_login_browser_enables_remote_debugging_origin(monkeypatch, tmp_path: Path) -> None:
    popen = MagicMock()
    monkeypatch.setenv("LINUXDO_LOGIN_BROWSER", "/opt/google/chrome/chrome")
    monkeypatch.setenv("CHROME_REMOTE_DEBUGGING_PORT", "9222")
    monkeypatch.setattr(refresh_api_cookies.subprocess, "Popen", popen)

    assert refresh_api_cookies.open_login_browser(tmp_path) is True

    command = popen.call_args[0][0]
    assert command[:4] == [
        "/opt/google/chrome/chrome",
        f"--user-data-dir={tmp_path}",
        "--profile-directory=Default",
        "--remote-debugging-port=9222",
    ]
    assert "--remote-allow-origins=*" in command
    assert command[-1] == refresh_api_cookies.LOGIN_URL


def test_refresh_cookies_uses_browser_protocol_cookies(monkeypatch, tmp_path: Path) -> None:
    profile = tmp_path / "profile"
    profile.mkdir()
    api_cookie_path = tmp_path / "api" / "cookies.json"
    visits: list[str] = []

    class FakePage:
        def get(self, url, **_kwargs):
            visits.append(url)

        def has_human_verification(self, **_kwargs):
            return False

        def cookies(self):
            return [
                {"name": "_t", "value": "tok"},
                {"name": "_forum_session", "value": "sess"},
                {"name": "cf_clearance", "value": "cf"},
            ]

        def quit(self):
            pass

    monkeypatch.setattr(refresh_api_cookies, "API_COOKIE_PATH", api_cookie_path)
    monkeypatch.setattr(
        "browser_factory.create_browser_page",
        lambda **_kwargs: FakePage(),
    )

    assert refresh_api_cookies.refresh_cookies(profile) is True
    assert visits == ["https://linux.do"]
    assert api_cookie_path.exists()
    assert refresh_api_cookies.json.loads(api_cookie_path.read_text()) == {
        "_t": "tok",
        "_forum_session": "sess",
        "cf_clearance": "cf",
    }


def test_refresh_cookies_handles_challenge_through_browser_protocol(
    monkeypatch, tmp_path: Path
) -> None:
    profile = tmp_path / "profile"
    profile.mkdir()
    api_cookie_path = tmp_path / "api" / "cookies.json"

    class FakePage:
        title = "Just a moment..."
        url = "https://linux.do"
        page_source = "<html>cloudflare challenge</html>"

        def __init__(self):
            self.challenge_checks = 0
            self.handle_calls = 0

        def get(self, _url, **_kwargs):
            pass

        def has_human_verification(self, **_kwargs):
            self.challenge_checks += 1
            return self.challenge_checks == 1

        def try_handle_bot_challenge(self, **_kwargs):
            self.handle_calls += 1
            return True

        def cookies(self):
            return [
                {"name": "_t", "value": "tok"},
                {"name": "_forum_session", "value": "sess"},
                {"name": "cf_clearance", "value": "cf"},
            ]

        def quit(self):
            pass

    page = FakePage()
    monkeypatch.setattr(refresh_api_cookies, "API_COOKIE_PATH", api_cookie_path)
    monkeypatch.setattr(
        "browser_factory.create_browser_page",
        lambda **_kwargs: page,
    )

    assert refresh_api_cookies.refresh_cookies(profile) is True
    assert page.handle_calls == 1
    assert api_cookie_path.exists()


def test_refresh_cookies_rejects_incomplete_challenge_cookie_set(
    monkeypatch, tmp_path: Path
) -> None:
    profile = tmp_path / "profile"
    profile.mkdir()
    api_cookie_path = tmp_path / "api" / "cookies.json"

    class FakePage:
        def get(self, _url, **_kwargs):
            pass

        def has_human_verification(self, **_kwargs):
            return False

        def cookies(self):
            return [
                {"name": "_t", "value": "tok"},
                {"name": "_forum_session", "value": "sess"},
            ]

        def quit(self):
            pass

    monkeypatch.setattr(refresh_api_cookies, "API_COOKIE_PATH", api_cookie_path)
    monkeypatch.setattr(
        "browser_factory.create_browser_page",
        lambda **_kwargs: FakePage(),
    )

    assert refresh_api_cookies.refresh_cookies(profile) is False
    assert not api_cookie_path.exists()
