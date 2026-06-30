from __future__ import annotations

import sys
from pathlib import Path

import pytest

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
