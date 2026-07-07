from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from ai_comment_core import anti_cf_session
import refresh_api_cookies


def test_once_flag_refreshes_once(monkeypatch, tmp_path: Path) -> None:
    calls: list[tuple[Path, str, bool]] = []

    def fake_refresh(profile_dir: Path, proxy: str = "", *, headless: bool = False) -> bool:
        calls.append((profile_dir, proxy, headless))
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
    assert calls == [(profile, "", False)]  # default headless=False


def test_once_flag_passes_headless_flag(monkeypatch, tmp_path: Path) -> None:
    calls: list[bool] = []

    def fake_refresh(*_args, headless: bool = False, **_kwargs) -> bool:
        calls.append(headless)
        return True

    profile = tmp_path / "profile"
    monkeypatch.setattr(refresh_api_cookies, "sync_cookies_from_cdp", lambda: False)
    monkeypatch.setattr(refresh_api_cookies, "refresh_cookies", fake_refresh)
    monkeypatch.setattr(
        sys,
        "argv",
        ["refresh_api_cookies.py", "--once", "--headless", "--profile", str(profile)],
    )

    with pytest.raises(SystemExit) as exc:
        refresh_api_cookies.main()

    assert exc.value.code == 0
    assert calls == [True]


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
    save_calls: list[dict[str, str]] = []

    def fake_save(cookies):
        save_calls.append(cookies)
        return True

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
    monkeypatch.setattr(refresh_api_cookies, "save_api_cookies", fake_save)
    monkeypatch.setattr(
        "browser_factory.create_browser_page",
        lambda **_kwargs: FakePage(),
    )

    assert refresh_api_cookies.refresh_cookies(profile) is True
    assert visits == ["https://linux.do"]
    assert save_calls == [{"_t": "tok", "_forum_session": "sess", "cf_clearance": "cf"}]

    # Default headless=False
    monkeypatch.setattr(refresh_api_cookies, "save_api_cookies", fake_save)
    assert refresh_api_cookies.refresh_cookies(profile, headless=True) is True


def test_refresh_cookies_refuses_when_profile_lock_is_busy(monkeypatch, tmp_path: Path) -> None:
    profile = tmp_path / "profile"
    profile.mkdir()
    create_calls: list[bool] = []

    monkeypatch.setattr(refresh_api_cookies, "acquire_profile_lock", lambda: None)
    monkeypatch.setattr(
        "browser_factory.create_browser_page",
        lambda **_kwargs: create_calls.append(True),
    )

    assert refresh_api_cookies.refresh_cookies(profile) is False
    assert create_calls == []


def test_refresh_cookies_handles_challenge_through_browser_protocol(
    monkeypatch, tmp_path: Path
) -> None:
    profile = tmp_path / "profile"
    profile.mkdir()
    api_cookie_path = tmp_path / "api" / "cookies.json"

    def fake_save(cookies):
        return True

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
    monkeypatch.setattr(refresh_api_cookies, "save_api_cookies", fake_save)
    monkeypatch.setattr(
        "browser_factory.create_browser_page",
        lambda **_kwargs: page,
    )

    assert refresh_api_cookies.refresh_cookies(profile) is True
    assert page.handle_calls == 1


def test_save_api_cookies_uses_cookie_manager(monkeypatch, tmp_path: Path) -> None:
    """save_api_cookies writes through CookieManager so meta is updated."""
    api_cookie_path = tmp_path / "api" / "cookies.json"
    monkeypatch.setattr(refresh_api_cookies, "API_COOKIE_PATH", api_cookie_path)

    saved: dict[str, str] = {}

    class FakeCookieManager:
        def __init__(self):
            pass

        def save_cookies(self, cookies):
            nonlocal saved
            saved = dict(cookies)

        @property
        def cookie_file(self):
            return api_cookie_path

    monkeypatch.setattr(
        "ai_comment_core.cookie_manager.CookieManager", FakeCookieManager
    )

    assert refresh_api_cookies.save_api_cookies(
        {"_t": "tok", "_forum_session": "sess", "cf_clearance": "cf"}
    ) is True
    assert saved == {"_t": "tok", "_forum_session": "sess", "cf_clearance": "cf"}


def test_save_api_cookies_refuses_incomplete_set(monkeypatch, tmp_path: Path) -> None:
    api_cookie_path = tmp_path / "api" / "cookies.json"
    monkeypatch.setattr(refresh_api_cookies, "API_COOKIE_PATH", api_cookie_path)

    class FakeCookieManager:
        @property
        def cookie_file(self):
            return api_cookie_path

        def save_cookies(self, _cookies):
            raise AssertionError("incomplete cookies must not be saved")

    monkeypatch.setattr(
        "ai_comment_core.cookie_manager.CookieManager", FakeCookieManager
    )

    result = refresh_api_cookies.save_api_cookies({"_t": "tok", "_forum_session": "sess"})

    assert result is False
    assert not api_cookie_path.exists()


def test_save_api_cookies_does_not_bypass_cookie_manager_on_failure(
    monkeypatch, tmp_path: Path
) -> None:
    api_cookie_path = tmp_path / "api" / "cookies.json"
    monkeypatch.setattr(refresh_api_cookies, "API_COOKIE_PATH", api_cookie_path)

    class FailingCookieManager:
        @property
        def cookie_file(self):
            return api_cookie_path

        def save_cookies(self, _cookies):
            raise RuntimeError("write failed")

    monkeypatch.setattr(
        "ai_comment_core.cookie_manager.CookieManager", FailingCookieManager
    )

    assert refresh_api_cookies.save_api_cookies(
        {"_t": "tok", "_forum_session": "sess", "cf_clearance": "cf"}
    ) is False
    assert not api_cookie_path.exists()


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
