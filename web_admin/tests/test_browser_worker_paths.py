"""Regression tests for the shared Browser Worker path resolver."""

from __future__ import annotations

from pathlib import Path

from browser_worker.config import resolve_browser_worker_paths
from web_admin.config import WebAdminConfig
from web_admin.services.session_health import default_paths


def test_web_admin_and_session_health_share_default_worker_socket(monkeypatch, tmp_path: Path) -> None:
    for name in (
        "WEB_ADMIN_BROWSER_WORKER_DATA_DIR",
        "BROWSER_WORKER_DATA_DIR",
        "WEB_ADMIN_BROWSER_WORKER_SOCKET_PATH",
        "BROWSER_WORKER_SOCKET_PATH",
        "WEB_ADMIN_BROWSER_WORKER_PROFILE_PATH",
        "BROWSER_WORKER_PROFILE_PATH",
    ):
        monkeypatch.delenv(name, raising=False)

    expected = resolve_browser_worker_paths()
    config = WebAdminConfig(dev_mode=True)
    paths = default_paths(tmp_path)

    assert Path(config.browser_worker_socket_path) == expected.socket_path
    assert paths["worker_socket_path"] == expected.socket_path
    assert paths["worker_profile_path"] == expected.profile_path


def test_explicit_worker_socket_is_shared_by_web_admin_and_health(monkeypatch, tmp_path: Path) -> None:
    socket_path = tmp_path / "run" / "browser-worker.sock"
    monkeypatch.setenv("WEB_ADMIN_BROWSER_WORKER_SOCKET_PATH", str(socket_path))
    monkeypatch.setenv("WEB_ADMIN_BROWSER_WORKER_DATA_DIR", str(tmp_path / "data"))

    config = WebAdminConfig(dev_mode=True)
    paths = default_paths(tmp_path)

    assert Path(config.browser_worker_socket_path) == socket_path
    assert paths["worker_socket_path"] == socket_path
    assert paths["worker_profile_path"] == tmp_path / "data" / "browser_profile"


def test_explicit_profile_is_shared_by_web_admin_and_health(monkeypatch, tmp_path: Path) -> None:
    profile_path = tmp_path / "profiles" / "linuxdo"
    monkeypatch.setenv("WEB_ADMIN_BROWSER_WORKER_PROFILE_PATH", str(profile_path))

    config = WebAdminConfig(dev_mode=True)
    paths = default_paths(tmp_path)

    assert Path(config.browser_worker_profile_path) == profile_path
    assert paths["worker_profile_path"] == profile_path


def test_default_paths_honors_explicit_api_cookie_dir(monkeypatch, tmp_path: Path) -> None:
    cookie_dir = tmp_path / "api-cookies"
    monkeypatch.setenv("USER_DATA_DIR_PATH", str(cookie_dir))

    paths = default_paths(tmp_path)

    assert paths["api_cookie_path"] == cookie_dir / "cookies.json"
