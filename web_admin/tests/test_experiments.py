"""Tests for A/B Testing experiments feature."""

from __future__ import annotations

import json
import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from web_admin.app import create_app
from web_admin.config import WebAdminConfig
from web_admin.services.experiments import ExperimentService


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_db(tmp_path: Path) -> str:
    db_path = str(tmp_path / "test.db")
    conn = sqlite3.connect(db_path)
    # Apply base migrations needed
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'viewer',
            created_at TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            token_version INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS web_admin_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS watch_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            source_expr TEXT NOT NULL,
            include_keywords TEXT NOT NULL DEFAULT '[]',
            exclude_keywords TEXT NOT NULL DEFAULT '[]',
            regex_patterns TEXT NOT NULL DEFAULT '[]',
            author_blacklist TEXT NOT NULL DEFAULT '[]',
            threshold REAL NOT NULL DEFAULT 1.0,
            weight REAL NOT NULL DEFAULT 1.0,
            rule_hash TEXT NOT NULL DEFAULT '',
            notify_channels TEXT NOT NULL DEFAULT '[]',
            matching_mode TEXT NOT NULL DEFAULT 'keyword',
            llm_prompt TEXT DEFAULT NULL,
            llm_must_match_keywords INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS watch_rule_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_name TEXT NOT NULL,
            event TEXT NOT NULL CHECK (event IN ('save', 'delete', 'rollback')),
            snapshot TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS watch_hits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL,
            rule_id TEXT NOT NULL,
            first_seen_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            notified_at TEXT,
            score REAL DEFAULT 0,
            reasons TEXT DEFAULT '[]'
        );
        CREATE TABLE IF NOT EXISTS web_admin_hit_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hit_id INTEGER NOT NULL,
            user TEXT,
            label TEXT NOT NULL,
            note TEXT,
            created_at TEXT NOT NULL
        );
    """)
    # Apply migration 019
    migration_path = Path(__file__).parent.parent.parent / "ai_comment_core" / "migrations" / "019_add_web_admin_experiments.sql"
    if migration_path.exists():
        conn.executescript(migration_path.read_text())
    conn.close()
    return db_path


class _FakeSettings:
    def __init__(self):
        self._data = {
            "WATCH_EXPERIMENTS_ENABLED": True,
            "WATCH_EXPERIMENTS_MIN_HITS": 30,
            "WATCH_EXPERIMENTS_SPLIT_SEED": 0,
            "WATCH_EXPERIMENTS_MAX_PER_RULE": 1,
        }

    def get(self, key):
        return self._data.get(key, None)

    def subscribe(self, cb):
        pass


def _variant_a_payload():
    return json.dumps({
        "name": "test_rule",
        "enabled": True,
        "source_expr": "latest",
        "include_keywords": ["gpt"],
        "threshold": 1.0,
        "weight": 1.0,
    })


def _variant_b_payload():
    return json.dumps({
        "name": "test_rule",
        "enabled": True,
        "source_expr": "latest",
        "include_keywords": ["gpt", "ai"],
        "threshold": 0.5,
        "weight": 1.5,
    })


# ---------------------------------------------------------------------------
# Unit tests: pick_variant
# ---------------------------------------------------------------------------

class TestPickVariant:
    def test_stability(self):
        """Same inputs always return same variant."""
        v1 = ExperimentService.pick_variant(1, 0.5, 100, "latest", seed=0)
        v2 = ExperimentService.pick_variant(1, 0.5, 100, "latest", seed=0)
        assert v1 == v2

    def test_different_seed_changes_result_but_stable(self):
        """Changing seed may change variant but result is still stable."""
        v1 = ExperimentService.pick_variant(1, 0.5, 100, "latest", seed=0)
        v2 = ExperimentService.pick_variant(1, 0.5, 100, "latest", seed=42)
        # Both are stable
        assert v1 == ExperimentService.pick_variant(1, 0.5, 100, "latest", seed=0)
        assert v2 == ExperimentService.pick_variant(1, 0.5, 100, "latest", seed=42)

    def test_distribution_approximately_even(self):
        """With split=0.5, ~50% should be 'a'."""
        a_count = sum(
            1 for i in range(1000)
            if ExperimentService.pick_variant(1, 0.5, i, "latest", seed=0) == "a"
        )
        assert 400 <= a_count <= 600, f"Expected ~500, got {a_count}"

    def test_split_bias(self):
        """With split=0.8, ~80% should be 'a'."""
        a_count = sum(
            1 for i in range(1000)
            if ExperimentService.pick_variant(1, 0.8, i, "latest", seed=0) == "a"
        )
        assert 700 <= a_count <= 900, f"Expected ~800, got {a_count}"


# ---------------------------------------------------------------------------
# Unit tests: metrics aggregation
# ---------------------------------------------------------------------------

class TestMetrics:
    def test_metrics_correct(self, tmp_path):
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)

        exp = svc.create("test", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)

        # Simulate exposures
        for i in range(10):
            svc.record_exposure(exp.id, "a", i, "latest")
        for i in range(10, 20):
            svc.record_exposure(exp.id, "b", i, "latest")

        # Simulate hits - insert directly then record variant
        conn = sqlite3.connect(db_path)
        for i in range(1, 6):
            conn.execute(
                "INSERT INTO watch_hits (id, item_id, rule_id, first_seen_at, last_seen_at, status) VALUES (?, ?, 'r1', '2026-01-01', '2026-01-01', 'pending')",
                (i, i),
            )
        for i in range(6, 10):
            conn.execute(
                "INSERT INTO watch_hits (id, item_id, rule_id, first_seen_at, last_seen_at, status) VALUES (?, ?, 'r1', '2026-01-01', '2026-01-01', 'pending')",
                (i, i),
            )
        # Simulate feedback
        conn.execute("INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (1, 'admin', 'good', '2026-01-01')")
        conn.execute("INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (2, 'admin', 'good', '2026-01-01')")
        conn.execute("INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (3, 'admin', 'bad', '2026-01-01')")
        conn.commit()
        conn.close()

        # Record hit variants after conn is closed
        for i in range(1, 6):
            svc.record_hit_variant(i, exp.id, "a")
        for i in range(6, 10):
            svc.record_hit_variant(i, exp.id, "b")

        m = svc.metrics(exp.id)
        assert m.variant_a.exposures == 10
        assert m.variant_a.hits == 5
        assert m.variant_a.feedback_good == 2
        assert m.variant_a.feedback_bad == 1
        assert m.variant_a.precision == round(2 / 3, 4)
        assert m.variant_a.hit_rate == 0.5
        assert m.variant_b.exposures == 10
        assert m.variant_b.hits == 4
        assert m.sample_size_sufficient is False  # min_hits=30, we have 5 and 4


# ---------------------------------------------------------------------------
# Integration tests: lifecycle
# ---------------------------------------------------------------------------

class TestLifecycle:
    def test_create_start_stop(self, tmp_path):
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)

        exp = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        assert exp.status == "draft"

        started = svc.start(exp.id)
        assert started.status == "running"
        assert started.started_at is not None

        stopped = svc.stop(exp.id)
        assert stopped.status == "stopped"

    def test_max_per_rule_enforced(self, tmp_path):
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)

        exp1 = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        exp2 = svc.create("exp2", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp1.id)

        with pytest.raises(ValueError, match="Max running"):
            svc.start(exp2.id)

    def test_adopt_creates_rule(self, tmp_path):
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)

        exp = svc.create("exp1", "test_rule", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)

        adopted = svc.adopt(exp.id, "a", "admin")
        assert adopted.status == "adopted_a"
        assert adopted.winner == "a"

        # Check rule was created
        conn = sqlite3.connect(db_path)
        row = conn.execute("SELECT name FROM watch_rules WHERE name = 'test_rule'").fetchone()
        conn.close()
        assert row is not None

    def test_discard_does_not_change_rules(self, tmp_path):
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)

        exp = svc.create("exp1", "test_rule", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        discarded = svc.discard(exp.id, "admin")
        assert discarded.status == "discarded"

        conn = sqlite3.connect(db_path)
        row = conn.execute("SELECT name FROM watch_rules WHERE name = 'test_rule'").fetchone()
        conn.close()
        assert row is None

    def test_list_and_get(self, tmp_path):
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)

        svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        svc.create("exp2", "r2", _variant_a_payload(), _variant_b_payload())

        all_items = svc.list()
        assert len(all_items) == 2

        r1_items = svc.list(rule_name="r1")
        assert len(r1_items) == 1

        rec = svc.get(all_items[0].id)
        assert rec.name == "exp2"  # DESC order


# ---------------------------------------------------------------------------
# Migration test
# ---------------------------------------------------------------------------

class TestMigration:
    def test_forward_and_rollback(self, tmp_path):
        db_path = str(tmp_path / "mig.db")
        conn = sqlite3.connect(db_path)
        # Need watch_hits for FK
        conn.execute("CREATE TABLE watch_hits (id INTEGER PRIMARY KEY)")

        migration_dir = Path(__file__).parent.parent.parent / "ai_comment_core" / "migrations"
        forward = (migration_dir / "019_add_web_admin_experiments.sql").read_text()
        conn.executescript(forward)

        # Verify tables exist
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "web_admin_experiments" in tables
        assert "watch_hits_experiment" in tables
        assert "web_admin_experiment_exposures" in tables

        # Rollback
        rollback = (migration_dir / "019_add_web_admin_experiments_rollback.sql").read_text()
        conn.executescript(rollback)

        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "web_admin_experiments" not in tables
        assert "watch_hits_experiment" not in tables
        assert "web_admin_experiment_exposures" not in tables
        conn.close()


# ---------------------------------------------------------------------------
# AC7: adopt() forces experiment rule_name, ignores payload name
# ---------------------------------------------------------------------------

class TestAdoptForcesRuleName:
    def test_adopt_uses_experiment_rule_name_not_payload(self, tmp_path):
        """Payload with wrong name must not create a new rule under that name."""
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)

        # Create live rule "r1"
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO watch_rules (name, enabled, source_expr, rule_hash, created_at, updated_at) "
            "VALUES ('r1', 1, 'latest', 'abc123', '2026-01-01', '2026-01-01')"
        )
        conn.commit()
        conn.close()

        # Payload deliberately has wrong name
        wrong_name_payload = json.dumps({
            "name": "wrong_payload_name",
            "enabled": True,
            "source_expr": "latest",
            "include_keywords": ["ai", "ml"],
            "threshold": 0.5,
            "weight": 2.0,
        })
        va_payload = _variant_a_payload()

        exp = svc.create("exp1", "r1", va_payload, wrong_name_payload)
        svc.start(exp.id)
        svc.adopt(exp.id, "b", "admin")

        # Rule "r1" should have variant B's config
        conn = sqlite3.connect(db_path)
        row = conn.execute("SELECT name, include_keywords FROM watch_rules WHERE name = 'r1'").fetchone()
        assert row is not None
        assert "ai" in row[1]  # variant B keywords adopted

        # "wrong_payload_name" should NOT exist
        wrong = conn.execute("SELECT name FROM watch_rules WHERE name = 'wrong_payload_name'").fetchone()
        assert wrong is None

        # Rule version history should be under "r1"
        versions = conn.execute(
            "SELECT rule_name FROM watch_rule_versions WHERE rule_name = 'r1' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert versions is not None
        assert versions[0] == "r1"
        conn.close()


# ---------------------------------------------------------------------------
# AC8: _variant_metrics() does not silently swallow schema errors
# ---------------------------------------------------------------------------

class TestMetricsSchemaSafety:
    def test_metrics_ok_without_feedback_table(self, tmp_path):
        """When web_admin_hit_feedback table is missing, metrics returns 0 feedback gracefully."""
        db_path = str(tmp_path / "no_feedback.db")
        conn = sqlite3.connect(db_path)
        # Create minimal schema WITHOUT web_admin_hit_feedback
        conn.executescript("""
            CREATE TABLE watch_hits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                rule_id TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
            );
        """)
        migration_path = Path(__file__).parent.parent.parent / "ai_comment_core" / "migrations" / "019_add_web_admin_experiments.sql"
        conn.executescript(migration_path.read_text())
        conn.commit()
        conn.close()

        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)
        exp = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        svc.record_exposure(exp.id, "a", 1, "latest")

        # Should not raise, feedback = 0
        m = svc.metrics(exp.id)
        assert m.variant_a.feedback_good == 0
        assert m.variant_a.feedback_bad == 0
        assert m.variant_a.exposures == 1

    def test_metrics_raises_on_malformed_feedback_schema(self, tmp_path):
        """When feedback table exists but has wrong columns, OperationalError propagates."""
        db_path = str(tmp_path / "bad_schema.db")
        conn = sqlite3.connect(db_path)
        conn.executescript("""
            CREATE TABLE watch_hits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                rule_id TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
            );
        """)
        migration_path = Path(__file__).parent.parent.parent / "ai_comment_core" / "migrations" / "019_add_web_admin_experiments.sql"
        conn.executescript(migration_path.read_text())
        # Create feedback table with WRONG schema (no 'label' column)
        conn.execute("""
            CREATE TABLE web_admin_hit_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hit_id INTEGER NOT NULL,
                rating INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()
        conn.close()

        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)
        exp = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        svc.record_exposure(exp.id, "a", 1, "latest")

        # Insert a hit so the join has something to work with
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO watch_hits (id, item_id, rule_id, first_seen_at, last_seen_at, status) "
            "VALUES (1, 1, 'r1', '2026-01-01', '2026-01-01', 'pending')"
        )
        conn.execute(
            "INSERT INTO watch_hits_experiment (hit_id, experiment_id, variant) VALUES (1, ?, 'a')",
            (exp.id,),
        )
        conn.commit()
        conn.close()

        # Should raise OperationalError because 'label' column doesn't exist
        with pytest.raises(sqlite3.OperationalError):
            svc.metrics(exp.id)


# ---------------------------------------------------------------------------
# Unit tests: summary derived fields
# ---------------------------------------------------------------------------

class TestSummaryDerivedFields:
    def test_no_feedback_warning(self, tmp_path):
        db_path = _make_db(tmp_path)
        svc = ExperimentService(db_path, _FakeSettings())
        exp = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        svc.record_exposure(exp.id, "a", 1, "latest")
        s = svc.summary(exp.id)
        assert "no_feedback" in s.warnings
        assert s.leading_variant is None
        assert s.lead_reason == "insufficient_sample"

    def test_insufficient_sample_warning(self, tmp_path):
        db_path = _make_db(tmp_path)
        svc = ExperimentService(db_path, _FakeSettings())
        exp = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        conn = sqlite3.connect(db_path)
        for i in range(1, 6):
            conn.execute(
                "INSERT INTO watch_hits (id, item_id, rule_id, first_seen_at, last_seen_at, status) VALUES (?, ?, 'r1', '2026-01-01', '2026-01-01', 'pending')",
                (i, i),
            )
        conn.commit()
        conn.close()
        for i in range(1, 6):
            svc.record_hit_variant(i, exp.id, "a")
        s = svc.summary(exp.id)
        assert "insufficient_sample" in s.warnings
        assert not s.sample_size_sufficient

    def test_leading_variant_precision_winner(self, tmp_path):
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        settings._data["WATCH_EXPERIMENTS_MIN_HITS"] = 2
        svc = ExperimentService(db_path, settings)
        exp = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        conn = sqlite3.connect(db_path)
        for i in range(1, 5):
            conn.execute(
                "INSERT INTO watch_hits (id, item_id, rule_id, first_seen_at, last_seen_at, status) VALUES (?, ?, 'r1', '2026-01-01', '2026-01-01', 'pending')",
                (i, i),
            )
        conn.execute("INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (1, 'admin', 'good', '2026-01-01')")
        conn.execute("INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (2, 'admin', 'good', '2026-01-01')")
        conn.execute("INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (3, 'admin', 'bad', '2026-01-01')")
        conn.execute("INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (4, 'admin', 'bad', '2026-01-01')")
        conn.commit()
        conn.close()
        for i in range(1, 5):
            svc.record_exposure(exp.id, "a" if i <= 2 else "b", i, "latest")
            svc.record_hit_variant(i, exp.id, "a" if i <= 2 else "b")
        s = svc.summary(exp.id)
        assert s.leading_variant == "a"
        assert s.lead_reason == "precision"
        assert s.precision_delta > 0

    def test_leading_variant_tie(self, tmp_path):
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        settings._data["WATCH_EXPERIMENTS_MIN_HITS"] = 1
        svc = ExperimentService(db_path, settings)
        exp = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        conn = sqlite3.connect(db_path)
        for i in range(1, 3):
            conn.execute(
                "INSERT INTO watch_hits (id, item_id, rule_id, first_seen_at, last_seen_at, status) VALUES (?, ?, 'r1', '2026-01-01', '2026-01-01', 'pending')",
                (i, i),
            )
        conn.execute("INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (1, 'admin', 'good', '2026-01-01')")
        conn.execute("INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at) VALUES (2, 'admin', 'good', '2026-01-01')")
        conn.commit()
        conn.close()
        for i in range(1, 3):
            svc.record_exposure(exp.id, "a" if i == 1 else "b", i, "latest")
            svc.record_hit_variant(i, exp.id, "a" if i == 1 else "b")
        s = svc.summary(exp.id)
        assert s.leading_variant is None
        assert s.lead_reason == "tie"

    def test_zero_exposure_warning(self, tmp_path):
        db_path = _make_db(tmp_path)
        svc = ExperimentService(db_path, _FakeSettings())
        exp = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        s = svc.summary(exp.id)
        assert "zero_exposure" in s.warnings

    def test_list_summaries_sorted(self, tmp_path):
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        settings._data["WATCH_EXPERIMENTS_MAX_PER_RULE"] = 10
        svc = ExperimentService(db_path, settings)
        svc.create("draft1", "r1", _variant_a_payload(), _variant_b_payload())
        e2 = svc.create("running1", "r2", _variant_a_payload(), _variant_b_payload())
        svc.start(e2.id)
        summaries = svc.list_summaries()
        assert summaries[0].status == "running"
        assert summaries[1].status == "draft"


# ---------------------------------------------------------------------------
# Unit tests: adopt_preview does not write DB
# ---------------------------------------------------------------------------

class TestAdoptPreview:
    def test_adopt_preview_no_write(self, tmp_path):
        db_path = _make_db(tmp_path)
        svc = ExperimentService(db_path, _FakeSettings())
        exp = svc.create("exp1", "test_rule", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        preview = svc.adopt_preview(exp.id, "a")
        rec = svc.get(exp.id)
        assert rec.status == "running"
        assert preview.selected_variant == "a"
        assert preview.live_rule_name == "test_rule"

    def test_adopt_preview_shows_field_changes(self, tmp_path):
        db_path = _make_db(tmp_path)
        svc = ExperimentService(db_path, _FakeSettings())
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO watch_rules (name, enabled, source_expr, include_keywords, "
            "threshold, weight, rule_hash, notify_channels, created_at, updated_at) "
            "VALUES ('test_rule', 1, 'latest', '[\"old\"]', 1.0, 1.0, "
            "'hash1', '[]', '2026-01-01', '2026-01-01')"
        )
        conn.commit()
        conn.close()
        exp = svc.create("exp1", "test_rule", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        preview = svc.adopt_preview(exp.id, "b")
        assert "include_keywords" in preview.fields_that_will_change
        assert "threshold" in preview.fields_that_will_change
        assert "weight" in preview.fields_that_will_change

    def test_adopt_preview_invalid_variant(self, tmp_path):
        db_path = _make_db(tmp_path)
        svc = ExperimentService(db_path, _FakeSettings())
        exp = svc.create("exp1", "r1", _variant_a_payload(), _variant_b_payload())
        svc.start(exp.id)
        with pytest.raises(ValueError, match="variant must be"):
            svc.adopt_preview(exp.id, "c")


# ---------------------------------------------------------------------------
# AC: adopt() inherits stable fields from live rule when payload omits them
# ---------------------------------------------------------------------------

class TestAdoptInheritsStableFields:
    def test_adopt_inherits_enabled_source_expr_notify_channels(self, tmp_path):
        """Variant payload missing stable fields should inherit from live rule."""
        db_path = _make_db(tmp_path)
        settings = _FakeSettings()
        svc = ExperimentService(db_path, settings)

        # Create live rule "r1" with specific stable fields
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO watch_rules (name, enabled, source_expr, include_keywords, "
            "threshold, weight, rule_hash, notify_channels, created_at, updated_at) "
            "VALUES ('r1', 1, 'tag:deals,category:5', '[\"old_kw\"]', 1.0, 1.0, "
            "'hash1', '[\"email\",\"webhook\"]', '2026-01-01', '2026-01-01')"
        )
        conn.commit()
        conn.close()

        # Variant payload deliberately omits enabled, source_expr, notify_channels
        variant_payload = json.dumps({
            "name": "wrong_payload_name",
            "include_keywords": ["ai", "ml"],
            "threshold": 0.8,
            "weight": 2.0,
        })
        # Variant A is a full payload (control)
        full_payload = json.dumps({
            "name": "r1",
            "enabled": True,
            "source_expr": "latest",
            "include_keywords": ["gpt"],
            "threshold": 1.0,
            "weight": 1.0,
        })

        exp = svc.create("exp_inherit", "r1", full_payload, variant_payload)
        svc.start(exp.id)
        adopted = svc.adopt(exp.id, "b", "admin")
        assert adopted.status == "adopted_b"

        # Verify rule "r1" inherited stable fields from live rule
        from content_watch.store import WatchStore
        store = WatchStore(db_path, ensure_schema=False)
        rule = store.get_rule_by_name("r1")
        assert rule is not None
        # Inherited from live rule
        assert rule.enabled is True
        assert rule.source_expr == "tag:deals,category:5"
        assert rule.notify_channels == ("email", "webhook")
        # Adopted from variant payload
        assert rule.include_keywords == ("ai", "ml")
        assert rule.threshold == 0.8
        assert rule.weight == 2.0

        # "wrong_payload_name" must NOT exist
        assert store.get_rule_by_name("wrong_payload_name") is None

        # Rule version history recorded under "r1"
        conn = sqlite3.connect(db_path)
        versions = conn.execute(
            "SELECT rule_name FROM watch_rule_versions WHERE rule_name = 'r1'"
        ).fetchall()
        conn.close()
        assert len(versions) >= 1
        assert all(v[0] == "r1" for v in versions)
