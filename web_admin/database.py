"""Independent database initialization for Web Admin."""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path

from .config import WebAdminConfig

logger = logging.getLogger(__name__)


class DatabaseInitError(RuntimeError):
    """Raised when database initialization fails."""


def _ensure_dir(db_path: str) -> None:
    Path(os.path.dirname(db_path) or ".").mkdir(parents=True, exist_ok=True)


def _ensure_users_table(db_path: str) -> None:
    """Create users table if it doesn't exist."""
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'viewer',
            created_at TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            token_version INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


def init_db(config: WebAdminConfig) -> None:
    """Run migrations and initialize users table. Raises on failure."""
    _ensure_dir(config.db_path)

    # Run schema migrations
    try:
        from ai_comment_core.db_migrate import DatabaseMigrator

        migrator = DatabaseMigrator(
            db_path=config.db_path,
            migrations_dir=config.migrations_dir,
        )
        result = migrator.migrate()
        if result["status"] != "success":
            raise DatabaseInitError(f"DB migration failed: {result.get('message')}")
        logger.info("DB migrations applied: %s", result.get("message"))
    except DatabaseInitError:
        raise
    except Exception as exc:
        raise DatabaseInitError(f"DB migration error: {exc}") from exc

    # Create users table and seed admin
    try:
        _ensure_users_table(config.db_path)
        from .auth.service import seed_admin
        seed_admin(config)
    except Exception as exc:
        raise DatabaseInitError(f"Users table init error: {exc}") from exc


def check_db(config: WebAdminConfig) -> bool:
    """Check whether the database file exists and has the migrations table."""
    if not os.path.isfile(config.db_path):
        return False
    try:
        conn = sqlite3.connect(config.db_path)
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
        )
        has_table = cur.fetchone() is not None
        conn.close()
        return has_table
    except Exception:
        return False
