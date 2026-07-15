"""In-app message center service.

Provides CRUD for the ``web_admin_inapp_messages`` table and an
in-process SSE broadcaster for real-time delivery.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


class InAppMessageService:
    """Synchronous SQLite-backed message store."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    def create_message(
        self,
        title: str,
        body: str,
        category: str = "hit",
        link: Optional[str] = None,
        user: Optional[str] = None,
    ) -> int:
        """Insert a single message row.

        ``user=None`` is kept for legacy broadcast rows; new broadcast delivery
        should use :meth:`create_broadcast_messages` so read/delete state is
        isolated per user.
        """
        now = datetime.now(tz=timezone.utc).isoformat()
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    INSERT INTO web_admin_inapp_messages
                        (user, title, body, category, link, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (user, title, body, category, link, now),
                )
                msg_id = cur.lastrowid or 0
                conn.execute("COMMIT")
                return msg_id
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("InAppMessageService: create failed (%s)", exc)
            return 0

    def create_broadcast_messages(
        self,
        title: str,
        body: str,
        category: str = "hit",
        link: Optional[str] = None,
    ) -> dict[str, dict]:
        """Create one message row per active user and return rows by username.

        The first UI-5 implementation stored broadcasts as a single
        ``user IS NULL`` row. That makes read/delete state global: one operator
        marking a broadcast as read marks it read for everyone. The message
        center is user-scoped, so broadcast delivery is materialized into
        per-user rows at creation time.
        """
        now = datetime.now(tz=timezone.utc).isoformat()
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("BEGIN IMMEDIATE")
                users = [
                    str(row["username"])
                    for row in conn.execute(
                        "SELECT username FROM users WHERE is_active = 1 ORDER BY id"
                    ).fetchall()
                ]
                created: dict[str, dict] = {}
                for username in users:
                    cur = conn.execute(
                        """
                        INSERT INTO web_admin_inapp_messages
                            (user, title, body, category, link, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (username, title, body, category, link, now),
                    )
                    msg_id = cur.lastrowid or 0
                    created[username] = {
                        "id": msg_id,
                        "user": username,
                        "title": title,
                        "body": body,
                        "category": category,
                        "link": link,
                        "is_read": False,
                        "created_at": now,
                        "read_at": None,
                    }
                conn.execute("COMMIT")
                return created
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
            logger.warning("InAppMessageService: create broadcast failed (%s)", exc)
            return {}

    def has_message_for_link(self, link: Optional[str]) -> bool:
        """Return True when any in-app message already exists for ``link``."""
        if not link:
            return False
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                row = conn.execute(
                    "SELECT 1 FROM web_admin_inapp_messages WHERE link = ? LIMIT 1",
                    (link,),
                ).fetchone()
                return row is not None
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("InAppMessageService: link lookup failed (%s)", exc)
            return False

    @staticmethod
    def _list_where(user: str, *, unread_only: bool = False) -> tuple[str, list]:
        where = "(user = ? OR user IS NULL)"
        params: list = [user]
        if unread_only:
            where += " AND is_read = 0"
        return where, params

    def list_messages(
        self,
        user: str,
        *,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """Get messages for a user (includes broadcasts where user IS NULL)."""
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))

        where, params = self._list_where(user, unread_only=unread_only)

        query = f"""
            SELECT id, user, title, body, category, link, is_read, created_at, read_at
              FROM web_admin_inapp_messages
             WHERE {where}
          ORDER BY created_at DESC
             LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])

        try:
            conn = sqlite3.connect(self._db_path)
            conn.row_factory = sqlite3.Row
            try:
                rows = conn.execute(query, params).fetchall()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("InAppMessageService: list failed (%s)", exc)
            return []

        return [
            {
                "id": row["id"],
                "user": row["user"],
                "title": row["title"],
                "body": row["body"],
                "category": row["category"],
                "link": row["link"],
                "is_read": bool(row["is_read"]),
                "created_at": row["created_at"],
                "read_at": row["read_at"],
            }
            for row in rows
        ]

    def count_messages(
        self,
        user: str,
        *,
        unread_only: bool = False,
    ) -> int:
        """Count messages for a user (includes broadcasts where user IS NULL)."""
        where, params = self._list_where(user, unread_only=unread_only)
        query = f"SELECT COUNT(*) FROM web_admin_inapp_messages WHERE {where}"
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                row = conn.execute(query, params).fetchone()
                return int(row[0]) if row else 0
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("InAppMessageService: count failed (%s)", exc)
            return 0

    def list_page(
        self,
        user: str,
        *,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """Return list rows and total from one SQLite read snapshot.

        A concurrent message create/delete between separate ``list`` and
        ``count`` connections used to yield impossible page contracts (for
        example an empty page with a total that still claimed a next page).
        """

        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        where, params = self._list_where(user, unread_only=unread_only)
        query = f"""
            SELECT id, user, title, body, category, link, is_read, created_at, read_at
              FROM web_admin_inapp_messages
             WHERE {where}
          ORDER BY created_at DESC
             LIMIT ? OFFSET ?
        """
        count_query = f"SELECT COUNT(*) FROM web_admin_inapp_messages WHERE {where}"
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            conn.row_factory = sqlite3.Row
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
            logger.warning("InAppMessageService: page query failed (%s)", exc)
            return [], 0

        messages = [
            {
                "id": row["id"],
                "user": row["user"],
                "title": row["title"],
                "body": row["body"],
                "category": row["category"],
                "link": row["link"],
                "is_read": bool(row["is_read"]),
                "created_at": row["created_at"],
                "read_at": row["read_at"],
            }
            for row in rows
        ]
        return messages, int(total_row[0]) if total_row else 0

    def unread_count(self, user: str) -> int:
        """Count unread messages for a user (including broadcasts)."""
        query = """
            SELECT COUNT(*) FROM web_admin_inapp_messages
             WHERE (user = ? OR user IS NULL) AND is_read = 0
        """
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                row = conn.execute(query, (user,)).fetchone()
                return int(row[0]) if row else 0
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("InAppMessageService: unread_count failed (%s)", exc)
            return 0

    def mark_read(self, message_id: int, user: str) -> bool:
        """Mark a single message as read. Returns True if updated."""
        now = datetime.now(tz=timezone.utc).isoformat()
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("BEGIN IMMEDIATE")
                message_id = self._materialize_legacy_broadcast(conn, message_id, user)
                cur = conn.execute(
                    """
                    UPDATE web_admin_inapp_messages
                       SET is_read = 1, read_at = ?
                     WHERE id = ? AND user = ? AND is_read = 0
                    """,
                    (now, message_id, user),
                )
                conn.execute("COMMIT")
                return cur.rowcount > 0
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("InAppMessageService: mark_read failed (%s)", exc)
            return False

    def mark_all_read(self, user: str) -> int:
        """Mark all unread messages as read for a user. Returns count updated."""
        now = datetime.now(tz=timezone.utc).isoformat()
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("BEGIN IMMEDIATE")
                self._materialize_all_legacy_broadcasts(conn, user)
                cur = conn.execute(
                    """
                    UPDATE web_admin_inapp_messages
                       SET is_read = 1, read_at = ?
                     WHERE user = ? AND is_read = 0
                    """,
                    (now, user),
                )
                conn.execute("COMMIT")
                return cur.rowcount
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("InAppMessageService: mark_all_read failed (%s)", exc)
            return 0

    def delete_message(self, message_id: int, user: str) -> bool:
        """Delete a message. Only the targeted user (or broadcast recipient) can delete."""
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("BEGIN IMMEDIATE")
                message_id = self._materialize_legacy_broadcast(conn, message_id, user)
                cur = conn.execute(
                    """
                    DELETE FROM web_admin_inapp_messages
                     WHERE id = ? AND user = ?
                    """,
                    (message_id, user),
                )
                conn.execute("COMMIT")
                return cur.rowcount > 0
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("InAppMessageService: delete failed (%s)", exc)
            return False

    @staticmethod
    def _active_users(conn: sqlite3.Connection) -> list[str]:
        rows = conn.execute(
            "SELECT username FROM users WHERE is_active = 1 ORDER BY id"
        ).fetchall()
        return [str(row["username"]) for row in rows]

    def _materialize_legacy_broadcast(
        self,
        conn: sqlite3.Connection,
        message_id: int,
        user: str,
    ) -> int:
        """Convert a legacy ``user IS NULL`` row into per-user rows.

        Returns the row id that belongs to ``user`` after materialization. If
        the row is already user-scoped or no row exists, the original id is
        returned so the caller's guarded UPDATE/DELETE can decide the outcome.
        """
        row = conn.execute(
            """
            SELECT id, user, title, body, category, link, is_read, created_at, read_at
              FROM web_admin_inapp_messages
             WHERE id = ?
            """,
            (message_id,),
        ).fetchone()
        if row is None or row["user"] is not None:
            return message_id

        users = self._active_users(conn)
        for username in users:
            if username == user:
                continue
            conn.execute(
                """
                INSERT INTO web_admin_inapp_messages
                    (user, title, body, category, link, is_read, created_at, read_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username,
                    row["title"],
                    row["body"],
                    row["category"],
                    row["link"],
                    row["is_read"],
                    row["created_at"],
                    row["read_at"],
                ),
            )
        conn.execute("UPDATE web_admin_inapp_messages SET user = ? WHERE id = ?", (user, message_id))
        return message_id

    def _materialize_all_legacy_broadcasts(
        self,
        conn: sqlite3.Connection,
        user: str,
    ) -> None:
        rows = conn.execute(
            "SELECT id FROM web_admin_inapp_messages WHERE user IS NULL"
        ).fetchall()
        for row in rows:
            self._materialize_legacy_broadcast(conn, int(row["id"]), user)


@dataclass(frozen=True)
class _Subscriber:
    user: str
    queue: asyncio.Queue
    loop: asyncio.AbstractEventLoop


class SSEBroadcaster:
    """In-process pub/sub for SSE message delivery."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[_Subscriber]] = {}
        self._lock = threading.RLock()

    def subscribe(self, user: str) -> asyncio.Queue:
        """Register a new subscriber queue for a user."""
        queue: asyncio.Queue = asyncio.Queue(maxsize=64)
        subscriber = _Subscriber(user=user, queue=queue, loop=asyncio.get_running_loop())
        with self._lock:
            if user not in self._subscribers:
                self._subscribers[user] = []
            self._subscribers[user].append(subscriber)
        return queue

    def unsubscribe(self, user: str, queue: asyncio.Queue) -> None:
        """Remove a subscriber queue."""
        with self._lock:
            if user not in self._subscribers:
                return
            self._subscribers[user] = [
                subscriber
                for subscriber in self._subscribers[user]
                if subscriber.queue is not queue
            ]
            if not self._subscribers[user]:
                del self._subscribers[user]

    async def broadcast(self, user: Optional[str], data: dict) -> None:
        """Send data to a specific user or all users if user is None."""
        self.publish(user, data)

    def publish(self, user: Optional[str], data: dict) -> None:
        """Thread-safe fire-and-forget publish used by sync watch runtime code."""
        targets: list[_Subscriber] = []
        with self._lock:
            subscribers_snapshot = {
                username: list(subscribers)
                for username, subscribers in self._subscribers.items()
            }
        if user is None:
            # Broadcast to all connected users
            for subscribers in subscribers_snapshot.values():
                targets.extend(subscribers)
        else:
            targets = list(subscribers_snapshot.get(user, []))
        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None
        for subscriber in targets:
            if subscriber.loop is current_loop:
                self._put_nowait(subscriber.queue, data)
            else:
                subscriber.loop.call_soon_threadsafe(self._put_nowait, subscriber.queue, data)

    @staticmethod
    def _put_nowait(queue: asyncio.Queue, data: dict) -> None:
        try:
            queue.put_nowait(data)
        except asyncio.QueueFull:
            # Drop message for slow consumers
            logger.debug("SSE queue full for subscriber, dropping message")

    def subscriber_count(self) -> int:
        """Return current subscriber count (test/diagnostic helper)."""
        with self._lock:
            return sum(len(subscribers) for subscribers in self._subscribers.values())


__all__ = ["InAppMessageService", "SSEBroadcaster"]
