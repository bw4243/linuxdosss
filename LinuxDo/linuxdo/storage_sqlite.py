"""SQLite storage implementation.

This module provides a SQLite-based implementation of the BaseStorage interface.
Optimized for local development and small to medium deployments.
"""
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from queue import Queue, Empty
from typing import Iterable, List, Optional, Tuple, Generator, Dict, Any

from .storage_base import BaseStorage, Post, ConnectionError, OperationError
from .config import cfg
from .validators import sanitize_title, validate_url, validate_post_status, ValidationError


try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


# SQLite-specific schema with optimized indexes
DDL = """
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  topic_id INTEGER,
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  status TEXT NOT NULL,
  site TEXT NOT NULL DEFAULT 'linuxdo',
  post_created_at DATETIME,
  author_user_id INTEGER,
  ai_reply_status TEXT,
  ai_reply_content TEXT,
  ai_reply_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  processed_at DATETIME
);

-- Composite indexes for common query patterns (most selective first)
CREATE UNIQUE INDEX IF NOT EXISTS idx_posts_site_url ON posts(site, url);
CREATE INDEX IF NOT EXISTS idx_posts_site_status ON posts(site, status) WHERE status = 'new';
CREATE INDEX IF NOT EXISTS idx_posts_status_ai_reply ON posts(status, ai_reply_status) WHERE status = 'notified' AND ai_reply_status IS NULL;
CREATE INDEX IF NOT EXISTS idx_posts_site_topic_id ON posts(site, topic_id) WHERE topic_id IS NOT NULL;

-- Single column indexes for less common queries
CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status);
CREATE INDEX IF NOT EXISTS idx_posts_created_at_desc ON posts(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_posts_topic_id ON posts(topic_id);
CREATE INDEX IF NOT EXISTS idx_posts_post_created_at ON posts(post_created_at);
CREATE INDEX IF NOT EXISTS idx_posts_author_user_id ON posts(author_user_id);
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_status ON posts(ai_reply_status);

-- Covering index for AI reply queries (includes all needed columns)
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_covering ON posts(status, ai_reply_status, id, url, title, topic_id)
  WHERE status = 'notified' AND ai_reply_status IS NULL AND topic_id IS NOT NULL;
"""


class ConnectionPool:
    """SQLite connection pool for thread safety and performance."""

    def __init__(self, db_path: str, pool_size: int = 5):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool: Queue[sqlite3.Connection] = Queue(maxsize=pool_size)
        self._lock = threading.Lock()
        self._initialized = False

    def _create_connection(self) -> sqlite3.Connection:
        """Create a new SQLite connection with optimizations."""
        Path(os.path.dirname(self.db_path) or ".").mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA temp_store=MEMORY;")
            conn.execute("PRAGMA mmap_size=268435456;")  # 256MB
            conn.row_factory = sqlite3.Row
            return conn
        except sqlite3.Error as e:
            raise ConnectionError(f"Failed to create SQLite connection: {e}")

    def _initialize_pool(self) -> None:
        """Initialize the connection pool."""
        with self._lock:
            if self._initialized:
                return

            for _ in range(self.pool_size):
                conn = self._create_connection()
                self._pool.put(conn)

            self._initialized = True
            log.info(f"SQLite connection pool initialized with {self.pool_size} connections")

    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Get a connection from the pool with automatic return."""
        if not self._initialized:
            self._initialize_pool()

        conn = None
        try:
            # Try to get a connection with timeout
            conn = self._pool.get(timeout=30)
            yield conn
        except Empty:
            # Pool exhausted, create a temporary connection
            log.warning("Connection pool exhausted, creating temporary connection")
            conn = self._create_connection()
            yield conn
        finally:
            if conn:
                try:
                    # Return connection to pool if pool not full
                    self._pool.put_nowait(conn)
                except Exception:
                    # Pool is full or other error, close the connection
                    try:
                        conn.close()
                    except Exception as close_error:
                        log.warning(f"Failed to close connection: {close_error}")

    def close_all(self) -> None:
        """Close all connections in the pool."""
        while not self._pool.empty():
            try:
                conn = self._pool.get_nowait()
                conn.close()
            except Empty:
                break
        log.info("All SQLite connections closed")


class SQLiteStorage(BaseStorage):
    """SQLite implementation of BaseStorage interface."""

    def __init__(self, db_path: Optional[str] = None, pool_size: int = 5):
        """Initialize SQLite storage.
        
        Args:
            db_path: Path to SQLite database file (default: from config)
            pool_size: Size of connection pool (default: 5)
        """
        self.db_path = db_path or cfg.db_path
        self._pool = ConnectionPool(self.db_path, pool_size)
        log.info(f"SQLiteStorage initialized with database: {self.db_path}")

    @contextmanager
    def _get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Get a database connection from the pool."""
        with self._pool.get_connection() as conn:
            yield conn

    def init_db(self) -> None:
        """Initialize SQLite database schema."""
        with self._get_connection() as conn:
            try:
                conn.executescript(DDL)
                conn.commit()
                log.info("SQLite database initialized", db_path=self.db_path)
            except sqlite3.Error as e:
                raise OperationError(f"Failed to initialize database: {e}")

    def upsert_new_posts(self, posts: Iterable[Post]) -> int:
        """Insert new posts using batch processing with validation."""
        posts_list = list(posts)
        if not posts_list:
            return 0

        # Validate and sanitize posts
        validated_posts = []
        allowed_domains = ['linux.do', 'zuanke8.com', 'www.zuanke8.com', 'hxm5.com', 'www.hxm5.com']
        
        for post in posts_list:
            try:
                sanitized_title = sanitize_title(post.title)
                validated_url = validate_url(post.url, allowed_domains=allowed_domains)
                validated_status = validate_post_status(post.status)
                validated_posts.append((
                    post.topic_id,
                    validated_url,
                    sanitized_title,
                    validated_status,
                    post.site,
                    post.post_created_at,
                    post.author_user_id,
                    post.ai_reply_status,
                    post.ai_reply_content,
                    post.ai_reply_at
                ))
            except ValidationError as e:
                log.warning(f"Skipping invalid post: {e}")
                continue

        if not validated_posts:
            log.warning("No valid posts to insert after validation")
            return 0

        with self._get_connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                initial_count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]

                conn.executemany(
                    "INSERT OR IGNORE INTO posts(topic_id, url, title, status, site, post_created_at, "
                    "author_user_id, ai_reply_status, ai_reply_content, ai_reply_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    validated_posts
                )

                final_count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
                inserted = final_count - initial_count

                conn.commit()
                log.debug(f"Batch inserted {inserted} new posts")
                return inserted

            except sqlite3.Error as e:
                conn.rollback()
                log.exception(f"Failed to batch insert posts: {e}")
                return 0

    def fetch_new_posts(self, limit: Optional[int] = None) -> List[Tuple[int, str, str]]:
        """Fetch posts with status='new'."""
        sql = "SELECT id, url, title FROM posts WHERE status='new' ORDER BY id DESC"
        params = []

        if limit and limit > 0:
            sql += " LIMIT ?"
            params.append(int(limit))

        with self._get_connection() as conn:
            try:
                cur = conn.execute(sql, params)
                rows = cur.fetchall()
                return [(int(r["id"]), str(r["url"]), str(r["title"])) for r in rows]
            except sqlite3.Error as e:
                log.exception(f"Failed to fetch new posts: {e}")
                return []

    def update_status(self, post_id: int, status: str) -> bool:
        """Update post status by ID."""
        try:
            validated_status = validate_post_status(status)
        except ValidationError as e:
            log.error(f"Status validation failed: {e}")
            return False

        if not isinstance(post_id, int) or post_id <= 0:
            log.error(f"Invalid post_id: {post_id}")
            return False

        with self._get_connection() as conn:
            try:
                cursor = conn.execute(
                    "UPDATE posts SET status=?, processed_at=CURRENT_TIMESTAMP WHERE id=?",
                    (validated_status, post_id),
                )
                conn.commit()

                if cursor.rowcount == 0:
                    log.warning(f"No post found with id {post_id}")
                    return False

                log.debug(f"Updated post {post_id} status to '{validated_status}'")
                return True

            except sqlite3.Error as e:
                log.exception(f"Failed to update post {post_id} status: {e}")
                return False

    def update_status_by_url(self, url: str, status: str, site: Optional[str] = None) -> bool:
        """Update post status by URL."""
        try:
            validated_status = validate_post_status(status)
            allowed_domains = ['linux.do', 'zuanke8.com', 'www.zuanke8.com', 'hxm5.com', 'www.hxm5.com']
            validated_url = validate_url(url, allowed_domains=allowed_domains)
        except ValidationError as e:
            log.error(f"Validation failed: {e}")
            return False

        with self._get_connection() as conn:
            try:
                if site:
                    cursor = conn.execute(
                        "UPDATE posts SET status=?, processed_at=CURRENT_TIMESTAMP WHERE site=? AND url=?",
                        (validated_status, site, validated_url),
                    )
                else:
                    cursor = conn.execute(
                        "UPDATE posts SET status=?, processed_at=CURRENT_TIMESTAMP WHERE url=?",
                        (validated_status, validated_url),
                    )
                conn.commit()

                if cursor.rowcount == 0:
                    log.warning(f"No post found with url {url}")
                    return False

                log.debug(f"Updated post with url {url} status to '{validated_status}'")
                return True

            except sqlite3.Error as e:
                log.exception(f"Failed to update post with url {url}: {e}")
                return False

    def batch_update_status(self, post_updates: List[Tuple[int, str]]) -> int:
        """Batch update multiple post statuses."""
        if not post_updates:
            return 0

        # Validate all statuses first
        valid_statuses = {'new', 'notified', 'filtered', 'error'}
        for post_id, status in post_updates:
            if status not in valid_statuses:
                log.error(f"Invalid status '{status}' for post {post_id}")
                return 0

        with self._get_connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                update_data = [(status, post_id) for post_id, status in post_updates]
                before_changes = conn.total_changes
                
                conn.executemany(
                    "UPDATE posts SET status=?, processed_at=CURRENT_TIMESTAMP WHERE id=?",
                    update_data
                )

                conn.commit()
                updated_count = max(0, conn.total_changes - before_changes)
                log.debug(f"Batch updated {updated_count} post statuses")
                return updated_count

            except sqlite3.Error as e:
                conn.rollback()
                log.exception(f"Failed to batch update post statuses: {e}")
                return 0

    def cleanup_old_posts(self, days_old: int = 30) -> int:
        """Clean up old processed posts."""
        with self._get_connection() as conn:
            try:
                cursor = conn.execute(
                    "DELETE FROM posts WHERE status IN ('notified', 'filtered', 'error') "
                    "AND datetime(processed_at) < datetime('now', '-' || ? || ' days')",
                    (days_old,)
                )
                conn.commit()
                deleted_count = cursor.rowcount
                if deleted_count > 0:
                    log.info(f"Cleaned up {deleted_count} old posts")
                return deleted_count
            except sqlite3.Error as e:
                log.exception(f"Failed to cleanup old posts: {e}")
                return 0

    def update_ai_reply_status(
        self, 
        post_id: int, 
        ai_reply_status: str, 
        ai_reply_content: Optional[str] = None
    ) -> bool:
        """Update AI reply status and content."""
        valid_ai_statuses = {'pending', 'replied', 'skipped', 'failed'}
        if ai_reply_status not in valid_ai_statuses:
            log.error(f"Invalid AI reply status: {ai_reply_status}")
            return False

        if not isinstance(post_id, int) or post_id <= 0:
            log.error(f"Invalid post_id: {post_id}")
            return False

        with self._get_connection() as conn:
            try:
                cursor = conn.execute(
                    "UPDATE posts SET ai_reply_status=?, ai_reply_content=?, "
                    "ai_reply_at=CURRENT_TIMESTAMP WHERE id=?",
                    (ai_reply_status, ai_reply_content, post_id),
                )
                conn.commit()

                if cursor.rowcount == 0:
                    log.warning(f"No post found with id {post_id}")
                    return False

                log.debug(f"Updated post {post_id} AI reply status to '{ai_reply_status}'")
                return True

            except sqlite3.Error as e:
                log.exception(f"Failed to update AI reply status: {e}")
                return False

    def fetch_posts_for_ai_reply(
        self, 
        limit: Optional[int] = None
    ) -> List[Tuple[int, str, str, int, Optional[int]]]:
        """Fetch posts eligible for AI reply."""
        sql = """
        SELECT id, url, title, topic_id, author_user_id 
        FROM posts 
        WHERE status='notified' AND ai_reply_status IS NULL AND topic_id IS NOT NULL
        ORDER BY id DESC
        """
        params = []

        if limit and limit > 0:
            sql += " LIMIT ?"
            params.append(int(limit))

        with self._get_connection() as conn:
            try:
                cur = conn.execute(sql, params)
                rows = cur.fetchall()
                return [
                    (
                        int(r["id"]), 
                        str(r["url"]), 
                        str(r["title"]), 
                        int(r["topic_id"]),
                        int(r["author_user_id"]) if r["author_user_id"] is not None else None
                    ) 
                    for r in rows
                ]
            except sqlite3.Error as e:
                log.exception(f"Failed to fetch posts for AI reply: {e}")
                return []

    def get_ai_reply_stats(self) -> Dict[str, int]:
        """Get AI reply statistics."""
        with self._get_connection() as conn:
            try:
                stats = {}
                
                # Count by AI reply status
                cur = conn.execute("""
                    SELECT ai_reply_status, COUNT(*) as count 
                    FROM posts 
                    WHERE ai_reply_status IS NOT NULL 
                    GROUP BY ai_reply_status
                """)
                for row in cur.fetchall():
                    stats[row["ai_reply_status"]] = row["count"]
                
                # Count eligible posts
                cur = conn.execute("""
                    SELECT COUNT(*) as count 
                    FROM posts 
                    WHERE status='notified' AND ai_reply_status IS NULL AND topic_id IS NOT NULL
                """)
                stats["eligible_for_ai_reply"] = cur.fetchone()["count"]
                
                return stats
            except sqlite3.Error as e:
                log.exception(f"Failed to get AI reply stats: {e}")
                return {}

    def check_post_exists(self, site: str, post_id: str) -> bool:
        """Check if a post exists."""
        with self._get_connection() as conn:
            try:
                # Check by URL pattern
                cur = conn.execute(
                    "SELECT 1 FROM posts WHERE site=? AND (url LIKE ? OR url LIKE ?) LIMIT 1",
                    (site, f"%{post_id}%", f"%thread-{post_id}%")
                )
                if cur.fetchone():
                    return True
                
                # Check by topic_id if numeric
                try:
                    topic_id = int(post_id)
                    cur = conn.execute(
                        "SELECT 1 FROM posts WHERE site=? AND topic_id=? LIMIT 1",
                        (site, topic_id)
                    )
                    return cur.fetchone() is not None
                except ValueError:
                    return False
                
            except sqlite3.Error as e:
                log.exception(f"Failed to check post existence: {e}")
                return False

    def get_site_stats(self, site: str) -> Dict[str, Any]:
        """Get statistics for a specific site."""
        with self._get_connection() as conn:
            try:
                stats = {}
                
                # Total posts
                cur = conn.execute("SELECT COUNT(*) as count FROM posts WHERE site=?", (site,))
                stats["total_posts"] = cur.fetchone()["count"]
                
                # Posts by status
                cur = conn.execute("""
                    SELECT status, COUNT(*) as count 
                    FROM posts 
                    WHERE site=? 
                    GROUP BY status
                """, (site,))
                stats["by_status"] = {row["status"]: row["count"] for row in cur.fetchall()}
                
                # Recent posts (24h)
                cur = conn.execute("""
                    SELECT COUNT(*) as count 
                    FROM posts 
                    WHERE site=? AND created_at > datetime('now', '-1 day')
                """, (site,))
                stats["recent_posts_24h"] = cur.fetchone()["count"]
                
                return stats
            except sqlite3.Error as e:
                log.exception(f"Failed to get site stats: {e}")
                return {}

    def fetch_new_posts_by_site(
        self, 
        site: str, 
        limit: Optional[int] = None
    ) -> List[Tuple[int, str, str]]:
        """Fetch new posts for a specific site."""
        sql = "SELECT id, url, title FROM posts WHERE site=? AND status='new' ORDER BY id DESC"
        params = [site]

        if limit and limit > 0:
            sql += " LIMIT ?"
            params.append(int(limit))

        with self._get_connection() as conn:
            try:
                cur = conn.execute(sql, params)
                rows = cur.fetchall()
                return [(int(r["id"]), str(r["url"]), str(r["title"])) for r in rows]
            except sqlite3.Error as e:
                log.exception(f"Failed to fetch new posts for site {site}: {e}")
                return []

    def analyze_database_performance(self) -> Dict[str, Any]:
        """Analyze database performance."""
        with self._get_connection() as conn:
            try:
                analysis = {
                    "database_size_mb": 0,
                    "table_stats": {},
                    "index_usage": [],
                    "recommendations": []
                }

                # Get database size
                db_path = Path(self.db_path)
                if db_path.exists():
                    analysis["database_size_mb"] = db_path.stat().st_size / (1024 * 1024)

                # Table statistics
                cursor = conn.execute("SELECT COUNT(*) as total FROM posts")
                total_posts = cursor.fetchone()[0]
                analysis["table_stats"]["total_posts"] = total_posts

                # Posts by status
                cursor = conn.execute("""
                    SELECT status, COUNT(*) as count
                    FROM posts
                    GROUP BY status
                """)
                analysis["table_stats"]["by_status"] = {
                    row["status"]: row["count"] for row in cursor.fetchall()
                }

                # Index usage
                cursor = conn.execute("PRAGMA index_list('posts')")
                indexes = cursor.fetchall()
                analysis["index_usage"] = [
                    {"name": idx["name"], "unique": idx["unique"]}
                    for idx in indexes
                ]

                # Recommendations
                if total_posts > 100000:
                    analysis["recommendations"].append(
                        "Database has >100k posts. Consider running VACUUM."
                    )

                status_counts = analysis["table_stats"]["by_status"]
                if status_counts.get("notified", 0) + status_counts.get("filtered", 0) > 50000:
                    analysis["recommendations"].append(
                        "Consider cleaning up old processed posts."
                    )

                # Check fragmentation
                cursor = conn.execute("PRAGMA freelist_count")
                freelist = cursor.fetchone()[0]
                if freelist > 1000:
                    analysis["recommendations"].append(
                        f"Database has {freelist} free pages. Run VACUUM to defragment."
                    )

                return analysis

            except Exception as e:
                log.exception(f"Failed to analyze database: {e}")
                return {"error": str(e)}

    def optimize_database(self) -> Dict[str, Any]:
        """Run database optimization operations."""
        results = {
            "vacuum_executed": False,
            "analyze_executed": False,
            "errors": []
        }

        with self._get_connection() as conn:
            try:
                # Run ANALYZE
                log.info("Running ANALYZE...")
                conn.execute("ANALYZE")
                results["analyze_executed"] = True

                # Run VACUUM
                log.info("Running VACUUM...")
                conn.execute("VACUUM")
                results["vacuum_executed"] = True

                log.info("Database optimization completed")

            except Exception as e:
                error_msg = f"Database optimization failed: {e}"
                log.exception(error_msg)
                results["errors"].append(error_msg)

        return results

    def close(self) -> None:
        """Close all database connections."""
        self._pool.close_all()
        log.info("SQLiteStorage closed")
