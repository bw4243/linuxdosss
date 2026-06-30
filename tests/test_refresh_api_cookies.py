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
