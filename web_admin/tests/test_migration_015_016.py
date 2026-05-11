"""Tests for migrations 015 and 016 (forward + rollback)."""

import os
import sqlite3

import pytest

from ai_comment_core.db_migrate import DatabaseMigrator


@pytest.fixture
def migrator(tmp_path):
    db_path = str(tmp_path / "test.db")
    migrations_dir = os.path.join(
        os.path.dirname(__file__), "..", "..", "ai_comment_core", "migrations"
    )
    return DatabaseMigrator(db_path=db_path, migrations_dir=migrations_dir)


def test_migration_015_forward(migrator):
    """015 adds token_version column to users table."""
    result = migrator.migrate()
    assert result["status"] == "success"

    conn = sqlite3.connect(migrator.db_path)
    # Check token_version column exists
    cur = conn.execute("PRAGMA table_info(users)")
    columns = {row[1] for row in cur.fetchall()}
    assert "token_version" in columns
    conn.close()


def test_migration_015_rollback(migrator):
    """015 rollback is a no-op (SQLite limitation)."""
    migrator.migrate()
    result = migrator.rollback("015_add_token_version.sql")
    assert result["status"] == "success"


def test_migration_016_forward(migrator):
    """016 creates web_admin_sessions table with indexes."""
    result = migrator.migrate()
    assert result["status"] == "success"

    conn = sqlite3.connect(migrator.db_path)
    # Check table exists
    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='web_admin_sessions'"
    )
    assert cur.fetchone() is not None

    # Check indexes
    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='web_admin_sessions'"
    )
    indexes = {row[0] for row in cur.fetchall()}
    assert "idx_web_admin_sessions_user" in indexes
    assert "idx_web_admin_sessions_hash" in indexes
    conn.close()


def test_migration_016_rollback(migrator):
    """016 rollback drops the sessions table and indexes."""
    migrator.migrate()
    result = migrator.rollback("016_add_web_admin_sessions.sql")
    assert result["status"] == "success"

    conn = sqlite3.connect(migrator.db_path)
    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='web_admin_sessions'"
    )
    assert cur.fetchone() is None
    conn.close()


def test_migrations_idempotent(migrator):
    """Running migrate twice is safe."""
    migrator.migrate()
    result = migrator.migrate()
    assert result["status"] == "success"
    assert result["applied"] == 0
