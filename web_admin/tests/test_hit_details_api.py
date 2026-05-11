"""Tests for /watch/hits/{id} + feedback + skip + repush."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from content_watch.models import WatchItem, WatchRule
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


def _seed_hit(client) -> int:
    """Create one rule + item + hit and return the hit id."""
    store = client.app.state.watch_assembly.store()
    rule = WatchRule(
        name="r1",
        enabled=True,
        source_expr="latest",
        include_keywords=("gpt",),
    )
    store.upsert_rule(rule)
    item = WatchItem(
        topic_id=1234,
        source_key="latest",
        title="gpt new release",
        url="https://example.com/t/1234",
        author="alice",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="short",
    )
    item_id = store.upsert_item(item)

    from content_watch.dedup import compute_dedup_key, compute_rule_hash
    from content_watch.models import WatchHit

    now = datetime.now(tz=timezone.utc)
    dedup_key = compute_dedup_key(item, rule)
    rule_hash = compute_rule_hash(rule)
    from content_watch.dedup import DedupAction, DedupVerdict
    verdict = DedupVerdict(
        item=item,
        rule=rule,
        dedup_key=dedup_key,
        rule_hash=rule_hash,
        action=DedupAction.NEW,
        first_seen_at=now,
        last_seen_at=now,
    )
    # bulk_record_hits expects tuples of
    # (verdict, item_id, score, reasons, status, notified_at)
    hit_ids = store.bulk_record_hits(
        [(verdict, item_id, 3.5, ("title contains 'gpt'",), "pending", None)]
    )
    return hit_ids[0]


class TestHitDetail:
    def test_get_hit_detail_returns_full_shape(self, client, viewer_token):
        hit_id = _seed_hit(client)
        resp = client.get(f"/watch/hits/{hit_id}", headers=_auth(viewer_token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == hit_id
        assert data["rule_name"] == "r1"
        assert data["topic_id"] == 1234
        assert data["title"] == "gpt new release"
        assert data["score"] == 3.5
        assert "reasons" in data
        # judge_status not set yet
        assert data["judge_status"] is None
        assert data["feedback"] == []

    def test_get_hit_404(self, client, viewer_token):
        resp = client.get("/watch/hits/99999", headers=_auth(viewer_token))
        assert resp.status_code == 404

    def test_get_with_judge_status_populated(self, client, viewer_token):
        hit_id = _seed_hit(client)
        store = client.app.state.watch_assembly.store()
        store.set_hit_judge_status(
            hit_id, status="approved", confidence=0.88, reason="seems relevant",
        )
        resp = client.get(f"/watch/hits/{hit_id}", headers=_auth(viewer_token))
        data = resp.json()
        assert data["judge_status"] == "approved"
        assert data["judge_confidence"] == pytest.approx(0.88)
        assert data["judge_reason"] == "seems relevant"


class TestHitFeedback:
    def test_post_feedback_creates_row(self, client, operator_token):
        hit_id = _seed_hit(client)
        resp = client.post(
            f"/watch/hits/{hit_id}/feedback",
            headers=_auth(operator_token),
            json={"label": "good", "note": "very relevant"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["label"] == "good"
        assert body["note"] == "very relevant"
        assert body["user"] == "op"

    def test_feedback_visible_in_hit_detail(self, client, operator_token, viewer_token):
        hit_id = _seed_hit(client)
        client.post(
            f"/watch/hits/{hit_id}/feedback",
            headers=_auth(operator_token),
            json={"label": "good"},
        )
        resp = client.get(f"/watch/hits/{hit_id}", headers=_auth(viewer_token))
        data = resp.json()
        assert len(data["feedback"]) == 1
        assert data["feedback"][0]["label"] == "good"

    def test_feedback_upsert_overwrites_same_user(self, client, operator_token):
        hit_id = _seed_hit(client)
        client.post(
            f"/watch/hits/{hit_id}/feedback",
            headers=_auth(operator_token),
            json={"label": "good"},
        )
        client.post(
            f"/watch/hits/{hit_id}/feedback",
            headers=_auth(operator_token),
            json={"label": "bad", "note": "changed mind"},
        )
        resp = client.get(
            f"/watch/hits/{hit_id}/feedback",
            headers=_auth(operator_token),
        )
        body = resp.json()
        assert len(body) == 1
        assert body[0]["label"] == "bad"
        assert body[0]["note"] == "changed mind"

    def test_feedback_invalid_label_422(self, client, operator_token):
        hit_id = _seed_hit(client)
        resp = client.post(
            f"/watch/hits/{hit_id}/feedback",
            headers=_auth(operator_token),
            json={"label": "meh"},
        )
        assert resp.status_code == 422

    def test_feedback_viewer_forbidden(self, client, viewer_token):
        hit_id = _seed_hit(client)
        resp = client.post(
            f"/watch/hits/{hit_id}/feedback",
            headers=_auth(viewer_token),
            json={"label": "good"},
        )
        assert resp.status_code == 403

    def test_feedback_unknown_hit_404(self, client, operator_token):
        resp = client.post(
            "/watch/hits/99999/feedback",
            headers=_auth(operator_token),
            json={"label": "good"},
        )
        assert resp.status_code == 404


class TestSkipRepush:
    def test_skip_marks_status(self, client, operator_token):
        hit_id = _seed_hit(client)
        resp = client.post(
            f"/watch/hits/{hit_id}/skip",
            headers=_auth(operator_token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "skipped"
        # Verify via store
        store = client.app.state.watch_assembly.store()
        detail = store.get_hit_detail(hit_id)
        assert detail["status"] == "skipped"

    def test_repush_marks_pending(self, client, operator_token):
        hit_id = _seed_hit(client)
        store = client.app.state.watch_assembly.store()
        store.mark_hit_skipped(hit_id)
        resp = client.post(
            f"/watch/hits/{hit_id}/repush",
            headers=_auth(operator_token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "pending"
        detail = store.get_hit_detail(hit_id)
        assert detail["status"] == "pending"

    def test_skip_viewer_forbidden(self, client, viewer_token):
        hit_id = _seed_hit(client)
        resp = client.post(
            f"/watch/hits/{hit_id}/skip",
            headers=_auth(viewer_token),
        )
        assert resp.status_code == 403

    def test_skip_unknown_hit_404(self, client, operator_token):
        resp = client.post(
            "/watch/hits/99999/skip",
            headers=_auth(operator_token),
        )
        assert resp.status_code == 404
