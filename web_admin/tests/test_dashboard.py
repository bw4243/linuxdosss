"""Tests for /admin/dashboard and /metrics endpoints."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig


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
    create_user(client.app.state.config.db_path, "viewer1", "pass", Role.viewer)
    resp = client.post("/auth/login", json={"username": "viewer1", "password": "pass"})
    return resp.json()["access_token"]


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


class TestDashboard:
    def test_returns_expected_shape(self, client, admin_token):
        resp = client.get("/admin/dashboard", headers=_auth(admin_token))
        assert resp.status_code == 200
        data = resp.json()
        # Top-level keys
        assert "running_experiments" in data
        assert "pending_experiments_drafts" in data
        assert "experiments" in data
        assert "running" in data["experiments"]
        # watch shape
        w = data["watch"]
        assert "running" in w
        assert "uptime_seconds" in w
        assert "last_scan_at" in w
        assert "last_error" in w
        # rules shape
        r = data["rules"]
        assert set(r.keys()) == {"total", "enabled", "disabled", "llm_first_rules_active"}
        # sources shape
        s = data["sources"]
        assert set(s.keys()) == {"total", "enabled", "with_errors"}
        # hits shape
        h = data["hits"]
        assert set(h.keys()) == {"today", "this_week", "total"}
        # pushes shape
        p = data["pushes"]
        assert set(p.keys()) == {"today", "this_week", "total", "failed"}
        # llm shape
        llm = data["llm"]
        assert set(llm.keys()) == {"calls_today", "tokens_today", "cache_hit_rate", "budget_remaining"}

    def test_dashboard_experiment_cards_empty_when_flag_off(self, client, admin_token):
        """Feature flag off returns empty running experiment cards."""
        settings = client.app.state.settings
        settings.set("WATCH_EXPERIMENTS_ENABLED", False, user="test")
        resp = client.get("/admin/dashboard", headers=_auth(admin_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["experiments"]["running"] == []
        # Restore
        settings.set("WATCH_EXPERIMENTS_ENABLED", True, user="test")

    def test_viewer_can_access(self, client, viewer_token):
        resp = client.get("/admin/dashboard", headers=_auth(viewer_token))
        assert resp.status_code == 200

    def test_unauthenticated_rejected(self, client):
        resp = client.get("/admin/dashboard")
        assert resp.status_code == 401


class TestMetrics:
    def test_returns_valid_text_format(self, client):
        resp = client.get("/metrics")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/plain")
        text = resp.text
        lines = text.strip().split("\n")
        assert len(lines) >= 7
        # Each line is "metric_name value" or "metric_name{labels} value"
        for line in lines:
            # Split on last space to handle labels with spaces
            idx = line.rfind(" ")
            assert idx > 0
            # value should be numeric
            float(line[idx + 1:])

    def test_metrics_is_public(self, client):
        # No auth required
        resp = client.get("/metrics")
        assert resp.status_code == 200

    def test_contains_expected_metrics(self, client):
        resp = client.get("/metrics")
        text = resp.text
        assert "watch_rules_enabled" in text
        assert "watch_sources_enabled" in text
        assert "watch_running" in text
        assert "watch_hits_total" in text
        assert "watch_pushes_total" in text
        assert "llm_calls_total" in text
        assert "llm_tokens_total" in text

    def test_contains_variant_feedback_metrics(self, client):
        resp = client.get("/metrics")
        text = resp.text
        assert 'web_admin_experiment_variant_feedback_total{variant="a",label="good"}' in text
        assert 'web_admin_experiment_variant_feedback_total{variant="a",label="bad"}' in text
        assert 'web_admin_experiment_variant_feedback_total{variant="a",label="skip"}' in text
        assert 'web_admin_experiment_variant_feedback_total{variant="b",label="good"}' in text
        assert 'web_admin_experiment_variant_feedback_total{variant="b",label="bad"}' in text
        assert 'web_admin_experiment_variant_feedback_total{variant="b",label="skip"}' in text

    def test_no_high_cardinality_experiment_labels(self, client):
        resp = client.get("/metrics")
        text = resp.text
        assert "experiment_id=" not in text
        assert "rule_name=" not in text
