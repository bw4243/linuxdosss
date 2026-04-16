"""Database migration tool for LinuxDo monitor."""

import logging
import os
import sqlite3
from pathlib import Path
from typing import List, Tuple

from .config import cfg

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class DatabaseMigrator:
    """Handles database schema migrations."""

    def __init__(self, db_path: str = None, migrations_dir: str = None):
        self.db_path = db_path or cfg.db_path
        self.migrations_dir = migrations_dir or os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "migrations"
        )

    def _get_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        Path(os.path.dirname(self.db_path) or ".").mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _create_migrations_table(self, conn: sqlite3.Connection):
        """Create migrations tracking table."""
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                migration_name TEXT UNIQUE NOT NULL,
                applied_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()

    def _get_applied_migrations(self, conn: sqlite3.Connection) -> List[str]:
        """Get list of applied migration names."""
        cursor = conn.execute("SELECT migration_name FROM schema_migrations ORDER BY id")
        return [row[0] for row in cursor.fetchall()]

    def _get_pending_migrations(self) -> List[Tuple[str, str]]:
        """Get list of pending migration files."""
        if not os.path.exists(self.migrations_dir):
            log.warning(f"Migrations directory not found: {self.migrations_dir}")
            return []

        migration_files = sorted([
            f for f in os.listdir(self.migrations_dir)
            if f.endswith('.sql')
        ])

        migrations = []
        for filename in migration_files:
            filepath = os.path.join(self.migrations_dir, filename)
            with open(filepath, 'r', encoding='utf-8') as f:
                sql_content = f.read()
            migrations.append((filename, sql_content))

        return migrations

    def migrate(self) -> dict:
        """Run pending migrations."""
        conn = self._get_connection()

        try:
            # Create migrations tracking table
            self._create_migrations_table(conn)

            # Get applied and pending migrations
            applied = self._get_applied_migrations(conn)
            all_migrations = self._get_pending_migrations()

            pending = [
                (name, sql) for name, sql in all_migrations
                if name not in applied
            ]

            if not pending:
                log.info("No pending migrations")
                return {
                    "status": "success",
                    "applied": 0,
                    "total": len(applied),
                    "message": "Database is up to date"
                }

            # Apply pending migrations
            applied_count = 0
            for migration_name, sql_content in pending:
                log.info(f"Applying migration: {migration_name}")

                try:
                    # Execute migration SQL
                    conn.executescript(sql_content)

                    # Record migration
                    conn.execute(
                        "INSERT INTO schema_migrations (migration_name) VALUES (?)",
                        (migration_name,)
                    )
                    conn.commit()

                    applied_count += 1
                    log.info(f"Successfully applied: {migration_name}")

                except Exception as e:
                    log.error(f"Failed to apply migration {migration_name}: {e}")
                    conn.rollback()
                    raise

            return {
                "status": "success",
                "applied": applied_count,
                "total": len(applied) + applied_count,
                "message": f"Applied {applied_count} migration(s)"
            }

        finally:
            conn.close()

    def rollback_last(self) -> dict:
        """Rollback last migration (not implemented - requires down migrations)."""
        raise NotImplementedError(
            "Rollback is not implemented. Please manually revert database changes."
        )

    def status(self) -> dict:
        """Get migration status."""
        conn = self._get_connection()

        try:
            self._create_migrations_table(conn)
            applied = self._get_applied_migrations(conn)
            all_migrations = self._get_pending_migrations()

            pending = [
                name for name, _ in all_migrations
                if name not in applied
            ]

            return {
                "status": "success",
                "applied": applied,
                "pending": pending,
                "total_applied": len(applied),
                "total_pending": len(pending)
            }

        finally:
            conn.close()


def run_migrations(db_path: str = None) -> dict:
    """Run all pending migrations."""
    migrator = DatabaseMigrator(db_path=db_path)
    return migrator.migrate()


def migration_status(db_path: str = None) -> dict:
    """Get migration status."""
    migrator = DatabaseMigrator(db_path=db_path)
    return migrator.status()


if __name__ == "__main__":
    # Run migrations
    result = run_migrations()
    print(f"Migration result: {result}")
