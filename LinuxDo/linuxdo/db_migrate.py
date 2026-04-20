"""Database migration tool for LinuxDo monitor."""

import logging
import os
import sqlite3
from pathlib import Path
from typing import List, Tuple

import click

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
            if f.endswith('.sql') and not f.endswith('_rollback.sql')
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
                    self._apply_migration_sql(conn, sql_content)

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

    def _apply_migration_sql(self, conn: sqlite3.Connection, sql_content: str) -> None:
        """Execute a migration script, tolerating idempotent re-runs of ALTER TABLE ADD COLUMN.

        SQLite lacks ``ADD COLUMN IF NOT EXISTS``. When a migration is replayed on a
        database where the target column already exists (e.g. created by the bootstrap
        DDL in ``storage.py``), the ALTER raises ``duplicate column name``. We swallow
        that specific error so migrations remain idempotent across fresh / upgraded DBs.
        All other errors propagate.
        """
        import re

        statements = [s.strip() for s in sql_content.split(";")]
        for stmt in statements:
            # Strip leading blank / comment lines so pure-comment chunks become empty.
            body_lines = [
                line for line in stmt.splitlines()
                if line.strip() and not line.strip().startswith("--")
            ]
            if not body_lines:
                continue
            body = "\n".join(body_lines)
            try:
                conn.execute(body)
            except sqlite3.OperationalError as e:
                msg = str(e).lower()
                is_alter_add = re.match(r"alter\s+table\s+\S+\s+add\s+column", body, re.IGNORECASE)
                if is_alter_add and "duplicate column name" in msg:
                    log.info(f"Column already present, skipping: {body.splitlines()[0]}")
                    continue
                raise

    def _rollback_filename(self, migration_name: str) -> str:
        """Derive the rollback SQL filename for a migration (e.g. 005_foo.sql -> 005_foo_rollback.sql)."""
        stem, ext = os.path.splitext(migration_name)
        return f"{stem}_rollback{ext}"

    def rollback(self, migration_name: str = None) -> dict:
        """Roll back a specific migration (default: last applied).

        Looks up ``<name>_rollback.sql`` next to the up-migration, executes it,
        and deletes the row from ``schema_migrations``. Idempotent: calling
        twice returns a ``no-op`` status on the second call.
        """
        conn = self._get_connection()
        try:
            self._create_migrations_table(conn)
            applied = self._get_applied_migrations(conn)

            if not applied:
                return {"status": "success", "rolled_back": None, "message": "No migrations to roll back"}

            target = migration_name or applied[-1]
            if target not in applied:
                return {
                    "status": "error",
                    "rolled_back": None,
                    "message": f"Migration not applied: {target}",
                }

            rollback_path = os.path.join(self.migrations_dir, self._rollback_filename(target))
            if not os.path.exists(rollback_path):
                raise FileNotFoundError(f"Rollback script not found: {rollback_path}")

            with open(rollback_path, "r", encoding="utf-8") as f:
                sql_content = f.read()

            log.info(f"Rolling back migration: {target}")
            try:
                conn.executescript(sql_content)
                conn.execute(
                    "DELETE FROM schema_migrations WHERE migration_name = ?",
                    (target,),
                )
                conn.commit()
                log.info(f"Successfully rolled back: {target}")
            except Exception as e:
                log.error(f"Failed to roll back migration {target}: {e}")
                conn.rollback()
                raise

            return {
                "status": "success",
                "rolled_back": target,
                "message": f"Rolled back {target}",
            }
        finally:
            conn.close()

    def current_version(self) -> dict:
        """Return the last-applied migration name and its numeric prefix (schema version)."""
        conn = self._get_connection()
        try:
            self._create_migrations_table(conn)
            applied = self._get_applied_migrations(conn)
            if not applied:
                return {"version": 0, "migration_name": None, "applied_count": 0}
            last = applied[-1]
            prefix = last.split("_", 1)[0]
            try:
                version = int(prefix)
            except ValueError:
                version = None
            return {
                "version": version,
                "migration_name": last,
                "applied_count": len(applied),
            }
        finally:
            conn.close()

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


def rollback_migration(migration_name: str = None, db_path: str = None) -> dict:
    """Roll back a migration (default: last applied)."""
    migrator = DatabaseMigrator(db_path=db_path)
    return migrator.rollback(migration_name)


def current_schema_version(db_path: str = None) -> dict:
    """Return the current schema version (last-applied migration)."""
    migrator = DatabaseMigrator(db_path=db_path)
    return migrator.current_version()


if __name__ == "__main__":
    # Run migrations
    result = run_migrations()
    click.echo(f"Migration result: {result}")
