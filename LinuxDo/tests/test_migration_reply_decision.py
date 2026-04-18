"""Tests for migration 005 (ai reply decision columns) and rollback tooling.

Exercises the A2 DoD: up is idempotent via schema_migrations tracking,
rollback restores the previous column set using new-table+copy+rename,
and ``current_version`` reports the last applied schema version.
"""

import os
import sqlite3
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Stub linuxdo.config before importing db_migrate: the real module uses
# PEP 585 generics at import time (list[str]) and fails on Python 3.8,
# which is orthogonal to the migration logic under test.
_config_stub = types.ModuleType("linuxdo.config")
_config_stub.cfg = types.SimpleNamespace(db_path=":memory:")
sys.modules.setdefault("linuxdo.config", _config_stub)

from linuxdo.db_migrate import DatabaseMigrator  # noqa: E402

MIGRATION_NAME = "005_add_reply_decision.sql"
NEW_COLUMNS = {"ai_reply_decision", "ai_reply_decided_at", "ai_reply_draft"}


def _column_names(conn: sqlite3.Connection, table: str) -> set:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


class TestReplyDecisionMigration(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.migrator = DatabaseMigrator(db_path=self.db_path)
        # Bootstrap a posts table representative of storage.py DDL (subset sufficient for rollback copy).
        conn = sqlite3.connect(self.db_path)
        conn.executescript(
            """
            CREATE TABLE posts (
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
            INSERT INTO posts (url, title, status) VALUES ('u2', 't2', 'notified');
            """
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def _has_migration(self, name: str) -> bool:
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.execute(
                "SELECT 1 FROM schema_migrations WHERE migration_name = ?", (name,)
            )
            return cur.fetchone() is not None
        finally:
            conn.close()

    def test_up_adds_columns(self):
        self.migrator.migrate()
        conn = sqlite3.connect(self.db_path)
        try:
            self.assertTrue(NEW_COLUMNS.issubset(_column_names(conn, "posts")))
        finally:
            conn.close()
        self.assertTrue(self._has_migration(MIGRATION_NAME))

    def test_up_is_idempotent(self):
        first = self.migrator.migrate()
        second = self.migrator.migrate()
        self.assertEqual(second["applied"], 0)
        self.assertEqual(second["status"], "success")
        self.assertGreaterEqual(first["applied"], 1)

    def test_rollback_removes_columns_and_preserves_rows(self):
        self.migrator.migrate()
        # Populate the new columns to confirm they are discarded without row loss.
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "UPDATE posts SET ai_reply_decision='drafted', ai_reply_draft='hi' WHERE url='u1'"
        )
        conn.commit()
        conn.close()

        result = self.migrator.rollback(MIGRATION_NAME)
        self.assertEqual(result["rolled_back"], MIGRATION_NAME)
        self.assertFalse(self._has_migration(MIGRATION_NAME))

        conn = sqlite3.connect(self.db_path)
        try:
            cols = _column_names(conn, "posts")
            self.assertFalse(NEW_COLUMNS & cols)
            row_count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
            self.assertEqual(row_count, 2)
        finally:
            conn.close()

    def test_rollback_then_reapply(self):
        self.migrator.migrate()
        self.migrator.rollback(MIGRATION_NAME)
        again = self.migrator.migrate()
        self.assertGreaterEqual(again["applied"], 1)
        conn = sqlite3.connect(self.db_path)
        try:
            self.assertTrue(NEW_COLUMNS.issubset(_column_names(conn, "posts")))
        finally:
            conn.close()

    def test_current_version_tracks_last_applied(self):
        empty = self.migrator.current_version()
        self.assertEqual(empty["version"], 0)
        self.assertIsNone(empty["migration_name"])

        self.migrator.migrate()
        info = self.migrator.current_version()
        self.assertIsNotNone(info["migration_name"])
        self.assertIsInstance(info["version"], int)
        self.assertGreater(info["applied_count"], 0)


if __name__ == "__main__":
    unittest.main()
