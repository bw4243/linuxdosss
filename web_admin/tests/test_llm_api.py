"""Tests for /admin/llm-config and /admin/llm-metrics/llm-recent endpoints."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig
from web_admin.services.llm_telemetry import TelemetryRecord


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
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role
    create_user(client.app.state.config.db_path, "v1", "p", Role.viewer)
    resp = client.post("/auth/login", json={"username": "v1", "password": "p"})
    return resp.json()["access_token"]


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


class TestLLMConfig:
    def test_get_returns_current_config(self, client, admin_token):
        resp = client.get("/admin/llm-config", headers=_auth(admin_token))
        assert resp.status_code == 200
        data = resp.json()
        assert "backend" in data
        assert "relevance_threshold" in data
        assert "batch_size" in data
        assert "interest_prompt" in data

    def test_put_updates_threshold(self, client, admin_token):
        resp = client.put(
            "/admin/llm-config",
            headers=_auth(admin_token),
            json={"relevance_threshold": 0.85, "batch_size": 20},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["relevance_threshold"] == pytest.approx(0.85)
        assert data["batch_size"] == 20

    def test_put_updates_backend_model_and_runtime_knobs(self, client, admin_token):
        resp = client.put(
            "/admin/llm-config",
            headers=_auth(admin_token),
            json={
                "backend": "openai_compatible",
                "model": "test-model",
                "temperature": 0.2,
                "timeout_seconds": 12.5,
                "api_key": "sk-test-secret",
                "base_url": "https://llm.example.test/v1",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["backend"] == "openai_compatible"
        assert data["model"] == "test-model"
        assert data["temperature"] == pytest.approx(0.2)
        assert data["timeout_seconds"] == pytest.approx(12.5)
        assert data["api_key"].startswith("****")
        assert data["base_url"] == "https://llm.example.test/v1"

    def test_put_accepts_anthropic_compatible_backend(self, client, admin_token):
        resp = client.put(
            "/admin/llm-config",
            headers=_auth(admin_token),
            json={"backend": "anthropic_compatible"},
        )
        assert resp.status_code == 200
        assert resp.json()["backend"] == "anthropic_compatible"

    def test_put_requires_admin(self, client, viewer_token):
        resp = client.put(
            "/admin/llm-config",
            headers=_auth(viewer_token),
            json={"relevance_threshold": 0.85},
        )
        assert resp.status_code == 403

    def test_put_invalid_value_returns_422(self, client, admin_token):
        resp = client.put(
            "/admin/llm-config",
            headers=_auth(admin_token),
            json={"batch_size": "not-an-int"},
        )
        assert resp.status_code == 422


class TestLLMMetrics:
    def _seed(self, client, *, success: bool, error_kind=None):
        rec = TelemetryRecord(
            backend="fake",
            model="fake-model",
            prompt_tokens=100,
            completion_tokens=50,
            total_tokens=150,
            latency_ms=250,
            success=success,
            error_kind=error_kind,
            judge_count=5 if success else 0,
            batch_size=5,
        )
        client.app.state.llm_telemetry.record(rec)

    def test_recent_empty(self, client, admin_token):
        resp = client.get("/admin/llm-recent", headers=_auth(admin_token))
        assert resp.status_code == 200
        assert resp.json() == {"entries": []}

    def test_recent_returns_inserted_rows(self, client, admin_token):
        self._seed(client, success=True)
        self._seed(client, success=False, error_kind="timeout")
        resp = client.get("/admin/llm-recent?limit=5", headers=_auth(admin_token))
        assert resp.status_code == 200
        entries = resp.json()["entries"]
        assert len(entries) == 2
        # Newest first
        assert entries[0]["success"] is False
        assert entries[0]["error_kind"] == "timeout"
        assert entries[1]["success"] is True
        assert entries[1]["total_tokens"] == 150

    def test_metrics_aggregate(self, client, admin_token):
        for _ in range(3):
            self._seed(client, success=True)
        self._seed(client, success=False, error_kind="api_error")
        resp = client.get(
            "/admin/llm-metrics?granularity=hour",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["granularity"] == "hour"
        assert len(data["buckets"]) >= 1
        bucket = data["buckets"][0]
        assert bucket["calls"] == 4
        assert bucket["success_count"] == 3
        assert bucket["fail_count"] == 1
        assert bucket["total_tokens"] == 150 * 4
        assert bucket["judge_count"] == 5 * 3

    def test_metrics_rejects_bad_granularity(self, client, admin_token):
        resp = client.get(
            "/admin/llm-metrics?granularity=minute",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 422

    def test_metrics_viewer_ok(self, client, viewer_token):
        # viewer+ can read metrics (read_dep)
        resp = client.get("/admin/llm-metrics", headers=_auth(viewer_token))
        assert resp.status_code == 200

    def test_watch_llm_aliases(self, client, viewer_token):
        self._seed(client, success=True)
        metrics = client.get("/watch/llm/metrics", headers=_auth(viewer_token))
        recent = client.get("/watch/llm/recent", headers=_auth(viewer_token))
        assert metrics.status_code == 200
        assert metrics.json()["buckets"]
        assert recent.status_code == 200
        assert recent.json()["entries"]

    def test_metrics_unauthenticated_rejected(self, client):
        assert client.get("/admin/llm-metrics").status_code == 401
        assert client.get("/admin/llm-recent").status_code == 401
