"""Push log recorder + reader.

Records each Notifier.notify outcome (per-channel) into
``web_admin_push_log``. Test pushes from ``/admin/notifier/{channel}/test``
write rows with ``hit_id IS NULL``. Writes are synchronous +
best-effort: insert errors do not block business.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PushLogRow:
    id: int
    timestamp: str
    hit_id: Optional[int]
    channel: str
    status: str
    attempts: int
    error: Optional[str]
    payload_title: Optional[str]
    request_id: Optional[str]


class PushLog:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    def record(
        self,
        *,
        channel: str,
        status: str,
        attempts: int,
        error: Optional[str],
        payload_title: Optional[str],
        hit_id: Optional[int] = None,
        request_id: Optional[str] = None,
    ) -> None:
        if status not in ("delivered", "failed"):
            raise ValueError("status must be 'delivered' or 'failed'")
        now = datetime.now(tz=timezone.utc).isoformat()
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO web_admin_push_log (
                        timestamp, hit_id, channel, status,
                        attempts, error, payload_title, request_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (now, hit_id, channel, status, attempts, error, payload_title, request_id),
                )
                conn.execute("COMMIT")
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("PushLog: insert failed (%s)", exc)

    def list_recent(
        self,
        *,
        channel: Optional[str] = None,
        since: Optional[str] = None,
        limit: int = 50,
    ) -> List[PushLogRow]:
        limit = max(1, min(int(limit), 500))
        where = []
        params: list = []
        if channel:
            where.append("channel = ?")
            params.append(channel)
        if since:
            where.append("timestamp >= ?")
            params.append(since)
        where_clause = ("WHERE " + " AND ".join(where)) if where else ""
        params.append(limit)
        query = f"""
            SELECT id, timestamp, hit_id, channel, status,
                   attempts, error, payload_title, request_id
              FROM web_admin_push_log
              {where_clause}
          ORDER BY id DESC
             LIMIT ?
        """
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                rows = conn.execute(query, params).fetchall()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("PushLog: list_recent failed (%s)", exc)
            return []
        return [
            PushLogRow(
                id=int(r[0]),
                timestamp=str(r[1]),
                hit_id=None if r[2] is None else int(r[2]),
                channel=str(r[3]),
                status=str(r[4]),
                attempts=int(r[5] or 0),
                error=None if r[6] is None else str(r[6]),
                payload_title=None if r[7] is None else str(r[7]),
                request_id=None if r[8] is None else str(r[8]),
            )
            for r in rows
        ]


__all__ = ["PushLog", "PushLogRow"]
