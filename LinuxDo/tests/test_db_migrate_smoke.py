"""Smoke tests for DatabaseMigrator after migration pruning (F4-B).

Verifies:
  1. Clean-DB migrate succeeds with only the post-pruning migration set.
  2. Only 005_add_reply_decision.sql remains in the migrations directory.
  3. Deleted site migrations (001–004) are never applied.
  4. Rollback works for the remaining migration.
  5. Empty migration directory is handled gracefully.
"""

import os
import sqlite3
import sys
import tempfile
import types
import unittest

# -- path setup so "import ai_comment_core" resolves to the repo package -------
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# Stub ai_comment_core.config (needs dotenv etc. which may not be installed).
_config_stub = types.ModuleType("ai_comment_core.config")
_config_stub.cfg = types.SimpleNamespace(db_path=":memory:")
sys.modules.setdefault("ai_comment_core.config", _config_stub)

from ai_comment_core.db_migrate import DatabaseMigrator  # noqa: E402

# Canonical path to the migrations directory under test.
_MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                               "ai_comment_core", "migrations")

# Migration files that must remain after pruning.
# 005: AI reply decision columns (F4-B).
# 006: Watch-mode storage tables (P2-1).
EXPECTED_MIGRATIONS = {
    "005_add_reply_decision.sql",
    "006_add_watch_tables.sql",
}

# Migration names that were removed in F4-B (must NOT be applied).
DEAD_MIGRATIONS = {
    "001_add_user_auth.sql",
    "002_add_site_permissions_and_enhancements.sql",
    "003_add_xianbao_site.sql",
    "004_fix_xianbao_site_name.sql",
}


def _bootstrap_posts(conn: sqlite3.Connection):
    """Create a minimal posts table matching storage.py DDL."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS posts (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          topic_id INTEGER,
          url TEXT NOT NULL,
          title TEXT NOT NULL,
          status TEXT NOT NULL,
          site TEXT NOT NULL DEFAULT 'linuxdo',
          post_created_at DATETIME,
          author_user_id INTEGER,
          ai_reply_status TEXT,
          ai_reply_content TEXT,
          ai_reply_at DATETIME,
          created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
          processed_at DATETIME
        );
        INSERT INTO posts (url, title, status) VALUES ('u1', 't1', 'new');
    """)
    conn.commit()


class TestMigrationDirPruned(unittest.TestCase):
    """The migrations directory should only contain post-pruning files."""

    def test_only_expected_migrations_exist(self):
        sql_files = {f for f in os.listdir(_MIGRATIONS_DIR)
                     if f.endswith(".sql") and not f.endswith("_rollback.sql")}
        self.assertEqual(sql_files, EXPECTED_MIGRATIONS)

    def test_dead_migrations_not_present(self):
        all_files = set(os.listdir(_MIGRATIONS_DIR))
        for dead in DEAD_MIGRATIONS:
            self.assertNotIn(dead, all_files, f"Dead migration {dead} still present")


class TestMigratorCleanDB(unittest.TestCase):
    """DatabaseMigrator on a fresh database with only the pruned migration set."""

    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        conn = sqlite3.connect(self.db_path)
        _bootstrap_posts(conn)
        conn.close()
        self.migrator = DatabaseMigrator(db_path=self.db_path, migrations_dir=_MIGRATIONS_DIR)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_migrate_succeeds(self):
        result = self.migrator.migrate()
        self.assertEqual(result["status"], "success")
        self.assertGreaterEqual(result["applied"], 1)

    def test_migrate_is_idempotent(self):
        first = self.migrator.migrate()
        second = self.migrator.migrate()
        self.assertEqual(first["status"], "success")
        self.assertEqual(second["applied"], 0)

    def test_only_expected_migration_applied(self):
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            applied = [row[0] for row in
                       conn.execute("SELECT migration_name FROM schema_migrations ORDER BY id").fetchall()]
        finally:
            conn.close()
        for name in applied:
            self.assertIn(name, EXPECTED_MIGRATIONS)
        for dead in DEAD_MIGRATIONS:
            self.assertNotIn(dead, applied)

    def test_reply_decision_columns_present_after_migrate(self):
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(posts)").fetchall()}
        finally:
            conn.close()
        self.assertIn("ai_reply_decision", cols)
        self.assertIn("ai_reply_decided_at", cols)
        self.assertIn("ai_reply_draft", cols)


class TestMigratorEmptyDir(unittest.TestCase):
    """DatabaseMigrator with an empty migrations directory should succeed."""

    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.empty_dir = tempfile.mkdtemp()
        self.migrator = DatabaseMigrator(db_path=self.db_path, migrations_dir=self.empty_dir)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)
        os.rmdir(self.empty_dir)

    def test_empty_dir_returns_success(self):
        result = self.migrator.migrate()
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["applied"], 0)


class TestMigratorNonexistentDir(unittest.TestCase):
    """DatabaseMigrator with a nonexistent migrations directory should succeed."""

    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.migrator = DatabaseMigrator(db_path=self.db_path,
                                         migrations_dir="/tmp/nonexistent_migrations_dir_xyz")

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_nonexistent_dir_returns_success(self):
        result = self.migrator.migrate()
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["applied"], 0)


class TestRollbackRemainingMigration(unittest.TestCase):
    """Rollback for 005_add_reply_decision.sql should work after pruning."""

    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        conn = sqlite3.connect(self.db_path)
        _bootstrap_posts(conn)
        conn.close()
        self.migrator = DatabaseMigrator(db_path=self.db_path, migrations_dir=_MIGRATIONS_DIR)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_rollback_removes_columns(self):
        self.migrator.migrate()
        result = self.migrator.rollback("005_add_reply_decision.sql")
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["rolled_back"], "005_add_reply_decision.sql")

        conn = sqlite3.connect(self.db_path)
        try:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(posts)").fetchall()}
        finally:
            conn.close()
        self.assertNotIn("ai_reply_decision", cols)

    def test_rollback_then_reapply(self):
        self.migrator.migrate()
        self.migrator.rollback("005_add_reply_decision.sql")
        again = self.migrator.migrate()
        self.assertEqual(again["status"], "success")
        self.assertGreaterEqual(again["applied"], 1)


if __name__ == "__main__":
    unittest.main()
