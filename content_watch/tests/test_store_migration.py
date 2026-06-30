"""Tests for the watch-mode SQLite migrations (006 / 007).

Covers:
  1. Migration applies on a fresh DB and creates core watch tables + history table.
  2. Migration is idempotent (re-running it adds nothing).
  3. Each table has the expected columns / constraints.
  4. UNIQUE indexes and CHECK constraints behave as documented.
  5. Rollback drops the targeted migration artifacts and leaves the migrations log clean.
  6. After rollback the migrations can be re-applied successfully.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone

# -- path setup so "import ai_comment_core" resolves to the repo package -------
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# Stub ai_comment_core.config so importing db_migrate doesn't require .env.
_config_stub = types.ModuleType("ai_comment_core.config")
_config_stub.cfg = types.SimpleNamespace(db_path=":memory:")
sys.modules.setdefault("ai_comment_core.config", _config_stub)

from ai_comment_core.db_migrate import DatabaseMigrator  # noqa: E402

_MIGRATIONS_DIR = os.path.join(
    _REPO_ROOT, "ai_comment_core", "migrations"
)

WATCH_MIGRATION = "006_add_watch_tables.sql"
WATCH_RULE_VERSION_MIGRATION = "007_add_watch_rule_versions.sql"
WATCH_CORE_TABLES = {"watch_rules", "watch_runs", "watch_items", "watch_hits"}
WATCH_TABLES = WATCH_CORE_TABLES | {"watch_rule_versions", "watch_author_allowlist"}


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _index_names(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA index_list({table})").fetchall()}


class _BaseMigratorCase(unittest.TestCase):
    """Spins up a temp DB and applies migrations under that DB."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix="_p21.db")
        os.close(fd)
        self.migrator = DatabaseMigrator(
            db_path=self.db_path, migrations_dir=_MIGRATIONS_DIR
        )

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)


class TestMigratorDefaultDirectory(unittest.TestCase):
    """The default migrator directory should include the watch migration."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix="_p21_default.db")
        os.close(fd)
        self.migrator = DatabaseMigrator(db_path=self.db_path)

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_default_dir_applies_watch_tables(self) -> None:
        result = self.migrator.migrate()
        self.assertEqual(result["status"], "success")

        conn = sqlite3.connect(self.db_path)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            applied = {
                row[0]
                for row in conn.execute(
                    "SELECT migration_name FROM schema_migrations"
                ).fetchall()
            }
        finally:
            conn.close()

        self.assertTrue(WATCH_TABLES.issubset(tables))
        self.assertIn(WATCH_MIGRATION, applied)
        self.assertIn(WATCH_RULE_VERSION_MIGRATION, applied)


class TestWatchMigrationApplies(_BaseMigratorCase):
    """The watch migration creates the expected tables and indexes."""

    def test_migrate_applies_watch_migration(self) -> None:
        result = self.migrator.migrate()
        self.assertEqual(result["status"], "success")

        conn = sqlite3.connect(self.db_path)
        try:
            applied = {
                row[0]
                for row in conn.execute(
                    "SELECT migration_name FROM schema_migrations"
                ).fetchall()
            }
        finally:
            conn.close()
        self.assertIn(WATCH_MIGRATION, applied)

    def test_all_watch_tables_present(self) -> None:
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        finally:
            conn.close()
        self.assertTrue(WATCH_TABLES.issubset(tables))

    def test_watch_rules_columns(self) -> None:
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            cols = _table_columns(conn, "watch_rules")
        finally:
            conn.close()
        for required in (
            "id",
            "name",
            "enabled",
            "source_expr",
            "include_keywords",
            "exclude_keywords",
            "regex_patterns",
            "author_blacklist",
            "threshold",
            "weight",
            "rule_hash",
            "created_at",
            "updated_at",
        ):
            self.assertIn(required, cols, f"watch_rules missing column {required!r}")

    def test_watch_items_columns(self) -> None:
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            cols = _table_columns(conn, "watch_items")
        finally:
            conn.close()
        for required in (
            "id",
            "topic_id",
            "source_key",
            "title",
            "url",
            "url_normalized",
            "author",
            "created_at",
            "excerpt",
            "matched_rules",
            "score",
            "first_seen_at",
            "last_seen_at",
        ):
            self.assertIn(required, cols, f"watch_items missing column {required!r}")

    def test_watch_hits_columns(self) -> None:
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            cols = _table_columns(conn, "watch_hits")
        finally:
            conn.close()
        for required in (
            "id",
            "item_id",
            "rule_id",
            "dedup_key",
            "first_seen_at",
            "last_seen_at",
            "status",
            "notified_at",
            "score",
            "reasons",
        ):
            self.assertIn(required, cols, f"watch_hits missing column {required!r}")

    def test_watch_runs_columns(self) -> None:
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            cols = _table_columns(conn, "watch_runs")
        finally:
            conn.close()
        for required in (
            "id",
            "run_at",
            "source_key",
            "collector",
            "fetched_count",
            "hit_count",
            "notify_count",
            "error",
        ):
            self.assertIn(required, cols, f"watch_runs missing column {required!r}")

    def test_watch_rule_versions_columns(self) -> None:
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            cols = _table_columns(conn, "watch_rule_versions")
            indexes = _index_names(conn, "watch_rule_versions")
        finally:
            conn.close()
        for required in ("id", "rule_name", "event", "snapshot", "created_at"):
            self.assertIn(
                required,
                cols,
                f"watch_rule_versions missing column {required!r}",
            )
        self.assertIn("idx_watch_rule_versions_rule_name_created", indexes)

    def test_watch_author_allowlist_columns(self) -> None:
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            cols = _table_columns(conn, "watch_author_allowlist")
            indexes = _index_names(conn, "watch_author_allowlist")
        finally:
            conn.close()
        for required in (
            "id",
            "username",
            "username_normalized",
            "user_id",
            "enabled",
            "note",
            "created_at",
            "updated_at",
            "last_verified_at",
        ):
            self.assertIn(
                required,
                cols,
                f"watch_author_allowlist missing column {required!r}",
            )
        self.assertIn("idx_watch_author_allowlist_enabled", indexes)

    def test_watch_author_allowlist_unique_identity(self) -> None:
        self.migrator.migrate()
        now = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                """
                INSERT INTO watch_author_allowlist
                  (username, username_normalized, user_id, enabled, note,
                   created_at, updated_at, last_verified_at)
                VALUES (?, ?, ?, 1, '', ?, ?, ?)
                """,
                ("Alice", "alice", 42, now, now, now),
            )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO watch_author_allowlist
                      (username, username_normalized, user_id, enabled, note,
                       created_at, updated_at, last_verified_at)
                    VALUES (?, ?, ?, 1, '', ?, ?, ?)
                    """,
                    ("alice2", "alice2", 42, now, now, now),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO watch_author_allowlist
                      (username, username_normalized, user_id, enabled, note,
                       created_at, updated_at, last_verified_at)
                    VALUES (?, ?, ?, 1, '', ?, ?, ?)
                    """,
                    ("ALICE", "alice", 43, now, now, now),
                )
        finally:
            conn.close()


class TestWatchMigrationIdempotent(_BaseMigratorCase):
    """Re-applying the watch migration is a no-op."""

    def test_second_migrate_applies_zero(self) -> None:
        first = self.migrator.migrate()
        second = self.migrator.migrate()
        self.assertEqual(first["status"], "success")
        self.assertGreaterEqual(first["applied"], 1)
        self.assertEqual(second["status"], "success")
        self.assertEqual(second["applied"], 0)


class TestWatchMigrationConstraints(_BaseMigratorCase):
    """UNIQUE / CHECK constraints behave as documented in the SQL header."""

    def setUp(self) -> None:
        super().setUp()
        self.migrator.migrate()
        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute("PRAGMA foreign_keys = ON")

    def tearDown(self) -> None:
        self.conn.close()
        super().tearDown()

    def test_watch_runs_collector_check(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO watch_runs (run_at, source_key, collector) "
                "VALUES (?, ?, ?)",
                ("2026-05-04T00:00:00+00:00", "latest", "ftp"),
            )

    def test_watch_hits_status_check(self) -> None:
        # Create a parent item first (FK CASCADE).
        self.conn.execute(
            "INSERT INTO watch_items "
            "(topic_id, source_key, title, url, url_normalized, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (1, "latest", "t", "https://x/y", "https://x/y", "2026-05-04T00:00:00+00:00"),
        )
        item_id = self.conn.execute(
            "SELECT id FROM watch_items LIMIT 1"
        ).fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO watch_hits "
                "(item_id, rule_id, dedup_key, first_seen_at, last_seen_at, status) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    item_id,
                    "abc1234567890def",
                    "latest::id:1::abc1234567890def",
                    "2026-05-04T00:00:00+00:00",
                    "2026-05-04T00:00:00+00:00",
                    "BOGUS_STATUS",
                ),
            )

    def test_watch_hits_dedup_key_unique(self) -> None:
        self.conn.execute(
            "INSERT INTO watch_items "
            "(topic_id, source_key, title, url, url_normalized, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                42, "latest", "t", "https://x/y", "https://x/y",
                "2026-05-04T00:00:00+00:00",
            ),
        )
        item_id = self.conn.execute(
            "SELECT id FROM watch_items LIMIT 1"
        ).fetchone()[0]
        params = (
            item_id,
            "deadbeefcafebabe",
            "latest::id:42::deadbeefcafebabe",
            "2026-05-04T00:00:00+00:00",
            "2026-05-04T00:00:00+00:00",
        )
        sql = (
            "INSERT INTO watch_hits "
            "(item_id, rule_id, dedup_key, first_seen_at, last_seen_at) "
            "VALUES (?, ?, ?, ?, ?)"
        )
        self.conn.execute(sql, params)
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(sql, params)

    def test_watch_rules_name_unique(self) -> None:
        sql = (
            "INSERT INTO watch_rules "
            "(name, enabled, source_expr, rule_hash) "
            "VALUES (?, ?, ?, ?)"
        )
        self.conn.execute(sql, ("rule-1", 1, "latest", "hash-1"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(sql, ("rule-1", 1, "tag:foo", "hash-2"))

    def test_watch_hits_fk_cascade_on_item_delete(self) -> None:
        self.conn.execute(
            "INSERT INTO watch_items "
            "(topic_id, source_key, title, url, url_normalized, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                7, "latest", "t", "https://x/z", "https://x/z",
                "2026-05-04T00:00:00+00:00",
            ),
        )
        item_id = self.conn.execute(
            "SELECT id FROM watch_items WHERE topic_id=7"
        ).fetchone()[0]
        self.conn.execute(
            "INSERT INTO watch_hits "
            "(item_id, rule_id, dedup_key, first_seen_at, last_seen_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                item_id,
                "h1",
                "latest::id:7::h1",
                "2026-05-04T00:00:00+00:00",
                "2026-05-04T00:00:00+00:00",
            ),
        )
        self.conn.execute("DELETE FROM watch_items WHERE id=?", (item_id,))
        self.conn.commit()
        remaining = self.conn.execute(
            "SELECT COUNT(*) FROM watch_hits WHERE item_id=?", (item_id,)
        ).fetchone()[0]
        self.assertEqual(remaining, 0)

    def test_watch_rule_versions_event_check(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO watch_rule_versions (rule_name, event, snapshot) "
                "VALUES (?, ?, ?)",
                ("rule-1", "rewrite", "{}"),
            )


class TestWatchMigrationRollback(_BaseMigratorCase):
    """Rollback drops the watch tables and clears the migrations log entry."""

    def test_rollback_drops_watch_tables(self) -> None:
        self.migrator.migrate()
        result = self.migrator.rollback(WATCH_MIGRATION)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["rolled_back"], WATCH_MIGRATION)

        conn = sqlite3.connect(self.db_path)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            applied = {
                row[0]
                for row in conn.execute(
                    "SELECT migration_name FROM schema_migrations"
                ).fetchall()
            }
        finally:
            conn.close()
        for table in WATCH_CORE_TABLES:
            self.assertNotIn(table, tables)
        self.assertIn("watch_rule_versions", tables)
        self.assertNotIn(WATCH_MIGRATION, applied)
        self.assertIn(WATCH_RULE_VERSION_MIGRATION, applied)

    def test_rollback_then_reapply(self) -> None:
        self.migrator.migrate()
        self.migrator.rollback(WATCH_MIGRATION)
        again = self.migrator.migrate()
        self.assertEqual(again["status"], "success")
        self.assertGreaterEqual(again["applied"], 1)


class TestWatchRuleVersionMigrationRollback(_BaseMigratorCase):
    """Rollback for 007 should only drop the history table."""

    def test_rollback_007_drops_history_table_only(self) -> None:
        self.migrator.migrate()
        result = self.migrator.rollback(WATCH_RULE_VERSION_MIGRATION)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["rolled_back"], WATCH_RULE_VERSION_MIGRATION)

        conn = sqlite3.connect(self.db_path)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            applied = {
                row[0]
                for row in conn.execute(
                    "SELECT migration_name FROM schema_migrations"
                ).fetchall()
            }
        finally:
            conn.close()
        self.assertNotIn("watch_rule_versions", tables)
        self.assertTrue(WATCH_CORE_TABLES.issubset(tables))
        self.assertNotIn(WATCH_RULE_VERSION_MIGRATION, applied)
        self.assertIn(WATCH_MIGRATION, applied)


if __name__ == "__main__":
    unittest.main()
