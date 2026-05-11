"""Tests for retention and backup services + admin endpoints."""

from __future__ import annotations

import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig
from web_admin.services.backup import BackupService
from web_admin.services.retention import RetentionService


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _init_tables(db_path: str) -> None:
    """Create the tables needed for retention tests."""
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS watch_runs (
            id INTEGER PRIMARY KEY, run_at TEXT, source_key TEXT,
            collector TEXT DEFAULT 'api', fetched_count INTEGER DEFAULT 0,
            hit_count INTEGER DEFAULT 0, notify_count INTEGER DEFAULT 0, error TEXT
        );
        CREATE TABLE IF NOT EXISTS watch_hits (
            id INTEGER PRIMARY KEY, item_id INTEGER, rule_id TEXT,
            dedup_key TEXT UNIQUE, first_seen_at TEXT, last_seen_at TEXT,
            status TEXT DEFAULT 'pending', score REAL DEFAULT 0.0, reasons TEXT DEFAULT '[]'
        );
        CREATE TABLE IF NOT EXISTS web_admin_audit_log (
            id INTEGER PRIMARY KEY, timestamp TEXT, user TEXT, role TEXT,
            method TEXT, path TEXT, target_kind TEXT, target_id TEXT,
            action TEXT, before TEXT, after TEXT, status_code INTEGER, payload TEXT, request_id TEXT
        );
        CREATE TABLE IF NOT EXISTS web_admin_llm_cache (
            key TEXT PRIMARY KEY, response_json TEXT, prompt_tokens INTEGER,
            completion_tokens INTEGER, created_at TEXT, expires_at TEXT
        );
    """)
    conn.commit()
    conn.close()


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "test.db")
    _init_tables(path)
    return path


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
def admin_token(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    return resp.json()["access_token"]


@pytest.fixture
def viewer_token(client):
    from web_admin.auth.models import Role
    from web_admin.auth.service import create_user

    create_user(client.app.state.config.db_path, "viewer1", "pass", Role.viewer)
    resp = client.post("/auth/login", json={"username": "viewer1", "password": "pass"})
    return resp.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Retention service unit tests
# ---------------------------------------------------------------------------


class TestRetentionService:
    def test_deletes_old_keeps_recent(self, db_path):
        conn = sqlite3.connect(db_path)
        # Insert old and recent rows
        conn.execute("INSERT INTO watch_runs (run_at, source_key, collector) VALUES (datetime('now', '-100 days'), 'src', 'api')")
        conn.execute("INSERT INTO watch_runs (run_at, source_key, collector) VALUES (datetime('now', '-1 day'), 'src', 'api')")
        conn.execute("INSERT INTO watch_hits (item_id, rule_id, dedup_key, first_seen_at, last_seen_at) VALUES (1, 'r1', 'k1', datetime('now'), datetime('now', '-200 days'))")
        conn.execute("INSERT INTO watch_hits (item_id, rule_id, dedup_key, first_seen_at, last_seen_at) VALUES (1, 'r2', 'k2', datetime('now'), datetime('now', '-1 day'))")
        conn.execute("INSERT INTO web_admin_audit_log (timestamp, method, path, status_code) VALUES (datetime('now', '-400 days'), 'POST', '/x', 200)")
        conn.execute("INSERT INTO web_admin_audit_log (timestamp, method, path, status_code) VALUES (datetime('now', '-1 day'), 'POST', '/y', 200)")
        conn.execute("INSERT INTO web_admin_llm_cache (key, response_json, created_at, expires_at) VALUES ('k1', '{}', datetime('now', '-10 days'), datetime('now', '-3 days'))")
        conn.execute("INSERT INTO web_admin_llm_cache (key, response_json, created_at, expires_at) VALUES ('k2', '{}', datetime('now'), datetime('now', '+1 day'))")
        conn.commit()
        conn.close()

        svc = RetentionService(db_path)
        result = svc.run(runs_days=90, hits_days=180, audit_days=365, cache_days=7)

        assert result["watch_runs"] == 1
        assert result["watch_hits"] == 1
        assert result["web_admin_audit_log"] == 1
        assert result["web_admin_llm_cache"] == 1

        # Verify recent rows kept
        conn = sqlite3.connect(db_path)
        assert conn.execute("SELECT COUNT(*) FROM watch_runs").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM watch_hits").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM web_admin_audit_log").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM web_admin_llm_cache").fetchone()[0] == 1
        conn.close()


# ---------------------------------------------------------------------------
# Backup service unit tests
# ---------------------------------------------------------------------------


class TestBackupService:
    def test_create_backup(self, db_path, tmp_path):
        backup_dir = str(tmp_path / "backups")
        svc = BackupService(db_path, backup_dir=backup_dir)
        result = svc.create_backup()

        assert result["filename"].startswith("web_admin_backup_")
        assert result["filename"].endswith(".db")
        assert result["size_bytes"] > 0
        assert "created_at" in result
        assert os.path.isfile(os.path.join(backup_dir, result["filename"]))

    def test_list_backups(self, db_path, tmp_path):
        import time

        backup_dir = str(tmp_path / "backups")
        svc = BackupService(db_path, backup_dir=backup_dir)
        svc.create_backup()
        time.sleep(1.1)
        svc.create_backup()

        backups = svc.list_backups()
        assert len(backups) == 2
        assert all("filename" in b and "size_bytes" in b for b in backups)

    def test_list_backups_empty_dir(self, db_path, tmp_path):
        svc = BackupService(db_path, backup_dir=str(tmp_path / "nonexistent"))
        assert svc.list_backups() == []


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------


class TestRetentionApi:
    def test_run_retention_admin_only(self, client, viewer_token):
        resp = client.post("/admin/retention/run", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_run_retention_success(self, client, admin_token):
        resp = client.post("/admin/retention/run", headers=_auth(admin_token))
        assert resp.status_code == 200
        data = resp.json()
        assert "watch_runs" in data
        assert "watch_hits" in data


class TestBackupApi:
    def test_create_backup_admin_only(self, client, viewer_token):
        resp = client.post("/admin/backup", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_create_backup_success(self, client, admin_token):
        resp = client.post("/admin/backup", headers=_auth(admin_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["filename"].startswith("web_admin_backup_")
        assert data["size_bytes"] > 0

    def test_list_backups_admin_only(self, client, viewer_token):
        resp = client.get("/admin/backups", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_list_backups_success(self, client, admin_token):
        # Create one first
        client.post("/admin/backup", headers=_auth(admin_token))
        resp = client.get("/admin/backups", headers=_auth(admin_token))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert data[0]["filename"].startswith("web_admin_backup_")
