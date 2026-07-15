"""Audit log recorder + reader.

The middleware writes here for every non-readonly request to
``/admin/*`` or ``/watch/*``. ``GET / HEAD / OPTIONS`` are excluded
to keep the table focused on operator actions. Health endpoints are
also excluded.
"""

from __future__ import annotations

import logging
import queue
import sqlite3
import threading
import time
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


@dataclass(frozen=True)
class AuditRecord:
    user: Optional[str]
    role: Optional[str]
    method: str
    path: str
    target_kind: Optional[str]
    target_id: Optional[str]
    action: Optional[str]
    status_code: int
    before: Optional[str] = None
    after: Optional[str] = None
    payload: Optional[str] = None
    request_id: Optional[str] = None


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

    @staticmethod
    def _build_filters(
        *,
        user: Optional[str] = None,
        target_kind: Optional[str] = None,
        action: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> tuple[str, list]:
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
        return where_clause, params

    def query(
        self,
        *,
        user: Optional[str] = None,
        target_kind: Optional[str] = None,
        action: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[AuditRow]:
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        where_clause, params = self._build_filters(
            user=user,
            target_kind=target_kind,
            action=action,
            since=since,
            until=until,
        )
        query = f"""
            SELECT id, timestamp, user, role, method, path,
                   target_kind, target_id, action, before, after, status_code,
                   payload, request_id
              FROM web_admin_audit_log
              {where_clause}
          ORDER BY id DESC
             LIMIT ? OFFSET ?
        """
        query_params = list(params) + [limit, offset]
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                rows = conn.execute(query, query_params).fetchall()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("AuditLog: query failed (%s)", exc)
            return []
        return self._rows_to_audit_rows(rows)

    @staticmethod
    def _rows_to_audit_rows(rows: list[tuple]) -> List[AuditRow]:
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

    def query_page(
        self,
        *,
        user: Optional[str] = None,
        target_kind: Optional[str] = None,
        action: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[List[AuditRow], int]:
        """Return one page and its total from the same SQLite read snapshot."""

        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        where_clause, params = self._build_filters(
            user=user,
            target_kind=target_kind,
            action=action,
            since=since,
            until=until,
        )
        query = f"""
            SELECT id, timestamp, user, role, method, path,
                   target_kind, target_id, action, before, after, status_code,
                   payload, request_id
              FROM web_admin_audit_log
              {where_clause}
          ORDER BY id DESC
             LIMIT ? OFFSET ?
        """
        count_query = f"SELECT COUNT(*) FROM web_admin_audit_log {where_clause}"
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            try:
                conn.execute("BEGIN")
                rows = conn.execute(query, list(params) + [limit, offset]).fetchall()
                total_row = conn.execute(count_query, params).fetchone()
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    # The failed statement may already have ended the
                    # transaction. Preserve the original query error.
                    pass
                raise
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("AuditLog: page query failed (%s)", exc)
            return [], 0
        total = int(total_row[0]) if total_row else 0
        return self._rows_to_audit_rows(rows), total

    def count(
        self,
        *,
        user: Optional[str] = None,
        target_kind: Optional[str] = None,
        action: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> int:
        where_clause, params = self._build_filters(
            user=user,
            target_kind=target_kind,
            action=action,
            since=since,
            until=until,
        )
        query = f"SELECT COUNT(*) FROM web_admin_audit_log {where_clause}"
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                row = conn.execute(query, params).fetchone()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("AuditLog: count failed (%s)", exc)
            return 0
        return int(row[0]) if row else 0


class AuditLogQueue:
    """In-process async writer for audit rows.

    ``record`` only enqueues an immutable row and returns; the worker
    thread owns the blocking SQLite insert.  ``query`` drains first so
    tests and the admin UI can read their own recent writes
    deterministically without making write requests wait on SQLite.
    """

    def __init__(
        self,
        sink: AuditLog,
        *,
        maxsize: int = 1000,
        poll_interval_seconds: float = 0.01,
    ) -> None:
        self._sink = sink
        self._queue: queue.Queue[AuditRecord | None] = queue.Queue(maxsize=maxsize)
        self._poll_interval_seconds = poll_interval_seconds
        self._lock = threading.Lock()
        self._worker: Optional[threading.Thread] = None
        self._closed = False

    def start(self) -> None:
        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                return
            self._closed = False
            self._worker = threading.Thread(
                target=self._run,
                name="web-admin-audit-log",
                daemon=True,
            )
            self._worker.start()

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
        record = AuditRecord(
            user=user,
            role=role,
            method=method,
            path=path,
            target_kind=target_kind,
            target_id=target_id,
            action=action,
            status_code=int(status_code),
            before=before,
            after=after,
            payload=payload,
            request_id=request_id,
        )
        with self._lock:
            if self._closed:
                logger.warning("AuditLogQueue: dropping record after shutdown")
                return
            try:
                self._queue.put_nowait(record)
            except queue.Full:
                logger.warning("AuditLogQueue: queue full; dropping audit record path=%s", path)

    def query(
        self,
        *,
        user: Optional[str] = None,
        target_kind: Optional[str] = None,
        action: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[AuditRow]:
        self.drain(timeout=2.0)
        return self._sink.query(
            user=user,
            target_kind=target_kind,
            action=action,
            since=since,
            until=until,
            limit=limit,
            offset=offset,
        )

    def count(
        self,
        *,
        user: Optional[str] = None,
        target_kind: Optional[str] = None,
        action: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> int:
        self.drain(timeout=2.0)
        return self._sink.count(
            user=user,
            target_kind=target_kind,
            action=action,
            since=since,
            until=until,
        )

    def query_page(
        self,
        *,
        user: Optional[str] = None,
        target_kind: Optional[str] = None,
        action: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[List[AuditRow], int]:
        """Drain once, then delegate the page/total snapshot to the sink."""

        self.drain(timeout=2.0)
        return self._sink.query_page(
            user=user,
            target_kind=target_kind,
            action=action,
            since=since,
            until=until,
            limit=limit,
            offset=offset,
        )

    def drain(self, *, timeout: Optional[float] = 5.0) -> bool:
        """Best-effort wait until all currently queued records are written."""
        worker = self._worker
        if worker is None or not worker.is_alive():
            self._drain_synchronously()
            return True

        deadline = None if timeout is None else time.monotonic() + timeout
        while self._unfinished_count() > 0:
            if deadline is not None and time.monotonic() >= deadline:
                return False
            time.sleep(self._poll_interval_seconds)
        return True

    def shutdown(self, *, timeout: Optional[float] = 5.0) -> bool:
        with self._lock:
            worker = self._worker
            if worker is None or not worker.is_alive():
                self._closed = True
                self._drain_synchronously()
                self._worker = None
                return True
            self._closed = True

        try:
            if timeout is None:
                self._queue.put(None)
            else:
                self._queue.put(None, timeout=max(0.0, timeout))
        except queue.Full:
            logger.warning("AuditLogQueue: shutdown sentinel enqueue timed out")
            return False

        worker.join(timeout=timeout)
        if worker.is_alive():
            return False
        self._drain_synchronously()
        with self._lock:
            if self._worker is worker:
                self._worker = None
        return True

    def _run(self) -> None:
        while True:
            record = self._queue.get()
            try:
                if record is None:
                    return
                self._write(record)
            except Exception:  # noqa: BLE001 - audit must not crash process
                logger.exception("AuditLogQueue: worker failed")
            finally:
                self._queue.task_done()

    def _write(self, record: AuditRecord) -> None:
        self._sink.record(
            user=record.user,
            role=record.role,
            method=record.method,
            path=record.path,
            target_kind=record.target_kind,
            target_id=record.target_id,
            action=record.action,
            status_code=record.status_code,
            before=record.before,
            after=record.after,
            payload=record.payload,
            request_id=record.request_id,
        )

    def _drain_synchronously(self) -> None:
        while True:
            try:
                record = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                if record is not None:
                    self._write(record)
            finally:
                self._queue.task_done()

    def _unfinished_count(self) -> int:
        return int(getattr(self._queue, "unfinished_tasks", 0))


__all__ = ["AuditLog", "AuditLogQueue", "AuditRecord", "AuditRow"]
