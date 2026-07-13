"""Tests for cookie sync bus."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from web_admin.services.session_sync import SyncResult, atomic_write_cookies, export_from_cdp, sync_cookies


def test_atomic_write_cookies_writes_names_meta(tmp_path: Path) -> None:
    path = tmp_path / "cookies.json"
    names = atomic_write_cookies(
        path,
        {"_t": "tok", "_forum_session": "sess", "cf_clearance": "cf"},
    )
    assert names == ["_forum_session", "_t", "cf_clearance"]
    data = json.loads(path.read_text())
    assert data["_t"] == "tok"
    meta = json.loads(path.with_name("cookies.json.meta.json").read_text()) if False else json.loads(
        Path(str(path) + ".meta.json").read_text()
    )
    assert meta["has_auth"] is True
    assert meta["has_cf"] is True
    assert "tok" not in json.dumps(meta)


def test_export_from_cdp_requires_auth(tmp_path: Path) -> None:
    path = tmp_path / "cookies.json"
    with patch(
        "web_admin.services.session_sync.load_cookies_from_cdp",
        return_value={"cf_clearance": "cf-only"},
    ):
        result = export_from_cdp(path, require_auth=True, require_cf=True)
    assert result.success is False
    assert result.source == "cdp"
    assert "登录" in result.message or "auth" in result.message.lower() or "缺少" in result.message


def test_export_from_cdp_success(tmp_path: Path) -> None:
    path = tmp_path / "cookies.json"
    with patch(
        "web_admin.services.session_sync.load_cookies_from_cdp",
        return_value={"_t": "a", "_forum_session": "b", "cf_clearance": "c"},
    ):
        result = export_from_cdp(path)
    assert result.success is True
    assert result.has_auth is True
    assert path.exists()


def test_sync_cookies_prefers_worker(tmp_path: Path) -> None:
    path = tmp_path / "cookies.json"
    sock = tmp_path / "worker.sock"
    sock.write_text("")
    worker_result = SyncResult(
        success=True,
        source="worker",
        cookie_names=["_t", "_forum_session", "cf_clearance"],
        has_auth=True,
        has_cf=True,
        message="from worker",
    )
    with patch("web_admin.services.session_sync.export_from_worker", return_value=worker_result), patch(
        "web_admin.services.session_sync._maybe_verify",
        side_effect=lambda r, *a, **k: SyncResult(
            success=True,
            source=r.source,
            cookie_names=r.cookie_names,
            has_auth=True,
            has_cf=True,
            message=r.message,
            online_valid=True,
        ),
    ):
        result = sync_cookies(
            api_cookie_path=path,
            worker_socket_path=sock,
            project_root=tmp_path,
            verify_online=True,
        )
    assert result.success is True
    assert result.source == "worker"
    assert result.online_valid is True


def test_export_from_flaresolverr_disabled_by_default(tmp_path: Path) -> None:
    from web_admin.services.session_sync import export_from_flaresolverr

    result = export_from_flaresolverr(tmp_path / "cookies.json", env={})
    assert result.success is False
    assert "disabled" in result.message.lower() or "Disabled" in result.message or "disabled" in result.message


def test_export_from_flaresolverr_merges_cf(tmp_path: Path, monkeypatch) -> None:
    from web_admin.services.session_sync import export_from_flaresolverr, atomic_write_cookies

    path = tmp_path / "cookies.json"
    atomic_write_cookies(path, {"_t": "tok", "_forum_session": "sess"})

    class _Resp:
        status_code = 200

        @staticmethod
        def json():
            return {
                "status": "ok",
                "solution": {
                    "cookies": [
                        {"name": "cf_clearance", "value": "cf-from-fs"},
                        {"name": "_cfuvid", "value": "v"},
                    ]
                },
            }

    monkeypatch.setenv("FLARESOLVERR_ENABLED", "true")
    # Disable worker fallback so unit test stays on pure FS path.
    with patch("httpx.post", return_value=_Resp()):
        result = export_from_flaresolverr(
            path,
            env={
                "FLARESOLVERR_ENABLED": "true",
                "FLARESOLVERR_FALLBACK_WORKER": "false",
            },
        )
    assert result.success is True
    assert result.source == "flaresolverr"
    assert result.has_cf is True
    assert result.has_auth is True
    data = json.loads(path.read_text())
    assert data["cf_clearance"] == "cf-from-fs"
    assert data["_t"] == "tok"


def test_export_from_flaresolverr_falls_back_to_worker(tmp_path: Path) -> None:
    from web_admin.services.session_sync import export_from_flaresolverr, atomic_write_cookies

    path = tmp_path / "cookies.json"
    atomic_write_cookies(path, {"_t": "tok", "_forum_session": "sess"})
    sock = tmp_path / "worker.sock"
    sock.write_text("")

    class _Fail:
        status_code = 500

        @staticmethod
        def json():
            return {
                "status": "error",
                "message": "Error: Error solving the challenge. Timeout after 90.0 seconds.",
            }

    with patch("httpx.post", return_value=_Fail()), patch(
        "web_admin.services.session_sync.export_cf_via_worker",
        return_value=SyncResult(
            success=True,
            source="worker_cf",
            cookie_names=["_t", "_forum_session", "cf_clearance"],
            has_auth=True,
            has_cf=True,
            message="worker cf ok",
        ),
    ) as mock_worker:
        result = export_from_flaresolverr(
            path,
            env={"FLARESOLVERR_ENABLED": "true", "FLARESOLVERR_FALLBACK_WORKER": "true"},
            worker_socket_path=sock,
            timeout=15,
        )
    assert result.success is True
    assert result.source == "worker_cf"
    mock_worker.assert_called()
