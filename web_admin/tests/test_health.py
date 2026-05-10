"""Tests for the /health endpoint."""

import tempfile
import os

import pytest
from fastapi.testclient import TestClient

from web_admin.config import WebAdminConfig
from web_admin.app import create_app


@pytest.fixture
def client(tmp_path):
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret-key-for-health",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
    )
    app = create_app(config)
    with TestClient(app) as c:
        yield c


def test_health_returns_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["db_initialized"] is True


def test_health_db_not_initialized(tmp_path):
    # Point to a DB path that will never be created (no startup runs)
    db_path = str(tmp_path / "sub" / "nonexistent.db")
    config = WebAdminConfig(
        db_path=db_path,
        migrations_dir="/nonexistent/path",
    )
    from web_admin.database import check_db

    # Before any init_db call, the file doesn't exist
    assert check_db(config) is False
