"""Tests for safe one-shot watch dry-run scans."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig


class _DryRunAssembly:
    def __init__(self) -> None:
        self.called = False

    async def run_dry_run_scan(self):
        self.called = True
        return {
            "dry_run": True,
            "runs": [
                {
                    "source_key": "latest",
                    "collector": "api",
                    "fetched_count": 30,
                    "hit_count": 2,
                    "notify_count": 0,
                    "error": None,
                }
            ],
            "hit_count": 2,
            "notify_count": 0,
            "eval_observation_count": 3,
        }

    def close(self) -> None:
        return None


@pytest.fixture
def mock_assembly():
    return _DryRunAssembly()


@pytest.fixture
def client(tmp_path, mock_assembly):
    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret",
        dev_mode=True,
    )
    with patch("web_admin.app.WatchRuntimeAssembly", return_value=mock_assembly):
        with patch("web_admin.app.WatchRuntimeConfig"):
            app = create_app(config)
            with TestClient(app) as c:
                yield c


@pytest.fixture
def operator_token(client):
    from web_admin.auth.models import Role
    from web_admin.auth.service import create_user

    config = client.app.state.config
    create_user(config.db_path, "operator1", "pass123", Role.operator)
    resp = client.post("/auth/login", json={"username": "operator1", "password": "pass123"})
    return resp.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_dry_run_scan_endpoint_returns_summary_without_starting_watch(
    client,
    operator_token,
    mock_assembly,
):
    resp = client.post("/watch/scan/dry-run", headers=_auth(operator_token))

    assert resp.status_code == 200
    assert mock_assembly.called is True
    data = resp.json()
    assert data["dry_run"] is True
    assert data["hit_count"] == 2
    assert data["notify_count"] == 0
    assert data["runs"][0]["source_key"] == "latest"
