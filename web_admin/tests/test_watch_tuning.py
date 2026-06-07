"""Tests for watch semi-automatic tuning service and API."""

from __future__ import annotations

import os
import sqlite3


def _migrations_dir() -> str:
    return os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "ai_comment_core",
        "migrations",
    )


class TestMigration023:
    def test_forward_and_rollback(self, tmp_path):
        db_path = str(tmp_path / "mig.db")
        conn = sqlite3.connect(db_path)
        mig_dir = _migrations_dir()

        forward_sql = open(
            os.path.join(mig_dir, "023_add_watch_tuning.sql"),
            encoding="utf-8",
        ).read()
        rollback_sql = open(
            os.path.join(mig_dir, "023_add_watch_tuning_rollback.sql"),
            encoding="utf-8",
        ).read()

        conn.executescript(forward_sql)

        suggestion = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='watch_tuning_suggestions'"
        ).fetchone()
        audit = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='watch_tuning_audit'"
        ).fetchone()

        assert suggestion is not None
        assert audit is not None

        conn.executescript(rollback_sql)

        assert conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='watch_tuning_suggestions'"
        ).fetchone() is None
        assert conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='watch_tuning_audit'"
        ).fetchone() is None

        conn.executescript(rollback_sql)
        conn.close()
