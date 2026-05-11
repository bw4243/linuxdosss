"""Refresh token session store (SQLite thin layer)."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Session:
    id: str
    user_id: int
    refresh_token_hash: str
    device_label: Optional[str]
    created_at: str
    last_used_at: str
    expires_at: str
    revoked_at: Optional[str]
    rotated_from: Optional[str]


def _row_to_session(row: tuple) -> Session:
    return Session(
        id=row[0],
        user_id=row[1],
        refresh_token_hash=row[2],
        device_label=row[3],
        created_at=row[4],
        last_used_at=row[5],
        expires_at=row[6],
        revoked_at=row[7],
        rotated_from=row[8],
    )


class SessionStore:
    """CRUD for web_admin_sessions table."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    def create(
        self,
        session_id: str,
        user_id: int,
        refresh_token_hash: str,
        expires_at: str,
        device_label: Optional[str] = None,
        rotated_from: Optional[str] = None,
    ) -> Session:
        now = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self._db_path)
        conn.execute(
            """INSERT INTO web_admin_sessions
               (id, user_id, refresh_token_hash, device_label, created_at, last_used_at, expires_at, revoked_at, rotated_from)
               VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)""",
            (session_id, user_id, refresh_token_hash, device_label, now, now, expires_at, rotated_from),
        )
        conn.commit()
        conn.close()
        return Session(
            id=session_id,
            user_id=user_id,
            refresh_token_hash=refresh_token_hash,
            device_label=device_label,
            created_at=now,
            last_used_at=now,
            expires_at=expires_at,
            revoked_at=None,
            rotated_from=rotated_from,
        )

    def get_by_hash(self, token_hash: str) -> Optional[Session]:
        conn = sqlite3.connect(self._db_path)
        cur = conn.execute(
            "SELECT id, user_id, refresh_token_hash, device_label, created_at, last_used_at, expires_at, revoked_at, rotated_from "
            "FROM web_admin_sessions WHERE refresh_token_hash = ?",
            (token_hash,),
        )
        row = cur.fetchone()
        conn.close()
        return _row_to_session(row) if row else None

    def get_by_id(self, session_id: str) -> Optional[Session]:
        conn = sqlite3.connect(self._db_path)
        cur = conn.execute(
            "SELECT id, user_id, refresh_token_hash, device_label, created_at, last_used_at, expires_at, revoked_at, rotated_from "
            "FROM web_admin_sessions WHERE id = ?",
            (session_id,),
        )
        row = cur.fetchone()
        conn.close()
        return _row_to_session(row) if row else None

    def touch(self, session_id: str) -> None:
        """Update last_used_at."""
        now = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self._db_path)
        conn.execute(
            "UPDATE web_admin_sessions SET last_used_at = ? WHERE id = ?",
            (now, session_id),
        )
        conn.commit()
        conn.close()

    def revoke(self, session_id: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self._db_path)
        cur = conn.execute(
            "UPDATE web_admin_sessions SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
            (now, session_id),
        )
        conn.commit()
        changed = cur.rowcount > 0
        conn.close()
        return changed

    def revoke_all_user(self, user_id: int) -> int:
        now = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self._db_path)
        cur = conn.execute(
            "UPDATE web_admin_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
            (now, user_id),
        )
        conn.commit()
        count = cur.rowcount
        conn.close()
        return count

    def list_by_user(self, user_id: int, active_only: bool = True) -> list[Session]:
        conn = sqlite3.connect(self._db_path)
        now = datetime.now(timezone.utc).isoformat()
        if active_only:
            cur = conn.execute(
                "SELECT id, user_id, refresh_token_hash, device_label, created_at, last_used_at, expires_at, revoked_at, rotated_from "
                "FROM web_admin_sessions WHERE user_id = ? AND revoked_at IS NULL AND expires_at > ? "
                "ORDER BY last_used_at DESC",
                (user_id, now),
            )
        else:
            cur = conn.execute(
                "SELECT id, user_id, refresh_token_hash, device_label, created_at, last_used_at, expires_at, revoked_at, rotated_from "
                "FROM web_admin_sessions WHERE user_id = ? ORDER BY last_used_at DESC",
                (user_id,),
            )
        rows = cur.fetchall()
        conn.close()
        return [_row_to_session(r) for r in rows]

    def cleanup_expired(self) -> int:
        now = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self._db_path)
        cur = conn.execute(
            "DELETE FROM web_admin_sessions WHERE expires_at < ? AND revoked_at IS NOT NULL",
            (now,),
        )
        conn.commit()
        count = cur.rowcount
        conn.close()
        return count

    def count_active(self) -> int:
        now = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self._db_path)
        cur = conn.execute(
            "SELECT COUNT(*) FROM web_admin_sessions WHERE revoked_at IS NULL AND expires_at > ?",
            (now,),
        )
        count = cur.fetchone()[0]
        conn.close()
        return count
