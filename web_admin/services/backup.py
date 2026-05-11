"""Backup service — SQLite online backup API."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class BackupService:
    def __init__(self, db_path: str, backup_dir: str = "user_data/backups") -> None:
        self._db_path = db_path
        self._backup_dir = backup_dir

    def create_backup(self) -> dict:
        """Create a backup using SQLite backup API. Returns {filename, size_bytes, created_at}."""
        Path(self._backup_dir).mkdir(parents=True, exist_ok=True)
        now = datetime.now(tz=timezone.utc)
        filename = f"web_admin_backup_{now.strftime('%Y%m%d_%H%M%S')}.db"
        dest_path = os.path.join(self._backup_dir, filename)
        src = sqlite3.connect(self._db_path)
        dst = sqlite3.connect(dest_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        return {
            "filename": filename,
            "size_bytes": os.path.getsize(dest_path),
            "created_at": now.isoformat(),
        }

    def list_backups(self) -> list[dict]:
        """List backup files with size and date."""
        if not os.path.isdir(self._backup_dir):
            return []
        results = []
        for name in sorted(os.listdir(self._backup_dir), reverse=True):
            if name.startswith("web_admin_backup_") and name.endswith(".db"):
                path = os.path.join(self._backup_dir, name)
                stat = os.stat(path)
                results.append({
                    "filename": name,
                    "size_bytes": stat.st_size,
                    "created_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                })
        return results
