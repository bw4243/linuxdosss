"""In-app message center service.

Provides CRUD for the ``web_admin_inapp_messages`` table and an
in-process SSE broadcaster for real-time delivery.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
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
        """Insert a message. user=None means broadcast to all users."""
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

        where = "(user = ? OR user IS NULL)"
        params: list = [user]

        if unread_only:
            where += " AND is_read = 0"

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
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    UPDATE web_admin_inapp_messages
                       SET is_read = 1, read_at = ?
                     WHERE id = ? AND (user = ? OR user IS NULL) AND is_read = 0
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
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    UPDATE web_admin_inapp_messages
                       SET is_read = 1, read_at = ?
                     WHERE (user = ? OR user IS NULL) AND is_read = 0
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
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    DELETE FROM web_admin_inapp_messages
                     WHERE id = ? AND (user = ? OR user IS NULL)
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


class SSEBroadcaster:
    """In-process pub/sub for SSE message delivery."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[asyncio.Queue]] = {}

    def subscribe(self, user: str) -> asyncio.Queue:
        """Register a new subscriber queue for a user."""
        queue: asyncio.Queue = asyncio.Queue(maxsize=64)
        if user not in self._subscribers:
            self._subscribers[user] = []
        self._subscribers[user].append(queue)
        return queue

    def unsubscribe(self, user: str, queue: asyncio.Queue) -> None:
        """Remove a subscriber queue."""
        if user in self._subscribers:
            try:
                self._subscribers[user].remove(queue)
            except ValueError:
                pass
            if not self._subscribers[user]:
                del self._subscribers[user]

    async def broadcast(self, user: Optional[str], data: dict) -> None:
        """Send data to a specific user or all users if user is None."""
        targets: list[asyncio.Queue] = []
        if user is None:
            # Broadcast to all connected users
            for queues in self._subscribers.values():
                targets.extend(queues)
        else:
            targets = list(self._subscribers.get(user, []))
            # Also send to the specific user if broadcasting
        for queue in targets:
            try:
                queue.put_nowait(data)
            except asyncio.QueueFull:
                # Drop message for slow consumers
                logger.debug("SSE queue full for subscriber, dropping message")


__all__ = ["InAppMessageService", "SSEBroadcaster"]
