"""Tests for batch operations and templates endpoints."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig


@dataclass(frozen=True)
class FakeRule:
    name: str = "test-rule"
    enabled: bool = True
    source_expr: str = "latest"
    include_keywords: tuple = ("python",)
    exclude_keywords: tuple = ()
    regex_patterns: tuple = ()
    author_blacklist: tuple = ()
    threshold: float = 1.0
    weight: float = 1.0


def _make_mock_assembly():
    assembly = MagicMock()
    store = MagicMock()
    service = MagicMock()

    _rules: dict[str, FakeRule] = {}

    def _get_rule_by_name(name):
        return _rules.get(name)

    def _upsert_rule(rule):
        _rules[rule.name] = rule
        return 1

    def _delete_rule(name):
        if name in _rules:
            del _rules[name]
            return True
        return False

    store.list_rules.return_value = []
    store.get_rule_by_name.side_effect = _get_rule_by_name
    store.upsert_rule.side_effect = _upsert_rule
    store.delete_rule.side_effect = _delete_rule

    assembly.store.return_value = store
    assembly.service.return_value = service
    assembly.schedule_load.return_value = MagicMock()
    assembly.close.return_value = None
    assembly._rules = _rules  # expose for test setup

    return assembly


@pytest.fixture
def mock_assembly():
    return _make_mock_assembly()


@pytest.fixture
def client(tmp_path, mock_assembly):
    import os

    config = WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
    )
    with patch("web_admin.app.WatchRuntimeAssembly", return_value=mock_assembly):
        with patch("web_admin.app.WatchRuntimeConfig"):
            app = create_app(config)
            with TestClient(app) as c:
                yield c


@pytest.fixture
def admin_token(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    return resp.json()["access_token"]


@pytest.fixture
def operator_token(client):
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role

    config = client.app.state.config
    create_user(config.db_path, "operator1", "pass123", Role.operator)
    resp = client.post("/auth/login", json={"username": "operator1", "password": "pass123"})
    return resp.json()["access_token"]


@pytest.fixture
def viewer_token(client):
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role

    config = client.app.state.config
    create_user(config.db_path, "viewer1", "pass123", Role.viewer)
    resp = client.post("/auth/login", json={"username": "viewer1", "password": "pass123"})
    return resp.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


class TestBulkUpsert:
    def test_bulk_upsert_valid_and_invalid(self, client, operator_token):
        body = {
            "rules": [
                {"name": "rule-a", "source_expr": "latest", "include_keywords": ["foo"]},
                {"name": "", "source_expr": "latest"},  # invalid: empty name
                {"name": "rule-b", "source_expr": "latest", "include_keywords": ["bar"]},
            ]
        }
        resp = client.post("/watch/rules/bulk", json=body, headers=_auth(operator_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["created"] == 2
        assert data["updated"] == 0
        assert len(data["errors"]) == 1
        assert data["errors"][0]["name"] == ""

    def test_bulk_upsert_updates_existing(self, client, operator_token, mock_assembly):
        # Pre-seed a rule
        mock_assembly._rules["existing"] = FakeRule(name="existing")
        body = {
            "rules": [
                {"name": "existing", "source_expr": "latest", "include_keywords": ["updated"]},
            ]
        }
        resp = client.post("/watch/rules/bulk", json=body, headers=_auth(operator_token))
        assert resp.status_code == 200
        assert resp.json()["updated"] == 1
        assert resp.json()["created"] == 0

    def test_bulk_upsert_viewer_forbidden(self, client, viewer_token):
        body = {"rules": [{"name": "x", "source_expr": "latest"}]}
        resp = client.post("/watch/rules/bulk", json=body, headers=_auth(viewer_token))
        assert resp.status_code == 403


class TestBulkDelete:
    def test_bulk_delete(self, client, admin_token, mock_assembly):
        mock_assembly._rules["a"] = FakeRule(name="a")
        mock_assembly._rules["b"] = FakeRule(name="b")
        body = {"names": ["a", "b", "nonexistent"]}
        resp = client.request("DELETE", "/watch/rules/bulk", json=body, headers=_auth(admin_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["deleted"] == 2
        assert data["not_found"] == ["nonexistent"]

    def test_bulk_delete_operator_forbidden(self, client, operator_token):
        body = {"names": ["a"]}
        resp = client.request("DELETE", "/watch/rules/bulk", json=body, headers=_auth(operator_token))
        assert resp.status_code == 403


class TestBulkToggle:
    def test_bulk_toggle(self, client, operator_token, mock_assembly):
        mock_assembly._rules["r1"] = FakeRule(name="r1", enabled=True)
        mock_assembly._rules["r2"] = FakeRule(name="r2", enabled=False)
        body = {
            "rules": [
                {"name": "r1", "enabled": False},
                {"name": "r2", "enabled": True},
                {"name": "missing", "enabled": True},
            ]
        }
        resp = client.patch("/watch/rules/bulk", json=body, headers=_auth(operator_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["updated"] == 2
        assert data["not_found"] == ["missing"]

    def test_bulk_toggle_viewer_forbidden(self, client, viewer_token):
        body = {"rules": [{"name": "x", "enabled": True}]}
        resp = client.patch("/watch/rules/bulk", json=body, headers=_auth(viewer_token))
        assert resp.status_code == 403


class TestListTemplates:
    def test_list_templates(self, client, viewer_token):
        resp = client.get("/watch/templates", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 5
        ids = [t["id"] for t in data]
        assert "lottery" in ids
        assert "deals" in ids


class TestApplyTemplate:
    def test_apply_template(self, client, operator_token):
        body = {"name": "my-lottery-rule", "overrides": {"threshold": 2.0}}
        resp = client.post(
            "/watch/templates/lottery/apply", json=body, headers=_auth(operator_token)
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "my-lottery-rule"
        assert data["threshold"] == 2.0
        assert "抽奖" in data["include_keywords"]

    def test_apply_template_not_found(self, client, operator_token):
        body = {"name": "x", "overrides": {}}
        resp = client.post(
            "/watch/templates/nonexistent/apply", json=body, headers=_auth(operator_token)
        )
        assert resp.status_code == 404

    def test_apply_template_viewer_forbidden(self, client, viewer_token):
        body = {"name": "x", "overrides": {}}
        resp = client.post(
            "/watch/templates/lottery/apply", json=body, headers=_auth(viewer_token)
        )
        assert resp.status_code == 403
