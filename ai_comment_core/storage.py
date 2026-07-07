import logging
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from queue import Queue, Empty
from typing import Iterable, List, Optional, Tuple, Generator, Dict, Any

from .config import cfg
from .validators import sanitize_title, validate_url, validate_post_status, ValidationError


try:
    from .structured_logging import get_logger, log_database_operation
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)
    log_database_operation = None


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
    """Simple SQLite connection pool for thread safety and performance."""

    def __init__(self, db_path: str, pool_size: int = 5):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool: Queue[sqlite3.Connection] = Queue(maxsize=pool_size)
        self._lock = threading.Lock()
        self._initialized = False

    def _create_connection(self) -> sqlite3.Connection:
        Path(os.path.dirname(self.db_path) or ".").mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA temp_store=MEMORY;")
        conn.execute("PRAGMA mmap_size=268435456;")  # 256MB
        conn.row_factory = sqlite3.Row
        return conn

    def _initialize_pool(self) -> None:
        """Initialize the connection pool."""
        with self._lock:
            if self._initialized:
                return

            for _ in range(self.pool_size):
                conn = self._create_connection()
                self._pool.put(conn)

            self._initialized = True
            log.info(f"Database connection pool initialized with {self.pool_size} connections")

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
                except Exception as e:
                    # Pool is full or other error, close the connection
                    log.debug(f"Failed to return connection to pool: {e}, closing connection")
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
        log.info("All database connections closed")


# Global connection pool instance
_connection_pool: Optional[ConnectionPool] = None


def get_connection_pool() -> ConnectionPool:
    """Get or create the global connection pool."""
    global _connection_pool
    if _connection_pool is None:
        _connection_pool = ConnectionPool(cfg.db_path)
    return _connection_pool


# Import Post from storage_base for consistency
from .storage_base import Post


@contextmanager
def _get_connection() -> Generator[sqlite3.Connection, None, None]:
    """Get a database connection from the pool."""
    pool = get_connection_pool()
    with pool.get_connection() as conn:
        yield conn


def init_db() -> None:
    """Initialize database schema with connection pool."""
    with _get_connection() as conn:
        conn.executescript(DDL)
        conn.commit()
        log.info("database initialized", db_path=cfg.db_path)


def upsert_new_posts(posts: Iterable[Post]) -> int:
    """Insert new posts using batch processing with transaction and validation."""
    posts_list = list(posts)
    if not posts_list:
        return 0

    # Validate and sanitize posts before insertion
    validated_posts = []
    for post in posts_list:
        try:
            sanitized_title = sanitize_title(post.title)
            allowed_domains = ['linux.do']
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
        except Exception as e:
            log.warning(f"Unexpected validation error for post: {e}")
            continue

    if not validated_posts:
        log.warning("No valid posts to insert after validation")
        return 0

    inserted = 0
    with _get_connection() as conn:
        try:
            # Use transaction for batch insert
            conn.execute("BEGIN IMMEDIATE")

            # Get initial count
            initial_count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]

            # Batch insert with validated data - use site+url as primary deduplication key
            conn.executemany(
                "INSERT OR IGNORE INTO posts(topic_id, url, title, status, site, post_created_at, author_user_id, ai_reply_status, ai_reply_content, ai_reply_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                validated_posts
            )

            # Calculate actual insertions
            final_count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
            inserted = final_count - initial_count

            conn.commit()
            log.debug(f"Batch inserted {inserted} new posts out of {len(validated_posts)} validated candidates")

        except sqlite3.DatabaseError as e:
            conn.rollback()
            log.exception(f"Failed to batch insert posts: {e}")
            inserted = 0

    return inserted


def fetch_new_posts(limit: Optional[int] = None) -> List[Tuple[int, str, str]]:
    """Fetch new posts with optional limit and better error handling."""
    sql = "SELECT id, url, title FROM posts WHERE status='new' ORDER BY id DESC"
    params = []

    if limit and limit > 0:
        sql += " LIMIT ?"
        params.append(int(limit))

    with _get_connection() as conn:
        try:
            cur = conn.execute(sql, params)
            rows = cur.fetchall()
            return [(int(r["id"]), str(r["url"]), str(r["title"])) for r in rows]
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to fetch new posts: {e}")
            return []


def update_status(post_id: int, status: str) -> bool:
    """Update post status with validation and return success status."""
    try:
        validated_status = validate_post_status(status)
    except ValidationError as e:
        log.error(f"Status validation failed: {e}")
        return False

    if not isinstance(post_id, int) or post_id <= 0:
        log.error(f"Invalid post_id: {post_id}")
        return False

    with _get_connection() as conn:
        try:
            cursor = conn.execute(
                "UPDATE posts SET status=?, processed_at=CURRENT_TIMESTAMP WHERE id=?",
                (validated_status, post_id),
            )
            conn.commit()

            if cursor.rowcount == 0:
                log.warning(f"No post found with id {post_id} to update status")
                return False

            log.debug(f"Updated post {post_id} status to '{validated_status}'")
            return True

        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to update post {post_id} status: {e}")
            return False


def update_status_by_url(url: str, status: str, site: Optional[str] = None) -> bool:
    """Update post status by URL with validation and return success status.

    Args:
        url: The URL of the post
        status: The new status ('new', 'notified', 'filtered', 'error')
        site: Optional site name to narrow down the search (recommended for performance)

    Returns:
        bool: True if update successful, False otherwise
    """
    try:
        validated_status = validate_post_status(status)
        validated_url = validate_url(url, allowed_domains=['linux.do'])
    except ValidationError as e:
        log.error(f"Validation failed: {e}")
        return False

    with _get_connection() as conn:
        try:
            if site:
                # Use site+url composite index for better performance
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
                log.warning(f"No post found with url {url} to update status")
                return False

            log.debug(f"Updated post with url {url} status to '{validated_status}'")
            return True

        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to update post with url {url} status: {e}")
            return False


def batch_update_status(post_updates: List[Tuple[int, str]]) -> int:
    """Batch update multiple post statuses efficiently."""
    if not post_updates:
        return 0

    # Validate all statuses first
    valid_statuses = {'new', 'notified', 'filtered', 'error'}
    for post_id, status in post_updates:
        if status not in valid_statuses:
            log.error(f"Invalid status '{status}' for post {post_id}")
            return 0

    with _get_connection() as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")

            # Prepare batch data
            update_data = [(status, post_id) for post_id, status in post_updates]

            # Use total_changes diff to get reliable updated row count in SQLite
            before_changes = conn.total_changes
            conn.executemany(
                "UPDATE posts SET status=?, processed_at=CURRENT_TIMESTAMP WHERE id=?",
                update_data
            )

            conn.commit()
            updated_count = max(0, conn.total_changes - before_changes)
            log.debug(f"Batch updated {updated_count} post statuses")
            return updated_count

        except sqlite3.DatabaseError as e:
            conn.rollback()
            log.exception(f"Failed to batch update post statuses: {e}")
            return 0


def cleanup_old_posts(days_old: int = 30) -> int:
    """Clean up old processed posts to prevent database bloat."""
    with _get_connection() as conn:
        try:
            cursor = conn.execute(
                "DELETE FROM posts WHERE status IN ('notified', 'filtered', 'error') "
                "AND datetime(processed_at) < datetime('now', '-' || ? || ' days')",
                (days_old,)
            )
            conn.commit()
            deleted_count = cursor.rowcount
            if deleted_count > 0:
                log.info(f"Cleaned up {deleted_count} old posts (older than {days_old} days)")
            return deleted_count
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to cleanup old posts: {e}")
            return 0


def update_ai_reply_status(post_id: int, ai_reply_status: str, ai_reply_content: Optional[str] = None) -> bool:
    """Update AI reply status and content for a post."""
    valid_ai_statuses = {'pending', 'replied', 'skipped', 'failed'}
    if ai_reply_status not in valid_ai_statuses:
        log.error(f"Invalid AI reply status: {ai_reply_status}")
        return False

    if not isinstance(post_id, int) or post_id <= 0:
        log.error(f"Invalid post_id: {post_id}")
        return False

    with _get_connection() as conn:
        try:
            cursor = conn.execute(
                "UPDATE posts SET ai_reply_status=?, ai_reply_content=?, ai_reply_at=CURRENT_TIMESTAMP WHERE id=?",
                (ai_reply_status, ai_reply_content, post_id),
            )
            conn.commit()

            if cursor.rowcount == 0:
                log.warning(f"No post found with id {post_id} to update AI reply status")
                return False

            log.debug(f"Updated post {post_id} AI reply status to '{ai_reply_status}'")
            return True

        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to update post {post_id} AI reply status: {e}")
            return False


_VALID_AI_REPLY_DECISIONS = {"skipped", "drafted", "published", "failed"}


def update_ai_reply_decision(
    post_id: int,
    decision: str,
    draft: Optional[str] = None,
) -> bool:
    """Persist the A2 decision columns (``ai_reply_decision`` / ``ai_reply_decided_at``
    / ``ai_reply_draft``). Used by the C1 dry-run path to store generated drafts
    without publishing, and by live path to stamp the terminal decision."""
    if decision not in _VALID_AI_REPLY_DECISIONS:
        log.error(f"Invalid AI reply decision: {decision}")
        return False
    if not isinstance(post_id, int) or post_id <= 0:
        log.error(f"Invalid post_id: {post_id}")
        return False

    with _get_connection() as conn:
        try:
            cursor = conn.execute(
                "UPDATE posts SET ai_reply_decision=?, "
                "ai_reply_decided_at=CAST(strftime('%s','now') AS INTEGER), "
                "ai_reply_draft=? WHERE id=?",
                (decision, draft, post_id),
            )
            conn.commit()
            if cursor.rowcount == 0:
                log.warning(f"No post found with id {post_id} to update AI reply decision")
                return False
            return True
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to update post {post_id} AI reply decision: {e}")
            return False


def fetch_drafted_posts(limit: int = 50) -> List[Tuple[int, Optional[int], str, str, Optional[int]]]:
    """Fetch posts with ``ai_reply_decision='drafted'`` for C2 GUI preview.

    Returns ``(id, topic_id, title, ai_reply_draft, ai_reply_decided_at)``
    ordered by ``ai_reply_decided_at`` DESC. Rows with NULL drafts are
    filtered out so the preview never shows empty cards.
    """
    if not isinstance(limit, int) or limit <= 0:
        limit = 50

    with _get_connection() as conn:
        try:
            cur = conn.execute(
                "SELECT id, topic_id, title, ai_reply_draft, ai_reply_decided_at "
                "FROM posts "
                "WHERE ai_reply_decision='drafted' AND ai_reply_draft IS NOT NULL "
                "ORDER BY ai_reply_decided_at DESC LIMIT ?",
                (int(limit),),
            )
            rows = cur.fetchall()
            return [
                (
                    int(r["id"]),
                    int(r["topic_id"]) if r["topic_id"] is not None else None,
                    str(r["title"]),
                    str(r["ai_reply_draft"]),
                    int(r["ai_reply_decided_at"]) if r["ai_reply_decided_at"] is not None else None,
                )
                for r in rows
            ]
        except sqlite3.DatabaseError as e:
            msg = str(e).lower()
            if "no such table" in msg or "no such column" in msg:
                log.warning(
                    "Draft storage schema not ready; returning empty draft list",
                    db_path=cfg.db_path,
                    error=str(e),
                )
                return []
            log.exception(f"Failed to fetch drafted posts: {e}")
            return []


def _canonical_linuxdo_url(url: str) -> str:
    return validate_url(url, allowed_domains=["linux.do"])


def has_pending_review_draft(
    *,
    topic_id: Optional[int],
    url: str,
) -> bool:
    normalized_url = ""
    try:
        normalized_url = _canonical_linuxdo_url(url) if url else ""
    except ValidationError:
        normalized_url = str(url or "").strip()

    clauses = ["ai_reply_decision='drafted'", "ai_reply_draft IS NOT NULL"]
    params: list[Any] = []
    identity_clauses = []
    if isinstance(topic_id, int) and topic_id > 0:
        identity_clauses.append("topic_id=?")
        params.append(topic_id)
    if normalized_url:
        identity_clauses.append("url=?")
        params.append(normalized_url)
    if not identity_clauses:
        return False
    sql = (
        "SELECT 1 FROM posts WHERE "
        + " AND ".join(clauses)
        + " AND ("
        + " OR ".join(identity_clauses)
        + ") LIMIT 1"
    )
    with _get_connection() as conn:
        try:
            return conn.execute(sql, params).fetchone() is not None
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to check pending review draft: {e}")
            return False


def save_gui_review_draft(
    *,
    topic_id: Optional[int],
    url: str,
    title: str,
    source_category: str,
    draft: str,
) -> Optional[int]:
    try:
        normalized_url = _canonical_linuxdo_url(url)
        clean_title = sanitize_title(title)
    except ValidationError as e:
        log.error(f"Invalid GUI review draft topic metadata: {e}")
        return None
    clean_category = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", str(source_category or ""))
    clean_category = re.sub(r"\s+", " ", clean_category).strip()[:200]
    clean_draft = str(draft or "").strip()
    if not clean_draft:
        log.error("Cannot save empty GUI review draft")
        return None
    clean_topic_id = int(topic_id) if isinstance(topic_id, int) and topic_id > 0 else None

    with _get_connection() as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT id FROM posts WHERE site='linuxdo' AND url=? ORDER BY id DESC LIMIT 1",
                (normalized_url,),
            ).fetchone()
            if row is not None:
                post_id = int(row["id"])
                conn.execute(
                    """
                    UPDATE posts SET
                      topic_id=COALESCE(?, topic_id),
                      title=?,
                      status='notified',
                      ai_reply_decision='drafted',
                      ai_reply_decided_at=CAST(strftime('%s','now') AS INTEGER),
                      ai_reply_draft=?,
                      ai_reply_source_category=?
                    WHERE id=?
                    """,
                    (clean_topic_id, clean_title, clean_draft, clean_category, post_id),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO posts(
                      topic_id, url, title, status, site, ai_reply_decision,
                      ai_reply_decided_at, ai_reply_draft, ai_reply_source_category
                    )
                    VALUES (?, ?, ?, 'notified', 'linuxdo', 'drafted',
                            CAST(strftime('%s','now') AS INTEGER), ?, ?)
                    """,
                    (clean_topic_id, normalized_url, clean_title, clean_draft, clean_category),
                )
                post_id = int(cur.lastrowid)
            conn.commit()
            return post_id
        except sqlite3.DatabaseError as e:
            conn.rollback()
            log.exception(f"Failed to save GUI review draft: {e}")
            return None


def fetch_review_drafts(limit: int = 50) -> List[Tuple[int, Optional[int], str, str, str, str, Optional[int]]]:
    if not isinstance(limit, int) or limit <= 0:
        limit = 50
    with _get_connection() as conn:
        try:
            rows = conn.execute(
                """
                SELECT id, topic_id, url, COALESCE(ai_reply_source_category, '') AS source_category,
                       title, ai_reply_draft, ai_reply_decided_at
                FROM posts
                WHERE ai_reply_decision='drafted' AND ai_reply_draft IS NOT NULL
                ORDER BY ai_reply_decided_at DESC LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            return [
                (
                    int(r["id"]),
                    int(r["topic_id"]) if r["topic_id"] is not None else None,
                    str(r["url"]),
                    str(r["source_category"] or ""),
                    str(r["title"]),
                    str(r["ai_reply_draft"]),
                    int(r["ai_reply_decided_at"]) if r["ai_reply_decided_at"] is not None else None,
                )
                for r in rows
            ]
        except sqlite3.DatabaseError as e:
            msg = str(e).lower()
            if "no such table" in msg or "no such column" in msg:
                log.warning(
                    "Review draft storage schema not ready",
                    db_path=cfg.db_path,
                    error=str(e),
                )
                return []
            log.exception(f"Failed to fetch review drafts: {e}")
            return []


def get_ai_reply_metrics_since(since_epoch: int) -> Dict[str, Dict[str, int]]:
    """Aggregate AI reply activity counts since ``since_epoch``.

    D1a scaffolding entry point — used by ``scripts/ai_reply_metrics.py``
    via the ``ai_reply_storage`` facade. Returns::

        {
          "decisions": {"drafted": N, "published": N, "skipped": N, ...},
          "statuses":  {"replied": N, "failed": N, "skipped": N, ...},
        }

    ``decisions`` filters by ``ai_reply_decided_at`` (INTEGER epoch, set by
    A2 decision writes). ``statuses`` filters by ``ai_reply_at`` (DATETIME
    string set via ``CURRENT_TIMESTAMP``). The two columns move on different
    events (draft generation vs. publish terminal), so both are needed for
    D1 observation.

    Missing keys are omitted (callers should ``.get(k, 0)``). SQL errors
    log + return the partial or empty dict — never raise.
    """
    if not isinstance(since_epoch, int) or since_epoch < 0:
        since_epoch = 0

    result: Dict[str, Dict[str, int]] = {"decisions": {}, "statuses": {}}
    with _get_connection() as conn:
        try:
            cur = conn.execute(
                "SELECT ai_reply_decision AS k, COUNT(*) AS c FROM posts "
                "WHERE ai_reply_decision IS NOT NULL "
                "AND ai_reply_decided_at IS NOT NULL "
                "AND ai_reply_decided_at >= ? "
                "GROUP BY ai_reply_decision",
                (int(since_epoch),),
            )
            for r in cur.fetchall():
                result["decisions"][str(r["k"])] = int(r["c"])

            cur = conn.execute(
                "SELECT ai_reply_status AS k, COUNT(*) AS c FROM posts "
                "WHERE ai_reply_status IS NOT NULL "
                "AND ai_reply_at IS NOT NULL "
                "AND ai_reply_at >= datetime(?, 'unixepoch') "
                "GROUP BY ai_reply_status",
                (int(since_epoch),),
            )
            for r in cur.fetchall():
                result["statuses"][str(r["k"])] = int(r["c"])
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to aggregate AI reply metrics: {e}")
    return result


def fetch_posts_for_ai_reply(limit: Optional[int] = None) -> List[Tuple[int, str, str, int, Optional[int]]]:
    """Fetch posts that are candidates for AI reply (status='notified' and ai_reply_status is NULL)."""
    sql = """
    SELECT id, url, title, topic_id, author_user_id 
    FROM posts 
    WHERE status='notified'
      AND ai_reply_status IS NULL
      AND ai_reply_decision IS NULL
      AND topic_id IS NOT NULL
    ORDER BY id DESC
    """
    params = []

    if limit and limit > 0:
        sql += " LIMIT ?"
        params.append(int(limit))

    with _get_connection() as conn:
        try:
            cur = conn.execute(sql, params)
            rows = cur.fetchall()
            return [(int(r["id"]), str(r["url"]), str(r["title"]), int(r["topic_id"]), 
                    int(r["author_user_id"]) if r["author_user_id"] is not None else None) for r in rows]
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to fetch posts for AI reply: {e}")
            return []


def get_ai_reply_stats() -> dict:
    """Get statistics about AI reply status."""
    with _get_connection() as conn:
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
            
            # Count posts eligible for AI reply
            cur = conn.execute("""
                SELECT COUNT(*) as count 
                FROM posts 
                WHERE status='notified' AND ai_reply_status IS NULL AND topic_id IS NOT NULL
            """)
            stats["eligible_for_ai_reply"] = cur.fetchone()["count"]
            
            return stats
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get AI reply stats: {e}")
            return {}


def check_post_exists(site: str, post_id: str) -> bool:
    """Check if a post already exists in the database for the given site."""
    with _get_connection() as conn:
        try:
            # Check by URL pattern first (most reliable)
            cur = conn.execute(
                "SELECT 1 FROM posts WHERE site=? AND (url LIKE ? OR url LIKE ?) LIMIT 1",
                (site, f"%{post_id}%", f"%thread-{post_id}%")
            )
            if cur.fetchone():
                return True
            
            # Check by topic_id if it's numeric
            try:
                topic_id = int(post_id)
                cur = conn.execute(
                    "SELECT 1 FROM posts WHERE site=? AND topic_id=? LIMIT 1",
                    (site, topic_id)
                )
                return cur.fetchone() is not None
            except ValueError:
                # post_id is not numeric, already checked URL pattern above
                return False
            
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to check post existence: {e}")
            return False


def get_site_stats(site: str) -> dict:
    """Get statistics for a specific site."""
    with _get_connection() as conn:
        try:
            stats = {}
            
            # Total posts for site
            cur = conn.execute("SELECT COUNT(*) as count FROM posts WHERE site=?", (site,))
            stats["total_posts"] = cur.fetchone()["count"]
            
            # Posts by status for site
            cur = conn.execute("""
                SELECT status, COUNT(*) as count 
                FROM posts 
                WHERE site=? 
                GROUP BY status
            """, (site,))
            status_counts = {}
            for row in cur.fetchall():
                status_counts[row["status"]] = row["count"]
            stats["by_status"] = status_counts
            
            # Recent posts (last 24 hours)
            cur = conn.execute("""
                SELECT COUNT(*) as count 
                FROM posts 
                WHERE site=? AND created_at > datetime('now', '-1 day')
            """, (site,))
            stats["recent_posts_24h"] = cur.fetchone()["count"]
            
            return stats
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get site stats: {e}")
            return {}


def fetch_new_posts_by_site(site: str, limit: Optional[int] = None) -> List[Tuple[int, str, str]]:
    """Fetch new posts for a specific site with optional limit."""
    sql = "SELECT id, url, title FROM posts WHERE site=? AND status='new' ORDER BY id DESC"
    params = [site]

    if limit and limit > 0:
        sql += " LIMIT ?"
        params.append(int(limit))

    with _get_connection() as conn:
        try:
            cur = conn.execute(sql, params)
            rows = cur.fetchall()
            return [(int(r["id"]), str(r["url"]), str(r["title"])) for r in rows]
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to fetch new posts for site {site}: {e}")
            return []


def analyze_database_performance() -> Dict[str, Any]:
    """Analyze database performance and provide optimization recommendations.

    Returns:
        Dictionary with analysis results and recommendations
    """
    with _get_connection() as conn:
        try:
            analysis = {
                "database_size_mb": 0,
                "table_stats": {},
                "index_usage": [],
                "slow_queries": [],
                "recommendations": []
            }

            # Get database size
            db_path = Path(cfg.db_path)
            if db_path.exists():
                analysis["database_size_mb"] = db_path.stat().st_size / (1024 * 1024)

            # Get table statistics
            cursor = conn.execute("SELECT COUNT(*) as total FROM posts")
            total_posts = cursor.fetchone()[0]
            analysis["table_stats"]["total_posts"] = total_posts

            # Get posts by status
            cursor = conn.execute("""
                SELECT status, COUNT(*) as count
                FROM posts
                GROUP BY status
            """)
            status_counts = {row["status"]: row["count"] for row in cursor.fetchall()}
            analysis["table_stats"]["by_status"] = status_counts

            # Check index usage (SQLite specific)
            cursor = conn.execute("PRAGMA index_list('posts')")
            indexes = cursor.fetchall()
            analysis["index_usage"] = [
                {"name": idx["name"], "unique": idx["unique"], "origin": idx["origin"]}
                for idx in indexes
            ]

            # Generate recommendations
            if total_posts > 100000:
                analysis["recommendations"].append(
                    "Database has >100k posts. Consider running VACUUM to reclaim space."
                )

            if status_counts.get("notified", 0) + status_counts.get("filtered", 0) > 50000:
                analysis["recommendations"].append(
                    "Consider cleaning up old notified/filtered posts to improve query performance."
                )

            # Check for fragmentation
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


def optimize_database() -> Dict[str, Any]:
    """Run database optimization operations.

    Returns:
        Dictionary with optimization results
    """
    results = {
        "vacuum_executed": False,
        "analyze_executed": False,
        "cleanup_executed": False,
        "errors": []
    }

    with _get_connection() as conn:
        try:
            # Run ANALYZE to update query planner statistics
            log.info("Running ANALYZE...")
            conn.execute("ANALYZE")
            results["analyze_executed"] = True

            # Run VACUUM to reclaim space and defragment
            log.info("Running VACUUM (this may take a while)...")
            conn.execute("VACUUM")
            results["vacuum_executed"] = True

            log.info("Database optimization completed")

        except Exception as e:
            error_msg = f"Database optimization failed: {e}"
            log.exception(error_msg)
            results["errors"].append(error_msg)

    return results
