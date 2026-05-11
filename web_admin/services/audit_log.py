"""Audit log recorder + reader.

The middleware writes here for every non-readonly request to
``/admin/*`` or ``/watch/*``. ``GET / HEAD / OPTIONS`` are excluded
to keep the table focused on operator actions. Health endpoints are
also excluded.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuditRow:
    id: int
    timestamp: str
    user: Optional[str]
    role: Optional[str]
    method: str
    path: str
    target_kind: Optional[str]
    target_id: Optional[str]
    action: Optional[str]
    before: Optional[str]
    after: Optional[str]
    status_code: int
    payload: Optional[str]
    request_id: Optional[str]


class AuditLog:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    def record(
        self,
        *,
        user: Optional[str],
        role: Optional[str],
        method: str,
        path: str,
        target_kind: Optional[str],
        target_id: Optional[str],
        action: Optional[str],
        status_code: int,
        before: Optional[str] = None,
        after: Optional[str] = None,
        payload: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> None:
        now = datetime.now(tz=timezone.utc).isoformat()
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO web_admin_audit_log (
                        timestamp, user, role, method, path,
                        target_kind, target_id, action, before, after, status_code,
                        payload, request_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        now, user, role, method, path,
                        target_kind, target_id, action, before, after,
                        int(status_code), payload, request_id,
                    ),
                )
                conn.execute("COMMIT")
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("AuditLog: insert failed (%s)", exc)

    def query(
        self,
        *,
        user: Optional[str] = None,
        target_kind: Optional[str] = None,
        action: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        limit: int = 100,
    ) -> List[AuditRow]:
        limit = max(1, min(int(limit), 500))
        where: List[str] = []
        params: list = []
        if user:
            where.append("user = ?")
            params.append(user)
        if target_kind:
            where.append("target_kind = ?")
            params.append(target_kind)
        if action:
            where.append("action = ?")
            params.append(action)
        if since:
            where.append("timestamp >= ?")
            params.append(since)
        if until:
            where.append("timestamp <= ?")
            params.append(until)
        where_clause = ("WHERE " + " AND ".join(where)) if where else ""
        params.append(limit)
        query = f"""
            SELECT id, timestamp, user, role, method, path,
                   target_kind, target_id, action, before, after, status_code,
                   payload, request_id
              FROM web_admin_audit_log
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
            logger.warning("AuditLog: query failed (%s)", exc)
            return []
        return [
            AuditRow(
                id=int(r[0]),
                timestamp=str(r[1]),
                user=None if r[2] is None else str(r[2]),
                role=None if r[3] is None else str(r[3]),
                method=str(r[4]),
                path=str(r[5]),
                target_kind=None if r[6] is None else str(r[6]),
                target_id=None if r[7] is None else str(r[7]),
                action=None if r[8] is None else str(r[8]),
                before=None if r[9] is None else str(r[9]),
                after=None if r[10] is None else str(r[10]),
                status_code=int(r[11]),
                payload=None if r[12] is None else str(r[12]),
                request_id=None if r[13] is None else str(r[13]),
            )
            for r in rows
        ]


__all__ = ["AuditLog", "AuditRow"]
