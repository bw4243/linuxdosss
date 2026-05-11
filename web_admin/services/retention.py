"""Retention service — delete old rows from watch/admin tables."""

from __future__ import annotations

import sqlite3


class RetentionService:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    def run(self, *, runs_days: int = 90, hits_days: int = 180, audit_days: int = 365, cache_days: int = 7) -> dict:
        """Delete old rows. Returns {table: deleted_count}."""
        conn = sqlite3.connect(self._db_path)
        try:
            result = {}
            for table, col, days in [
                ("watch_runs", "run_at", runs_days),
                ("watch_hits", "last_seen_at", hits_days),
                ("web_admin_audit_log", "timestamp", audit_days),
            ]:
                conn.execute(f"DELETE FROM {table} WHERE {col} < datetime('now', '-{days} days')")
                result[table] = conn.execute("SELECT changes()").fetchone()[0]
            # Cache uses expires_at directly
            conn.execute("DELETE FROM web_admin_llm_cache WHERE expires_at < datetime('now')")
            result["web_admin_llm_cache"] = conn.execute("SELECT changes()").fetchone()[0]
            conn.commit()
        finally:
            conn.close()
        return result
