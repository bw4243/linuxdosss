"""MySQL storage implementation.

This module provides a MySQL-based implementation of the BaseStorage interface.
Designed for production deployments requiring scalability and replication.

Requirements:
    pip install pymysql>=1.1.0
    or
    pip install mysql-connector-python>=8.0.0
"""
import logging
from contextlib import contextmanager
from typing import Iterable, List, Optional, Tuple, Generator, Dict, Any

from .storage_base import BaseStorage, Post, ConnectionError, OperationError
from .validators import sanitize_title, validate_url, validate_post_status, ValidationError


try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


# Try to import MySQL connector
try:
    import pymysql as mysql_driver
    mysql_driver.install_as_MySQLdb()
    DRIVER = "pymysql"
except ImportError:
    try:
        import mysql.connector as mysql_driver
        DRIVER = "mysql-connector"
    except ImportError:
        mysql_driver = None
        DRIVER = None
        log.error("No MySQL driver found. Install pymysql or mysql-connector-python")


# MySQL-specific schema (compatible with InnoDB engine)
DDL = """
CREATE TABLE IF NOT EXISTS posts (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  topic_id BIGINT,
  url VARCHAR(512) NOT NULL,
  title VARCHAR(512) NOT NULL,
  status VARCHAR(32) NOT NULL,
  site VARCHAR(64) NOT NULL DEFAULT 'linuxdo',
  post_created_at DATETIME,
  author_user_id BIGINT,
  ai_reply_status VARCHAR(32),
  ai_reply_content TEXT,
  ai_reply_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  processed_at DATETIME,
  INDEX idx_posts_status (status),
  INDEX idx_posts_created_at_desc (created_at DESC),
  INDEX idx_posts_topic_id (topic_id),
  INDEX idx_posts_post_created_at (post_created_at),
  INDEX idx_posts_author_user_id (author_user_id),
  INDEX idx_posts_ai_reply_status (ai_reply_status),
  INDEX idx_posts_site_status (site, status),
  INDEX idx_posts_site_topic_id (site, topic_id),
  INDEX idx_posts_status_ai_reply (status, ai_reply_status),
  UNIQUE KEY idx_posts_site_url (site, url(255))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Composite index for AI reply queries
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_covering 
ON posts(status, ai_reply_status, id, topic_id)
WHERE status = 'notified' AND ai_reply_status IS NULL AND topic_id IS NOT NULL;
"""


class MySQLStorage(BaseStorage):
    """MySQL implementation of BaseStorage interface.
    
    Configuration via environment variables or constructor:
        - MYSQL_HOST: Database host (default: localhost)
        - MYSQL_PORT: Database port (default: 3306)
        - MYSQL_USER: Database user
        - MYSQL_PASSWORD: Database password
        - MYSQL_DATABASE: Database name
        - MYSQL_POOL_SIZE: Connection pool size (default: 5)
    """

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        database: Optional[str] = None,
        pool_size: int = 5,
        **kwargs
    ):
        """Initialize MySQL storage.
        
        Args:
            host: Database host
            port: Database port
            user: Database user
            password: Database password
            database: Database name
            pool_size: Connection pool size
            **kwargs: Additional MySQL connection parameters
        """
        if mysql_driver is None:
            raise ImportError(
                "MySQL driver not found. Install with: "
                "pip install pymysql>=1.1.0 or pip install mysql-connector-python>=8.0.0"
            )

        import os
        self.config = {
            'host': host or os.getenv('MYSQL_HOST', 'localhost'),
            'port': int(port or os.getenv('MYSQL_PORT', 3306)),
            'user': user or os.getenv('MYSQL_USER'),
            'password': password or os.getenv('MYSQL_PASSWORD'),
            'database': database or os.getenv('MYSQL_DATABASE'),
            'charset': 'utf8mb4',
            'autocommit': False,
            **kwargs
        }
        
        self.pool_size = pool_size
        self._pool = []  # Simple connection pool implementation
        
        log.info(f"MySQLStorage initialized for {self.config['host']}:{self.config['port']}/{self.config['database']}")

    def _create_connection(self):
        """Create a new MySQL connection."""
        try:
            if DRIVER == "pymysql":
                import pymysql
                return pymysql.connect(**self.config)
            elif DRIVER == "mysql-connector":
                import mysql.connector
                return mysql.connector.connect(**self.config)
            else:
                raise ConnectionError("No MySQL driver available")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to MySQL: {e}")

    @contextmanager
    def _get_connection(self) -> Generator:
        """Get a database connection (simple implementation, can be improved with pooling)."""
        conn = self._create_connection()
        try:
            yield conn
        finally:
            conn.close()

    def init_db(self) -> None:
        """Initialize MySQL database schema."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Execute DDL statements one by one
                for statement in DDL.split(';'):
                    statement = statement.strip()
                    if statement:
                        cursor.execute(statement)
                conn.commit()
                log.info("MySQL database initialized")
            except Exception as e:
                conn.rollback()
                raise OperationError(f"Failed to initialize database: {e}")
            finally:
                cursor.close()

    def upsert_new_posts(self, posts: Iterable[Post]) -> int:
        """Insert new posts using ON DUPLICATE KEY UPDATE."""
        posts_list = list(posts)
        if not posts_list:
            return 0

        # Validate posts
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
            return 0

        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Use INSERT IGNORE for MySQL (equivalent to INSERT OR IGNORE)
                sql = """
                INSERT IGNORE INTO posts
                (topic_id, url, title, status, site, post_created_at, 
                 author_user_id, ai_reply_status, ai_reply_content, ai_reply_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                cursor.executemany(sql, validated_posts)
                conn.commit()
                inserted = cursor.rowcount
                log.debug(f"Batch inserted {inserted} new posts")
                return inserted
            except Exception as e:
                conn.rollback()
                log.exception(f"Failed to batch insert posts: {e}")
                return 0
            finally:
                cursor.close()

    def fetch_new_posts(self, limit: Optional[int] = None) -> List[Tuple[int, str, str]]:
        """Fetch posts with status='new'."""
        sql = "SELECT id, url, title FROM posts WHERE status='new' ORDER BY id DESC"
        params = []

        if limit and limit > 0:
            sql += " LIMIT %s"
            params.append(int(limit))

        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(sql, params)
                rows = cursor.fetchall()
                return [(int(row[0]), str(row[1]), str(row[2])) for row in rows]
            except Exception as e:
                log.exception(f"Failed to fetch new posts: {e}")
                return []
            finally:
                cursor.close()

    def update_status(self, post_id: int, status: str) -> bool:
        """Update post status by ID."""
        try:
            validated_status = validate_post_status(status)
        except ValidationError as e:
            log.error(f"Status validation failed: {e}")
            return False

        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "UPDATE posts SET status=%s, processed_at=NOW() WHERE id=%s",
                    (validated_status, post_id),
                )
                conn.commit()
                
                if cursor.rowcount == 0:
                    log.warning(f"No post found with id {post_id}")
                    return False
                
                return True
            except Exception as e:
                conn.rollback()
                log.exception(f"Failed to update post status: {e}")
                return False
            finally:
                cursor.close()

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
            cursor = conn.cursor()
            try:
                if site:
                    cursor.execute(
                        "UPDATE posts SET status=%s, processed_at=NOW() WHERE site=%s AND url=%s",
                        (validated_status, site, validated_url),
                    )
                else:
                    cursor.execute(
                        "UPDATE posts SET status=%s, processed_at=NOW() WHERE url=%s",
                        (validated_status, validated_url),
                    )
                conn.commit()
                
                if cursor.rowcount == 0:
                    log.warning(f"No post found with url {url}")
                    return False
                
                return True
            except Exception as e:
                conn.rollback()
                log.exception(f"Failed to update post by url: {e}")
                return False
            finally:
                cursor.close()

    def batch_update_status(self, post_updates: List[Tuple[int, str]]) -> int:
        """Batch update multiple post statuses."""
        if not post_updates:
            return 0

        valid_statuses = {'new', 'notified', 'filtered', 'error'}
        for post_id, status in post_updates:
            if status not in valid_statuses:
                log.error(f"Invalid status '{status}' for post {post_id}")
                return 0

        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                update_data = [(status, post_id) for post_id, status in post_updates]
                cursor.executemany(
                    "UPDATE posts SET status=%s, processed_at=NOW() WHERE id=%s",
                    update_data
                )
                conn.commit()
                updated_count = cursor.rowcount
                log.debug(f"Batch updated {updated_count} post statuses")
                return updated_count
            except Exception as e:
                conn.rollback()
                log.exception(f"Failed to batch update: {e}")
                return 0
            finally:
                cursor.close()

    def cleanup_old_posts(self, days_old: int = 30) -> int:
        """Clean up old processed posts."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "DELETE FROM posts WHERE status IN ('notified', 'filtered', 'error') "
                    "AND processed_at < DATE_SUB(NOW(), INTERVAL %s DAY)",
                    (days_old,)
                )
                conn.commit()
                deleted_count = cursor.rowcount
                if deleted_count > 0:
                    log.info(f"Cleaned up {deleted_count} old posts")
                return deleted_count
            except Exception as e:
                log.exception(f"Failed to cleanup: {e}")
                return 0
            finally:
                cursor.close()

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

        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "UPDATE posts SET ai_reply_status=%s, ai_reply_content=%s, "
                    "ai_reply_at=NOW() WHERE id=%s",
                    (ai_reply_status, ai_reply_content, post_id),
                )
                conn.commit()
                
                if cursor.rowcount == 0:
                    log.warning(f"No post found with id {post_id}")
                    return False
                
                return True
            except Exception as e:
                conn.rollback()
                log.exception(f"Failed to update AI reply status: {e}")
                return False
            finally:
                cursor.close()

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
            sql += " LIMIT %s"
            params.append(int(limit))

        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(sql, params)
                rows = cursor.fetchall()
                return [
                    (int(row[0]), str(row[1]), str(row[2]), int(row[3]), 
                     int(row[4]) if row[4] is not None else None)
                    for row in rows
                ]
            except Exception as e:
                log.exception(f"Failed to fetch posts for AI reply: {e}")
                return []
            finally:
                cursor.close()

    def get_ai_reply_stats(self) -> Dict[str, int]:
        """Get AI reply statistics."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                stats = {}
                
                cursor.execute("""
                    SELECT ai_reply_status, COUNT(*) as count 
                    FROM posts 
                    WHERE ai_reply_status IS NOT NULL 
                    GROUP BY ai_reply_status
                """)
                for row in cursor.fetchall():
                    stats[row[0]] = row[1]
                
                cursor.execute("""
                    SELECT COUNT(*) as count 
                    FROM posts 
                    WHERE status='notified' AND ai_reply_status IS NULL AND topic_id IS NOT NULL
                """)
                stats["eligible_for_ai_reply"] = cursor.fetchone()[0]
                
                return stats
            except Exception as e:
                log.exception(f"Failed to get AI reply stats: {e}")
                return {}
            finally:
                cursor.close()

    def check_post_exists(self, site: str, post_id: str) -> bool:
        """Check if a post exists."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "SELECT 1 FROM posts WHERE site=%s AND (url LIKE %s OR url LIKE %s) LIMIT 1",
                    (site, f"%{post_id}%", f"%thread-{post_id}%")
                )
                if cursor.fetchone():
                    return True
                
                try:
                    topic_id = int(post_id)
                    cursor.execute(
                        "SELECT 1 FROM posts WHERE site=%s AND topic_id=%s LIMIT 1",
                        (site, topic_id)
                    )
                    return cursor.fetchone() is not None
                except ValueError:
                    return False
            except Exception as e:
                log.exception(f"Failed to check post existence: {e}")
                return False
            finally:
                cursor.close()

    def get_site_stats(self, site: str) -> Dict[str, Any]:
        """Get statistics for a specific site."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                stats = {}
                
                cursor.execute("SELECT COUNT(*) FROM posts WHERE site=%s", (site,))
                stats["total_posts"] = cursor.fetchone()[0]
                
                cursor.execute("""
                    SELECT status, COUNT(*) as count 
                    FROM posts 
                    WHERE site=%s 
                    GROUP BY status
                """, (site,))
                stats["by_status"] = {row[0]: row[1] for row in cursor.fetchall()}
                
                cursor.execute("""
                    SELECT COUNT(*) 
                    FROM posts 
                    WHERE site=%s AND created_at > DATE_SUB(NOW(), INTERVAL 1 DAY)
                """, (site,))
                stats["recent_posts_24h"] = cursor.fetchone()[0]
                
                return stats
            except Exception as e:
                log.exception(f"Failed to get site stats: {e}")
                return {}
            finally:
                cursor.close()

    def fetch_new_posts_by_site(
        self, 
        site: str, 
        limit: Optional[int] = None
    ) -> List[Tuple[int, str, str]]:
        """Fetch new posts for a specific site."""
        sql = "SELECT id, url, title FROM posts WHERE site=%s AND status='new' ORDER BY id DESC"
        params = [site]

        if limit and limit > 0:
            sql += " LIMIT %s"
            params.append(int(limit))

        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(sql, params)
                rows = cursor.fetchall()
                return [(int(row[0]), str(row[1]), str(row[2])) for row in rows]
            except Exception as e:
                log.exception(f"Failed to fetch new posts for site: {e}")
                return []
            finally:
                cursor.close()

    def analyze_database_performance(self) -> Dict[str, Any]:
        """Analyze MySQL database performance."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                analysis = {
                    "table_stats": {},
                    "index_usage": [],
                    "recommendations": []
                }

                # Table statistics
                cursor.execute("SELECT COUNT(*) FROM posts")
                total_posts = cursor.fetchone()[0]
                analysis["table_stats"]["total_posts"] = total_posts

                cursor.execute("""
                    SELECT status, COUNT(*) as count
                    FROM posts
                    GROUP BY status
                """)
                analysis["table_stats"]["by_status"] = {
                    row[0]: row[1] for row in cursor.fetchall()
                }

                # Index usage
                cursor.execute("SHOW INDEX FROM posts")
                indexes = cursor.fetchall()
                analysis["index_usage"] = [
                    {"name": idx[2], "unique": idx[1] == 0}
                    for idx in indexes
                ]

                # Recommendations
                if total_posts > 100000:
                    analysis["recommendations"].append(
                        "Database has >100k posts. Consider partitioning."
                    )

                return analysis

            except Exception as e:
                log.exception(f"Failed to analyze database: {e}")
                return {"error": str(e)}
            finally:
                cursor.close()

    def optimize_database(self) -> Dict[str, Any]:
        """Run MySQL optimization operations."""
        results = {
            "optimize_executed": False,
            "analyze_executed": False,
            "errors": []
        }

        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                log.info("Running ANALYZE TABLE...")
                cursor.execute("ANALYZE TABLE posts")
                results["analyze_executed"] = True

                log.info("Running OPTIMIZE TABLE...")
                cursor.execute("OPTIMIZE TABLE posts")
                results["optimize_executed"] = True

                log.info("MySQL optimization completed")

            except Exception as e:
                error_msg = f"MySQL optimization failed: {e}"
                log.exception(error_msg)
                results["errors"].append(error_msg)
            finally:
                cursor.close()

        return results

    def close(self) -> None:
        """Close all database connections."""
        # Close any pooled connections
        log.info("MySQLStorage closed")
