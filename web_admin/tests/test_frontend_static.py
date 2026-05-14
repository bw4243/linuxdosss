"""Tests for production frontend static serving and SPA fallback."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web_admin.app as app_module
from web_admin.config import WebAdminConfig


def _write_frontend_dist(root: Path) -> None:
    (root / "assets").mkdir(parents=True)
    (root / "icons").mkdir()
    (root / "index.html").write_text(
        "<!doctype html><html><body><div id=\"root\"></div></body></html>",
        encoding="utf-8",
    )
    (root / "manifest.json").write_text('{"name":"test"}', encoding="utf-8")
    (root / "offline.html").write_text("<h1>offline</h1>", encoding="utf-8")
    (root / "sw.js").write_text('importScripts("./workbox-test.js");', encoding="utf-8")
    (root / "registerSW.js").write_text("navigator.serviceWorker;", encoding="utf-8")
    (root / "workbox-test.js").write_text("self.workboxTest = true;", encoding="utf-8")
    (root / "assets" / "index.js").write_text("console.log('asset');", encoding="utf-8")
    (root / "icons" / "icon.svg").write_text("<svg />", encoding="utf-8")


@pytest.fixture
def frontend_client(tmp_path, monkeypatch):
    dist = tmp_path / "frontend-dist"
    _write_frontend_dist(dist)
    monkeypatch.setattr(app_module, "_frontend_dist_path", lambda: dist)

    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret-key-for-frontend-32",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
        watch_profile_path=str(tmp_path / "watch_profile.json"),
        watch_sources_path=str(tmp_path / "watch_sources.json"),
    )
    app = app_module.create_app(config)
    with TestClient(app) as client:
        yield client


def test_frontend_serves_pwa_root_assets(frontend_client):
    """Workbox/registerSW files generated at dist root must be reachable."""
    sw = frontend_client.get("/sw.js")
    assert sw.status_code == 200
    assert "workbox-test.js" in sw.text

    workbox = frontend_client.get("/workbox-test.js")
    assert workbox.status_code == 200
    assert "workboxTest" in workbox.text

    register_sw = frontend_client.get("/registerSW.js")
    assert register_sw.status_code == 200
    assert "serviceWorker" in register_sw.text


def test_frontend_spa_fallback_keeps_exact_watch_and_admin_pages(frontend_client):
    """Exact SPA pages are allowed even though /watch/* and /admin/* are APIs."""
    for path in ("/", "/dashboard", "/watch", "/admin", "/admin/settings"):
        resp = frontend_client.get(path, headers={"accept": "text/html"})
        assert resp.status_code == 200
        assert "<div id=\"root\">" in resp.text


def test_frontend_spa_fallback_does_not_mask_backend_paths(frontend_client):
    """Backend API paths must not fall back to index.html."""
    admin_settings = frontend_client.get(
        "/admin/settings",
        headers={"accept": "application/json"},
    )
    assert admin_settings.status_code == 401
    assert "<div id=\"root\">" not in admin_settings.text

    watch_status = frontend_client.get("/watch/status", headers={"accept": "text/html"})
    assert watch_status.status_code == 401
    assert "<div id=\"root\">" not in watch_status.text

    unknown_backend = frontend_client.get("/watch/unknown", headers={"accept": "text/html"})
    assert unknown_backend.status_code == 404
    assert "<div id=\"root\">" not in unknown_backend.text


def test_frontend_mount_does_not_shadow_routes_added_later(frontend_client):
    @frontend_client.app.get("/test-after-frontend-mount")
    def route_added_after_mount():
        return {"ok": True}

    resp = frontend_client.get("/test-after-frontend-mount")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
