"""Tests for autotune service and API."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig
from web_admin.services.autotune import AutotuneService, RuleStats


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


def _seed_hits_and_feedback(db_path: str, rule_name: str = "test_rule", count: int = 25):
    """Seed watch_rules, watch_items, watch_hits, and feedback for testing."""
    conn = sqlite3.connect(db_path)
    now = datetime.now(tz=timezone.utc)

    # Create rule
    rule_hash = "abcdef1234567890"
    conn.execute(
        """INSERT OR IGNORE INTO watch_rules
            (name, enabled, source_expr, include_keywords, exclude_keywords,
             regex_patterns, author_blacklist, threshold, weight, rule_hash,
             notify_channels, created_at, updated_at)
           VALUES (?, 1, 'latest', '["test"]', '[]', '[]', '[]', 2.0, 1.0, ?, '[]', ?, ?)""",
        (rule_name, rule_hash, now.isoformat(), now.isoformat()),
    )

    # Create items and hits with varying scores
    for i in range(count):
        item_time = (now - timedelta(days=i % 20)).isoformat()
        conn.execute(
            """INSERT INTO watch_items
                (topic_id, source_key, title, url, url_normalized, author,
                 created_at, excerpt, matched_rules, score, first_seen_at, last_seen_at)
               VALUES (?, 'latest', ?, ?, ?, 'user1', ?, '', '[]', ?, ?, ?)""",
            (
                1000 + i,
                f"Test Title {i} keyword{i % 3}",
                f"https://example.com/t/{1000+i}",
                f"example.com/t/{1000+i}",
                item_time,
                1.0 + i * 0.2,
                item_time,
                item_time,
            ),
        )
        item_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        dedup_key = f"latest::id:{1000+i}::{rule_hash}_{i}"
        conn.execute(
            """INSERT INTO watch_hits
                (item_id, rule_id, dedup_key, first_seen_at, last_seen_at, status, score)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                item_id,
                rule_hash,
                dedup_key,
                item_time,
                item_time,
                "pending" if i % 5 != 0 else "skipped",
                1.0 + i * 0.2,
            ),
        )
        hit_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        # Add feedback for some hits
        if i % 3 == 0:
            conn.execute(
                "INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (?, 'admin', 'good', ?)",
                (hit_id, now.isoformat()),
            )
        elif i % 3 == 1:
            conn.execute(
                "INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (?, 'admin', 'bad', ?)",
                (hit_id, now.isoformat()),
            )
        # i % 3 == 2: no feedback (some are skipped)

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------

class TestBisectThreshold:
    def test_finds_threshold_for_target_precision(self, config):
        """Hand-crafted scores + labels, verify bisect returns sensible value."""
        from web_admin.database import init_db
        init_db(config)

        settings = _make_settings(config.db_path)
        settings.set("WATCH_AUTOTUNE_MIN_SUPPORT", 10)
        service = AutotuneService(config.db_path, settings)

        _seed_hits_and_feedback(config.db_path, count=30)

        result = service.bisect_threshold_for_target_precision("test_rule")
        assert result is not None
        assert isinstance(result, float)
        assert result > 0

        # Verify the bisect converged to a reasonable value
        stats = service.compute_rule_stats("test_rule")
        # The threshold should be within the score range
        assert result >= min(stats.scores)
        assert result <= max(stats.scores) + 0.01


class TestComputeRuleStats:
    def test_skip_count_excludes_hits_with_feedback(self, config):
        """Skip count only includes hits with status='skipped' AND no feedback."""
        from web_admin.database import init_db
        init_db(config)

        settings = _make_settings(config.db_path)
        service = AutotuneService(config.db_path, settings)

        conn = sqlite3.connect(config.db_path)
        now = datetime.now(tz=timezone.utc).isoformat()
        rule_hash = "skip_test_hash_01"

        conn.execute(
            """INSERT INTO watch_rules
                (name, enabled, source_expr, include_keywords, exclude_keywords,
                 regex_patterns, author_blacklist, threshold, weight, rule_hash,
                 notify_channels, created_at, updated_at)
               VALUES ('skip_rule', 1, 'latest', '[]', '[]', '[]', '[]', 1.0, 1.0, ?, '[]', ?, ?)""",
            (rule_hash, now, now),
        )

        # Create 3 hits: one skipped with no feedback, one skipped with feedback, one pending
        for i, (status, has_feedback) in enumerate([
            ("skipped", False),
            ("skipped", True),
            ("pending", False),
        ]):
            conn.execute(
                """INSERT INTO watch_items
                    (topic_id, source_key, title, url, url_normalized, author,
                     created_at, first_seen_at, last_seen_at)
                   VALUES (?, 'latest', 'T', 'http://x', 'x', 'u', ?, ?, ?)""",
                (2000 + i, now, now, now),
            )
            item_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                """INSERT INTO watch_hits
                    (item_id, rule_id, dedup_key, first_seen_at, last_seen_at, status, score)
                   VALUES (?, ?, ?, ?, ?, ?, 2.0)""",
                (item_id, rule_hash, f"skip_test_{i}", now, now, status),
            )
            hit_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            if has_feedback:
                conn.execute(
                    "INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (?, 'admin', 'bad', ?)",
                    (hit_id, now),
                )

        conn.commit()
        conn.close()

        stats = service.compute_rule_stats("skip_rule")
        # Only 1 skip (the one without feedback), 1 bad (the skipped with feedback)
        assert stats.skip == 1
        assert stats.bad == 1
        assert stats.good == 0


class TestSimulateThresholdImpact:
    def test_known_dataset(self, config):
        """With known data, verify precision estimate."""
        from web_admin.database import init_db
        init_db(config)

        settings = _make_settings(config.db_path)
        settings.set("WATCH_AUTOTUNE_MIN_SUPPORT", 10)
        service = AutotuneService(config.db_path, settings)

        _seed_hits_and_feedback(config.db_path, count=30)

        impact = service.simulate_threshold_impact("test_rule", 3.0)
        assert impact.rule_name == "test_rule"
        assert impact.new_threshold == 3.0
        assert impact.kept_good + impact.lost_good > 0
        assert impact.new_precision >= 0.0
        assert impact.new_precision <= 1.0


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestGenerateAndApply:
    def test_full_flow(self, config):
        """Generate suggestions → apply → verify new rule version."""
        from web_admin.database import init_db
        from content_watch.store import WatchStore
        init_db(config)

        settings = _make_settings(config.db_path)
        # Enable autotune and lower min_support for test
        settings.set("WATCH_AUTOTUNE_ENABLED", True)
        settings.set("WATCH_AUTOTUNE_MIN_SUPPORT", 5)
        settings.set("WATCH_AUTOTUNE_PRECISION_LO", 0.9)  # Force raise_threshold

        service = AutotuneService(config.db_path, settings)
        _seed_hits_and_feedback(config.db_path, count=25)

        # Get initial version count
        store = WatchStore(config.db_path)
        initial_versions = store.list_rule_versions("test_rule")
        initial_count = len(initial_versions)

        # Generate
        suggestions = service.generate_suggestions("test_rule")
        # Should have at least one suggestion (raise_threshold or add_exclude_keyword)
        assert len(suggestions) >= 1

        # Apply first suggestion
        s = suggestions[0]
        result = service.apply_suggestion(s.id, "admin")
        assert result.status == "applied"
        assert result.applied_rule_version_id is not None

        # Verify new version created
        new_versions = store.list_rule_versions("test_rule")
        assert len(new_versions) == initial_count + 1


class TestRejectCooldown:
    def test_rejected_suggestion_not_regenerated_within_cooldown(self, config):
        """After rejection, same (rule, action) is not re-suggested within cooldown."""
        from web_admin.database import init_db
        init_db(config)

        settings = _make_settings(config.db_path)
        settings.set("WATCH_AUTOTUNE_ENABLED", True)
        settings.set("WATCH_AUTOTUNE_MIN_SUPPORT", 5)
        settings.set("WATCH_AUTOTUNE_PRECISION_LO", 0.9)
        settings.set("WATCH_AUTOTUNE_REJECT_COOLDOWN_HOURS", 168.0)

        service = AutotuneService(config.db_path, settings)
        _seed_hits_and_feedback(config.db_path, count=25)

        # Generate and reject
        suggestions = service.generate_suggestions("test_rule")
        if not suggestions:
            pytest.skip("No suggestions generated")
        s = suggestions[0]
        service.reject_suggestion(s.id, "admin")

        # Try to generate again — should not produce same (rule, action)
        new_suggestions = service.generate_suggestions("test_rule")
        same_action = [ns for ns in new_suggestions if ns.action == s.action]
        assert len(same_action) == 0

    def test_regenerated_after_cooldown(self, config):
        """After cooldown passes, suggestion can be regenerated."""
        from web_admin.database import init_db
        init_db(config)

        settings = _make_settings(config.db_path)
        settings.set("WATCH_AUTOTUNE_ENABLED", True)
        settings.set("WATCH_AUTOTUNE_MIN_SUPPORT", 5)
        settings.set("WATCH_AUTOTUNE_PRECISION_LO", 0.9)
        settings.set("WATCH_AUTOTUNE_REJECT_COOLDOWN_HOURS", 168.0)

        service = AutotuneService(config.db_path, settings)
        _seed_hits_and_feedback(config.db_path, count=25)

        # Generate and reject
        suggestions = service.generate_suggestions("test_rule")
        if not suggestions:
            pytest.skip("No suggestions generated")
        s = suggestions[0]
        service.reject_suggestion(s.id, "admin")

        # Backdate the resolved_at to past cooldown
        past = (datetime.now(tz=timezone.utc) - timedelta(hours=200)).isoformat()
        conn = sqlite3.connect(config.db_path)
        conn.execute(
            "UPDATE web_admin_autotune_suggestions SET resolved_at = ? WHERE id = ?",
            (past, s.id),
        )
        conn.commit()
        conn.close()

        # Now generate should work
        new_suggestions = service.generate_suggestions("test_rule")
        same_action = [ns for ns in new_suggestions if ns.action == s.action]
        assert len(same_action) >= 1


class TestRBAC:
    def test_viewer_can_list(self, client, viewer_token):
        resp = client.get("/admin/autotune/suggestions", headers=_auth(viewer_token))
        assert resp.status_code == 200

    def test_viewer_cannot_generate(self, client, viewer_token):
        resp = client.post("/admin/autotune/generate", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_viewer_cannot_apply(self, client, viewer_token):
        resp = client.post("/admin/autotune/suggestions/1/apply", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_viewer_cannot_reject(self, client, viewer_token):
        resp = client.post("/admin/autotune/suggestions/1/reject", headers=_auth(viewer_token))
        assert resp.status_code == 403

    def test_operator_can_generate(self, client, operator_token):
        resp = client.post("/admin/autotune/generate", headers=_auth(operator_token))
        assert resp.status_code == 200


class TestMigration017:
    def test_forward_and_rollback(self, tmp_path):
        """Migration creates table; rollback drops it; rollback is idempotent."""
        db_path = str(tmp_path / "mig.db")
        conn = sqlite3.connect(db_path)

        # Apply forward
        mig_dir = os.path.join(os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations")
        forward_sql = open(os.path.join(mig_dir, "017_add_web_admin_autotune_suggestions.sql")).read()
        conn.executescript(forward_sql)

        # Table exists
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='web_admin_autotune_suggestions'"
        ).fetchone()
        assert row is not None

        # Rollback
        rollback_sql = open(os.path.join(mig_dir, "017_add_web_admin_autotune_suggestions_rollback.sql")).read()
        conn.executescript(rollback_sql)

        # Table gone
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='web_admin_autotune_suggestions'"
        ).fetchone()
        assert row is None

        # Rollback again (idempotent)
        conn.executescript(rollback_sql)
        conn.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_settings(db_path: str):
    """Create a SettingsService for testing."""
    from web_admin.services.settings import SettingsService
    return SettingsService(db_path)
