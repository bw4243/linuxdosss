"""Abstract base class for database storage implementations.

This module defines the interface that all storage backends must implement,
allowing the application to work with SQLite, MySQL, PostgreSQL, or other databases.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict, Any, Iterable


@dataclass
class Post:
    """Post data structure shared across all storage implementations."""
    url: str
    title: str
    site: str = "linuxdo"
    topic_id: Optional[int] = None
    post_created_at: Optional[str] = None
    author_user_id: Optional[int] = None
    status: str = "new"
    ai_reply_status: Optional[str] = None  # 'pending', 'replied', 'skipped', 'failed'
    ai_reply_content: Optional[str] = None
    ai_reply_at: Optional[str] = None


class BaseStorage(ABC):
    """Abstract base class for all storage implementations.
    
    All methods must be thread-safe and handle connection pooling internally.
    Implementations should use appropriate database-specific optimizations.
    """

    @abstractmethod
    def init_db(self) -> None:
        """Initialize database schema and indexes.
        
        Should be idempotent - safe to call multiple times.
        """
        pass

    @abstractmethod
    def upsert_new_posts(self, posts: Iterable[Post]) -> int:
        """Insert new posts, ignoring duplicates based on (site, url).
        
        Args:
            posts: Iterable of Post objects to insert
            
        Returns:
            Number of posts actually inserted (excluding duplicates)
        """
        pass

    @abstractmethod
    def fetch_new_posts(self, limit: Optional[int] = None) -> List[Tuple[int, str, str]]:
        """Fetch posts with status='new'.
        
        Args:
            limit: Maximum number of posts to return, None for all
            
        Returns:
            List of (id, url, title) tuples ordered by id DESC
        """
        pass

    @abstractmethod
    def update_status(self, post_id: int, status: str) -> bool:
        """Update a post's status by ID.
        
        Args:
            post_id: Post ID to update
            status: New status value ('new', 'notified', 'filtered', 'error')
            
        Returns:
            True if update successful, False if post not found or error
        """
        pass

    @abstractmethod
    def update_status_by_url(self, url: str, status: str, site: Optional[str] = None) -> bool:
        """Update a post's status by URL.
        
        Args:
            url: Post URL to match
            status: New status value
            site: Optional site name for better performance
            
        Returns:
            True if update successful, False if post not found or error
        """
        pass

    @abstractmethod
    def batch_update_status(self, post_updates: List[Tuple[int, str]]) -> int:
        """Batch update multiple post statuses efficiently.
        
        Args:
            post_updates: List of (post_id, status) tuples
            
        Returns:
            Number of posts successfully updated
        """
        pass

    @abstractmethod
    def cleanup_old_posts(self, days_old: int = 30) -> int:
        """Delete old processed posts to prevent database bloat.
        
        Args:
            days_old: Delete posts older than this many days
            
        Returns:
            Number of posts deleted
        """
        pass

    @abstractmethod
    def update_ai_reply_status(
        self, 
        post_id: int, 
        ai_reply_status: str, 
        ai_reply_content: Optional[str] = None
    ) -> bool:
        """Update AI reply status and content for a post.
        
        Args:
            post_id: Post ID to update
            ai_reply_status: New AI reply status ('pending', 'replied', 'skipped', 'failed')
            ai_reply_content: Optional reply content
            
        Returns:
            True if update successful, False otherwise
        """
        pass

    @abstractmethod
    def fetch_posts_for_ai_reply(
        self, 
        limit: Optional[int] = None
    ) -> List[Tuple[int, str, str, int, Optional[int]]]:
        """Fetch posts eligible for AI reply.
        
        Args:
            limit: Maximum number of posts to return
            
        Returns:
            List of (id, url, title, topic_id, author_user_id) tuples
        """
        pass

    @abstractmethod
    def get_ai_reply_stats(self) -> Dict[str, int]:
        """Get statistics about AI reply status.
        
        Returns:
            Dictionary with counts by status and eligible posts count
        """
        pass

    @abstractmethod
    def check_post_exists(self, site: str, post_id: str) -> bool:
        """Check if a post already exists in the database.
        
        Args:
            site: Site name
            post_id: Post identifier (can be numeric or string)
            
        Returns:
            True if post exists, False otherwise
        """
        pass

    @abstractmethod
    def get_site_stats(self, site: str) -> Dict[str, Any]:
        """Get statistics for a specific site.
        
        Args:
            site: Site name
            
        Returns:
            Dictionary with total_posts, by_status, recent_posts_24h
        """
        pass

    @abstractmethod
    def fetch_new_posts_by_site(
        self, 
        site: str, 
        limit: Optional[int] = None
    ) -> List[Tuple[int, str, str]]:
        """Fetch new posts for a specific site.
        
        Args:
            site: Site name
            limit: Maximum number of posts to return
            
        Returns:
            List of (id, url, title) tuples
        """
        pass

    @abstractmethod
    def analyze_database_performance(self) -> Dict[str, Any]:
        """Analyze database performance and provide recommendations.
        
        Returns:
            Dictionary with performance metrics and optimization suggestions
        """
        pass

    @abstractmethod
    def optimize_database(self) -> Dict[str, Any]:
        """Run database optimization operations.
        
        Returns:
            Dictionary with optimization results and any errors
        """
        pass

    @abstractmethod
    def close(self) -> None:
        """Close all database connections and cleanup resources.
        
        Should be called when shutting down the application.
        """
        pass


class StorageError(Exception):
    """Base exception for storage-related errors."""
    pass


class ConnectionError(StorageError):
    """Database connection error."""
    pass


class ValidationError(StorageError):
    """Data validation error."""
    pass


class OperationError(StorageError):
    """Database operation error."""
    pass
