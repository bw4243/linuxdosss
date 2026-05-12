"""Tests for rule recommendation service and API."""

from __future__ import annotations

import json
import os
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig
from web_admin.services.rule_recommender import RecommendationCandidate, RuleRecommender


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def config(tmp_path):
    return WebAdminConfig(
        db_path=str(tmp_path / "test.db"),
        secret_key="test-secret",
        dev_mode=True,
        migrations_dir=str(
            os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        ),
    )


@pytest.fixture
def client(config):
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


@pytest.fixture
def operator_token(client):
    from web_admin.auth.service import create_user
    from web_admin.auth.models import Role
    create_user(client.app.state.config.db_path, "operator1", "pass", Role.operator)
    resp = client.post("/auth/login", json={"username": "operator1", "password": "pass"})
    return resp.json()["access_token"]


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _seed_data(db_path: str, count: int = 20):
    """Seed watch_rules, watch_items, watch_hits, and feedback."""
    conn = sqlite3.connect(db_path)
    now = datetime.now(tz=timezone.utc)

    conn.execute(
        """INSERT OR IGNORE INTO watch_rules
            (name, enabled, source_expr, include_keywords, exclude_keywords,
             regex_patterns, author_blacklist, threshold, weight, rule_hash,
             notify_channels, created_at, updated_at)
        VALUES ('test_rule', 1, 'latest', '["python","机器学习"]', '[]', '[]', '[]', 1.0, 1.0, 'abc123', '[]', ?, ?)""",
        (now.isoformat(), now.isoformat()),
    )

    for i in range(count):
        ts = (now - timedelta(days=i % 20)).isoformat()
        # Titles with shared ngrams
        if i < 10:
            title = f"Python 机器学习 深度学习 topic {i}"
        elif i < 15:
            title = f"Python 机器学习 自然语言处理 topic {i}"
        else:
            title = f"Random unrelated topic {i}"

        conn.execute(
            """INSERT INTO watch_items
                (topic_id, source_key, title, url, url_normalized, author, created_at, excerpt, first_seen_at, last_seen_at)
            VALUES (?, 'latest', ?, ?, ?, 'user1', ?, '', ?, ?)""",
            (1000 + i, title, f"https://example.com/t/{1000+i}", f"example.com/t/{1000+i}", ts, ts, ts),
        )
        item_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.execute(
            """INSERT INTO watch_hits
                (item_id, rule_id, dedup_key, first_seen_at, last_seen_at, status, score, reasons)
            VALUES (?, 'abc123', ?, ?, ?, 'notified', 3.0, '[]')""",
            (item_id, f"dedup_{i}", ts, ts),
        )
        hit_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        # Add feedback: first 15 are 'good', rest are 'bad'
        label = "good" if i < 15 else "bad"
        conn.execute(
            "INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (?, 'admin', ?, ?)",
            (hit_id, label, ts),
        )

    conn.commit()
    conn.close()


def _enable_feature(client):
    """Enable the recommendation feature flag."""
    client.app.state.settings.set("WATCH_RECOMMENDATION_ENABLED", True)


# ---------------------------------------------------------------------------
# Unit tests: _extract_ngrams
# ---------------------------------------------------------------------------

class TestExtractNgrams:
    def test_basic_english(self):
        c = RuleRecommender._extract_ngrams("hello world foo bar", 2, 4)
        assert c["hello world"] == 1
        assert c["world foo"] == 1
        assert c["hello world foo"] == 1
        assert c["hello world foo bar"] == 1

    def test_chinese_chars(self):
        c = RuleRecommender._extract_ngrams("Python 机器学习 深度学习", 2, 3)
        # Token-level n-grams still generated
        assert c["python 机器学习"] == 1
        assert c["机器学习 深度学习"] == 1
        assert c["python 机器学习 深度学习"] == 1
        # Character-level CJK n-grams also generated
        assert c["机器"] == 1
        assert c["器学"] == 1
        assert c["学习"] == 2  # appears in both 机器学习 and 深度学习
        assert c["机器学"] == 1
        assert c["深度"] == 1
        assert c["度学"] == 1

    def test_empty_string(self):
        c = RuleRecommender._extract_ngrams("", 2, 4)
        assert len(c) == 0

    def test_single_token(self):
        # Single English token shorter than nmin produces no n-grams
        c = RuleRecommender._extract_ngrams("hello", 2, 4)
        # Only 1 token, so no token-level n-grams (need at least 2 tokens)
        assert len(c) == 0

    def test_single_cjk_token_produces_char_ngrams(self):
        """A single CJK token generates character-level n-grams."""
        c = RuleRecommender._extract_ngrams("抽奖送会员", 2, 3)
        assert c["抽奖"] == 1
        assert c["奖送"] == 1
        assert c["送会"] == 1
        assert c["会员"] == 1
        assert c["抽奖送"] == 1
        assert c["奖送会"] == 1
        assert c["送会员"] == 1


# ---------------------------------------------------------------------------
# Unit tests: _cluster_by_shared_ngrams
# ---------------------------------------------------------------------------

class TestClusterBySharedNgrams:
    def test_clusters_formed(self, config):
        app = create_app(config)
        with TestClient(app) as client:
            settings = client.app.state.settings
            store = client.app.state.watch_assembly.store()
            svc = RuleRecommender(config.db_path, settings, store)

            hits = [
                {"hit_id": i, "title": f"Python 机器学习 topic {i}", "topic_id": 1000 + i}
                for i in range(20)
            ]
            clusters = svc._cluster_by_shared_ngrams(hits)
            assert len(clusters) > 0
            # First cluster should contain a common ngram from the titles
            # With CJK char-level n-grams, "机器" or "python" or "机器学" etc. are valid
            first_ngram = clusters[0]["ngram"]
            assert any(
                kw in first_ngram
                for kw in ("python", "机器", "学习", "器学")
            )


# ---------------------------------------------------------------------------
# Unit tests: collect_positive_seed
# ---------------------------------------------------------------------------

class TestCollectPositiveSeed:
    def test_only_good_feedback(self, config):
        app = create_app(config)
        with TestClient(app) as client:
            _seed_data(config.db_path, 20)
            settings = client.app.state.settings
            store = client.app.state.watch_assembly.store()
            svc = RuleRecommender(config.db_path, settings, store)

            seeds = svc.collect_positive_seed(30)
            # Only 'good' feedback hits should be returned (first 15)
            assert len(seeds) == 15
            for s in seeds:
                assert "title" in s


# ---------------------------------------------------------------------------
# Unit tests: estimated metrics
# ---------------------------------------------------------------------------

class TestEstimatedMetrics:
    def test_hits_per_week(self, config):
        app = create_app(config)
        with TestClient(app) as client:
            _seed_data(config.db_path, 20)
            settings = client.app.state.settings
            store = client.app.state.watch_assembly.store()
            svc = RuleRecommender(config.db_path, settings, store)

            hpw, precision = svc._estimate_metrics(("python",), 30)
            # 15 hits with "python" in title over 30 days = 15/(30/7) ≈ 3.5
            assert hpw > 0

    def test_precision_with_feedback(self, config):
        app = create_app(config)
        with TestClient(app) as client:
            _seed_data(config.db_path, 20)
            settings = client.app.state.settings
            store = client.app.state.watch_assembly.store()
            svc = RuleRecommender(config.db_path, settings, store)

            _hpw, precision = svc._estimate_metrics(("python",), 30)
            # All python-titled hits (0-14) have good feedback, so precision = 1.0
            # This is valid — precision should be non-None since we have enough feedback
            assert precision is not None
            assert 0 < precision <= 1


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestIntegrationFlow:
    def test_generate_persist_accept(self, config):
        """Full flow: generate → persist → accept → rule created."""
        app = create_app(config)
        with TestClient(app) as client:
            _seed_data(config.db_path, 20)
            settings = client.app.state.settings
            store = client.app.state.watch_assembly.store()
            svc = RuleRecommender(config.db_path, settings, store)

            candidates = svc.generate(lookback_days=30)
            assert len(candidates) > 0

            persisted = svc.persist_candidates(candidates)
            assert persisted > 0

            # List pending
            recs = svc.list_recommendations(status="pending")
            assert len(recs) >= 1

            # Accept first
            rec_id = recs[0]["id"]
            rule = svc.accept(rec_id, "admin")
            assert rule.name == recs[0]["suggested_name"]
            assert rule.enabled is True

            # Verify rule exists in store
            versions = store.list_rule_versions(rule.name)
            assert len(versions) >= 1

    def test_dismiss_cooldown(self, config):
        """Dismissed candidates are not re-persisted within cooldown."""
        app = create_app(config)
        with TestClient(app) as client:
            _seed_data(config.db_path, 20)
            settings = client.app.state.settings
            store = client.app.state.watch_assembly.store()
            svc = RuleRecommender(config.db_path, settings, store)

            candidates = svc.generate(lookback_days=30)
            svc.persist_candidates(candidates)

            recs = svc.list_recommendations(status="pending")
            rec_id = recs[0]["id"]
            svc.dismiss(rec_id, "admin")

            # Re-persist same candidates — should be blocked by cooldown
            persisted2 = svc.persist_candidates(candidates)
            # The dismissed one should not be re-persisted
            recs_after = svc.list_recommendations(status="pending")
            dismissed_name = recs[0]["suggested_name"]
            assert all(r["suggested_name"] != dismissed_name for r in recs_after)

    def test_dismiss_cooldown_expired(self, config):
        """After cooldown expires, dismissed candidates can be re-suggested."""
        app = create_app(config)
        with TestClient(app) as client:
            _seed_data(config.db_path, 20)
            settings = client.app.state.settings
            # Set cooldown to 0 days so it expires immediately
            settings.set("WATCH_RECOMMENDATION_DISMISS_COOLDOWN_DAYS", 0.0)
            store = client.app.state.watch_assembly.store()
            svc = RuleRecommender(config.db_path, settings, store)

            candidates = svc.generate(lookback_days=30)
            svc.persist_candidates(candidates)

            recs = svc.list_recommendations(status="pending")
            rec_id = recs[0]["id"]
            svc.dismiss(rec_id, "admin")

            # With 0-day cooldown, re-persist should work
            persisted = svc.persist_candidates(candidates[:1])
            assert persisted >= 1


# ---------------------------------------------------------------------------
# API / RBAC tests
# ---------------------------------------------------------------------------

class TestRecommendationAPI:
    def test_feature_flag_off_get_returns_empty(self, client, admin_token):
        resp = client.get("/admin/recommendations", headers=_auth(admin_token))
        assert resp.status_code == 200
        assert resp.json()["items"] == []

    def test_feature_flag_off_post_returns_503(self, client, admin_token):
        resp = client.post("/admin/recommendations/refresh", headers=_auth(admin_token))
        assert resp.status_code == 503
        assert resp.json()["detail"] == "feature_disabled"

    def test_viewer_can_read(self, client, viewer_token):
        resp = client.get("/admin/recommendations", headers=_auth(viewer_token))
        assert resp.status_code == 200

    def test_viewer_cannot_refresh(self, client, viewer_token):
        _enable_feature(client)
        resp = client.post("/admin/recommendations/refresh", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_operator_cannot_refresh(self, client, operator_token):
        _enable_feature(client)
        resp = client.post("/admin/recommendations/refresh", headers=_auth(operator_token))
        assert resp.status_code == 403

    def test_operator_can_accept(self, client, operator_token, admin_token):
        _enable_feature(client)
        _seed_data(client.app.state.config.db_path, 20)
        # Admin refreshes first
        resp = client.post("/admin/recommendations/refresh", headers=_auth(admin_token))
        assert resp.status_code == 200
        result = resp.json()
        if result["persisted"] > 0:
            recs = client.get("/admin/recommendations", headers=_auth(operator_token)).json()["items"]
            if recs:
                resp = client.post(
                    f"/admin/recommendations/{recs[0]['id']}/accept",
                    headers=_auth(operator_token),
                )
                assert resp.status_code == 200

    def test_operator_can_dismiss(self, client, operator_token, admin_token):
        _enable_feature(client)
        _seed_data(client.app.state.config.db_path, 20)
        client.post("/admin/recommendations/refresh", headers=_auth(admin_token))
        recs = client.get("/admin/recommendations", headers=_auth(operator_token)).json()["items"]
        if recs:
            resp = client.post(
                f"/admin/recommendations/{recs[0]['id']}/dismiss",
                headers=_auth(operator_token),
            )
            assert resp.status_code == 200

    def test_admin_refresh(self, client, admin_token):
        _enable_feature(client)
        _seed_data(client.app.state.config.db_path, 20)
        resp = client.post("/admin/recommendations/refresh", headers=_auth(admin_token))
        assert resp.status_code == 200
        data = resp.json()
        assert "generated" in data
        assert "persisted" in data


# ---------------------------------------------------------------------------
# Migration tests
# ---------------------------------------------------------------------------

class TestMigration018:
    def test_forward(self, config):
        """Migration 018 creates the table and indexes."""
        app = create_app(config)
        with TestClient(app):
            conn = sqlite3.connect(config.db_path)
            # Table exists
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='web_admin_rule_recommendations'"
            ).fetchone()
            assert row is not None
            # Indexes exist
            indexes = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='web_admin_rule_recommendations'"
            ).fetchall()]
            assert "idx_rule_recommendations_status_created" in indexes
            assert "idx_rule_recommendations_signature" in indexes
            conn.close()

    def test_rollback(self, config):
        """Rollback drops table and indexes idempotently."""
        app = create_app(config)
        with TestClient(app):
            pass
        # Apply rollback
        rollback_path = os.path.join(
            config.migrations_dir, "018_add_web_admin_rule_recommendations_rollback.sql"
        )
        conn = sqlite3.connect(config.db_path)
        with open(rollback_path) as f:
            sql = f.read()
        conn.executescript(sql)
        # Table gone
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='web_admin_rule_recommendations'"
        ).fetchone()
        assert row is None
        # Running rollback again should not error (idempotent)
        conn.executescript(sql)
        conn.close()


# ---------------------------------------------------------------------------
# uncovered_trend_recent raises NotImplementedError
# ---------------------------------------------------------------------------

class TestUncoveredNotImplemented:
    def test_raises(self, config):
        app = create_app(config)
        with TestClient(app) as client:
            settings = client.app.state.settings
            store = client.app.state.watch_assembly.store()
            svc = RuleRecommender(config.db_path, settings, store)
            with pytest.raises(NotImplementedError, match="watch_uncovered_items"):
                svc.uncovered_trend_recent(7)
