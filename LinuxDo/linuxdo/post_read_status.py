"""Post read status management for LinuxDo monitor.

Tracks which posts have been read by which users.
"""

import logging
import sqlite3
from typing import List, Dict, Any, Optional

from .config import cfg

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class PostReadStatusManager:
    """Manages post read status for users."""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or cfg.db_path

    def _get_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def mark_as_read(self, user_id: int, post_id: int) -> bool:
        """Mark a post as read for a user.

        Args:
            user_id: User ID
            post_id: Post ID

        Returns:
            True if marked successfully
        """
        conn = self._get_connection()

        try:
            # Insert or update read status
            conn.execute(
                """
                INSERT INTO user_post_status (user_id, post_id, is_read, read_at)
                VALUES (?, ?, 1, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id, post_id) DO UPDATE SET
                    is_read = 1,
                    read_at = CURRENT_TIMESTAMP
                """,
                (user_id, post_id)
            )
            conn.commit()

            log.debug(f"Marked post {post_id} as read for user {user_id}")
            return True

        finally:
            conn.close()

    def mark_as_unread(self, user_id: int, post_id: int) -> bool:
        """Mark a post as unread for a user.

        Args:
            user_id: User ID
            post_id: Post ID

        Returns:
            True if marked successfully
        """
        conn = self._get_connection()

        try:
            conn.execute(
                """
                INSERT INTO user_post_status (user_id, post_id, is_read, read_at)
                VALUES (?, ?, 0, NULL)
                ON CONFLICT(user_id, post_id) DO UPDATE SET
                    is_read = 0,
                    read_at = NULL
                """,
                (user_id, post_id)
            )
            conn.commit()

            log.debug(f"Marked post {post_id} as unread for user {user_id}")
            return True

        finally:
            conn.close()

    def mark_all_as_read(self, user_id: int, post_ids: Optional[List[int]] = None) -> int:
        """Mark multiple posts as read for a user.

        Args:
            user_id: User ID
            post_ids: List of post IDs to mark (None = all posts)

        Returns:
            Number of posts marked
        """
        conn = self._get_connection()

        try:
            if post_ids is None:
                # Mark all posts as read
                cursor = conn.execute(
                    """
                    SELECT id FROM posts
                    WHERE status NOT IN ('error', 'filtered')
                    """
                )
                post_ids = [row['id'] for row in cursor.fetchall()]

            if not post_ids:
                return 0

            # Batch insert/update
            for post_id in post_ids:
                conn.execute(
                    """
                    INSERT INTO user_post_status (user_id, post_id, is_read, read_at)
                    VALUES (?, ?, 1, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id, post_id) DO UPDATE SET
                        is_read = 1,
                        read_at = CURRENT_TIMESTAMP
                    """,
                    (user_id, post_id)
                )

            conn.commit()

            log.info(f"Marked {len(post_ids)} posts as read for user {user_id}")
            return len(post_ids)

        finally:
            conn.close()

    def get_read_status(self, user_id: int, post_id: int) -> bool:
        """Check if a post has been read by a user.

        Args:
            user_id: User ID
            post_id: Post ID

        Returns:
            True if post has been read, False otherwise
        """
        conn = self._get_connection()

        try:
            cursor = conn.execute(
                """
                SELECT is_read FROM user_post_status
                WHERE user_id = ? AND post_id = ?
                """,
                (user_id, post_id)
            )
            row = cursor.fetchone()

            return row['is_read'] if row else False

        finally:
            conn.close()

    def get_unread_count(self, user_id: int, site: Optional[str] = None) -> int:
        """Get count of unread posts for a user.

        Args:
            user_id: User ID
            site: Optional site filter

        Returns:
            Number of unread posts
        """
        conn = self._get_connection()

        try:
            # Posts that are either:
            # 1. Not in user_post_status (never seen)
            # 2. In user_post_status with is_read = 0
            query = """
                SELECT COUNT(*) as count FROM posts p
                LEFT JOIN user_post_status ups ON p.id = ups.post_id AND ups.user_id = ?
                WHERE p.status NOT IN ('error', 'filtered')
                AND (ups.is_read IS NULL OR ups.is_read = 0)
            """
            params = [user_id]

            if site:
                query += " AND p.site = ?"
                params.append(site)

            cursor = conn.execute(query, params)
            row = cursor.fetchone()

            return row['count'] if row else 0

        finally:
            conn.close()

    def get_posts_with_read_status(
        self,
        user_id: int,
        limit: int = 50,
        offset: int = 0,
        site: Optional[str] = None,
        unread_only: bool = False
    ) -> Dict[str, Any]:
        """Get posts with read status for a user.

        Args:
            user_id: User ID
            limit: Number of posts to return
            offset: Offset for pagination
            site: Optional site filter
            unread_only: If True, only return unread posts

        Returns:
            Dict with posts and pagination info
        """
        conn = self._get_connection()

        try:
            # Build query
            query = """
                SELECT
                    p.*,
                    COALESCE(ups.is_read, 0) as is_read,
                    ups.read_at
                FROM posts p
                LEFT JOIN user_post_status ups ON p.id = ups.post_id AND ups.user_id = ?
                WHERE p.status NOT IN ('error', 'filtered')
            """
            params = [user_id]

            if unread_only:
                query += " AND (ups.is_read IS NULL OR ups.is_read = 0)"

            if site:
                query += " AND p.site = ?"
                params.append(site)

            # Get total count
            count_query = query.replace(
                "SELECT\n                    p.*,\n                    COALESCE(ups.is_read, 0) as is_read,\n                    ups.read_at\n                FROM",
                "SELECT COUNT(*) as total FROM"
            )
            cursor = conn.execute(count_query, params)
            total = cursor.fetchone()['total']

            # Get paginated results
            query += " ORDER BY p.created_at DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])

            cursor = conn.execute(query, params)
            rows = cursor.fetchall()

            posts = []
            for row in rows:
                posts.append({
                    "id": row['id'],
                    "topic_id": row['topic_id'],
                    "url": row['url'],
                    "title": row['title'],
                    "status": row['status'],
                    "site": row['site'],
                    "site_display": "LinuxDo" if row['site'] == "linuxdo" else "赚客吧" if row['site'] == "zuanke8" else row['site'],
                    "created_at": row['created_at'],
                    "processed_at": row['processed_at'],
                    "post_created_at": row['post_created_at'],
                    "author_user_id": row['author_user_id'],
                    "is_read": bool(row['is_read']),
                    "read_at": row['read_at'],
                    # Placeholder for score/reason (should be stored in posts table)
                    "score": 0.85,
                    "reason": "相关内容"
                })

            return {
                "posts": posts,
                "pagination": {
                    "total": total,
                    "limit": limit,
                    "offset": offset,
                    "has_more": (offset + limit) < total
                }
            }

        finally:
            conn.close()

    def get_read_stats(self, user_id: int) -> Dict[str, int]:
        """Get read statistics for a user.

        Args:
            user_id: User ID

        Returns:
            Dict with read/unread counts
        """
        conn = self._get_connection()

        try:
            # Total posts
            cursor = conn.execute(
                "SELECT COUNT(*) as total FROM posts WHERE status NOT IN ('error', 'filtered')"
            )
            total = cursor.fetchone()['total']

            # Read posts
            cursor = conn.execute(
                """
                SELECT COUNT(*) as read_count FROM user_post_status
                WHERE user_id = ? AND is_read = 1
                """,
                (user_id,)
            )
            read_count = cursor.fetchone()['read_count']

            # Unread = total - read
            unread_count = total - read_count

            return {
                "total": total,
                "read": read_count,
                "unread": unread_count
            }

        finally:
            conn.close()
