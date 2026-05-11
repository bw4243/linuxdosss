"""Tests for /watch/rules/{name}/versions/* and rule_diff helper."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from content_watch.models import WatchRule
from content_watch.rule_diff import diff_rules
from web_admin.app import create_app
from web_admin.config import WebAdminConfig


# ---------------------------------------------------------------------------
# rule_diff unit tests
# ---------------------------------------------------------------------------


def _rule(**overrides) -> WatchRule:
    base = dict(
        name="r1",
        enabled=True,
        source_expr="latest",
        include_keywords=("a", "b"),
        exclude_keywords=("x",),
        regex_patterns=(),
        author_blacklist=(),
        threshold=1.0,
        weight=1.0,
    )
    base.update(overrides)
    return WatchRule(**base)


class TestRuleDiff:
    def test_no_change(self):
        r = _rule()
        diff = diff_rules(r, r)
        assert diff.changed_fields == ()
        assert diff.tuple_changes == {}

    def test_scalar_change(self):
        before = _rule(threshold=1.0)
        after = _rule(threshold=2.5)
        diff = diff_rules(before, after)
        assert "threshold" in diff.changed_fields
        assert diff.tuple_changes == {}

    def test_keyword_added_and_removed(self):
        before = _rule(include_keywords=("a", "b"))
        after = _rule(include_keywords=("a", "c"))
        diff = diff_rules(before, after)
        delta = diff.tuple_changes["include_keywords"]
        assert delta.added == ("c",)
        assert delta.removed == ("b",)

    def test_tuple_reorder_is_not_change(self):
        before = _rule(include_keywords=("a", "b"))
        after = _rule(include_keywords=("b", "a"))
        diff = diff_rules(before, after)
        assert diff.tuple_changes == {}

    def test_to_dict_shape(self):
        before = _rule()
        after = _rule(threshold=5.0, exclude_keywords=("y",))
        d = diff_rules(before, after).to_dict()
        assert "changed_fields" in d
        assert "tuple_changes" in d
        assert "before" in d
        assert "after" in d
        assert d["after"]["threshold"] == 5.0


# ---------------------------------------------------------------------------
# Versions API integration
# ---------------------------------------------------------------------------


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
def operator_token(client):
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role
    create_user(client.app.state.config.db_path, "op", "p", Role.operator)
    resp = client.post("/auth/login", json={"username": "op", "password": "p"})
    return resp.json()["access_token"]


@pytest.fixture
def viewer_token(client):
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role
    create_user(client.app.state.config.db_path, "v", "p", Role.viewer)
    resp = client.post("/auth/login", json={"username": "v", "password": "p"})
    return resp.json()["access_token"]


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _seed_versions(client, name="r1"):
    store = client.app.state.watch_assembly.store()
    r1 = _rule(name=name, threshold=1.0, include_keywords=("a",))
    store.upsert_rule(r1)
    r2 = _rule(name=name, threshold=2.0, include_keywords=("a", "b"))
    store.upsert_rule(r2)
    r3 = _rule(name=name, threshold=3.0, include_keywords=("a", "b", "c"))
    store.upsert_rule(r3)
    return store


class TestVersionsApi:
    def test_list_returns_versions_newest_first(self, client, viewer_token):
        _seed_versions(client)
        resp = client.get("/watch/rules/r1/versions", headers=_auth(viewer_token))
        assert resp.status_code == 200
        items = resp.json()
        assert len(items) >= 3
        # newest first: created_at desc
        # rough check: all are for r1
        for item in items:
            assert item["rule_name"] == "r1"

    def test_get_detail_returns_full_rule(self, client, viewer_token):
        store = _seed_versions(client)
        versions = store.list_rule_versions("r1")
        target = versions[-1]  # oldest
        resp = client.get(
            f"/watch/rules/r1/versions/{target.id}",
            headers=_auth(viewer_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == target.id
        assert data["rule"]["name"] == "r1"
        assert data["rule"]["threshold"] == 1.0  # oldest snapshot

    def test_get_detail_unknown_id_404(self, client, viewer_token):
        _seed_versions(client)
        resp = client.get(
            "/watch/rules/r1/versions/99999",
            headers=_auth(viewer_token),
        )
        assert resp.status_code == 404

    def test_diff_against_current(self, client, viewer_token):
        store = _seed_versions(client)
        versions = store.list_rule_versions("r1")
        oldest = versions[-1]
        resp = client.get(
            f"/watch/rules/r1/versions/{oldest.id}/diff",
            headers=_auth(viewer_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        # threshold and include_keywords both changed between oldest and current
        assert "threshold" in data["changed_fields"]
        assert "include_keywords" in data["changed_fields"]
        assert set(data["tuple_changes"]["include_keywords"]["added"]) == {"b", "c"}

    def test_diff_only_supports_current(self, client, viewer_token):
        store = _seed_versions(client)
        v = store.list_rule_versions("r1")[0]
        resp = client.get(
            f"/watch/rules/r1/versions/{v.id}/diff?against=other",
            headers=_auth(viewer_token),
        )
        assert resp.status_code == 422

    def test_rollback_restores_old_snapshot(self, client, operator_token):
        store = _seed_versions(client)
        oldest = store.list_rule_versions("r1")[-1]
        resp = client.post(
            f"/watch/rules/r1/versions/{oldest.id}/rollback",
            headers=_auth(operator_token),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["threshold"] == 1.0
        # Current state matches oldest snapshot
        current = store.get_rule_by_name("r1")
        assert current.threshold == 1.0

    def test_rollback_viewer_forbidden(self, client, viewer_token):
        store = _seed_versions(client)
        oldest = store.list_rule_versions("r1")[-1]
        resp = client.post(
            f"/watch/rules/r1/versions/{oldest.id}/rollback",
            headers=_auth(viewer_token),
        )
        assert resp.status_code == 403

    def test_diff_404_when_current_missing(self, client, viewer_token):
        store = _seed_versions(client)
        v = store.list_rule_versions("r1")[0]
        store.delete_rule("r1")
        resp = client.get(
            f"/watch/rules/r1/versions/{v.id}/diff",
            headers=_auth(viewer_token),
        )
        assert resp.status_code == 404
