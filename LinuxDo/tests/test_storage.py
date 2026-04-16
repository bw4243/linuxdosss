"""Tests for database storage operations."""

import os
import sqlite3
import tempfile
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from linuxdo.storage import (
    Post, init_db, upsert_new_posts, fetch_new_posts, 
    update_status, batch_update_status, cleanup_old_posts,
    ConnectionPool, get_connection_pool, _get_connection
)


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name
    
    # Mock the config to use temp database
    with patch('linuxdo.storage.cfg') as mock_cfg:
        mock_cfg.db_path = db_path
        yield db_path
    
    # Cleanup
    if os.path.exists(db_path):
        os.unlink(db_path)


@pytest.fixture
def initialized_db(temp_db):
    """Create and initialize a test database."""
    with patch('linuxdo.storage.cfg') as mock_cfg:
        mock_cfg.db_path = temp_db
        init_db()
        yield temp_db


class TestConnectionPool:
    """Test database connection pool."""
    
    def test_pool_creation(self, temp_db):
        """Test connection pool creation."""
        pool = ConnectionPool(temp_db, pool_size=3)
        
        with pool.get_connection() as conn:
            assert isinstance(conn, sqlite3.Connection)
            # Test that connection is configured properly
            cursor = conn.execute("PRAGMA journal_mode")
            result = cursor.fetchone()
            assert result[0] == 'wal'
    
    def test_pool_reuse(self, temp_db):
        """Test connection pool reuse."""
        pool = ConnectionPool(temp_db, pool_size=2)
        
        connections = []
        # Get multiple connections
        with pool.get_connection() as conn1:
            connections.append(id(conn1))
            with pool.get_connection() as conn2:
                connections.append(id(conn2))
        
        # Get connections again - should reuse
        with pool.get_connection() as conn3:
            connections.append(id(conn3))
        
        # At least one connection should be reused
        assert len(set(connections)) <= 2
    
    def test_pool_exhaustion(self, temp_db):
        """Test behavior when pool is exhausted."""
        pool = ConnectionPool(temp_db, pool_size=1)
        
        # This should work even when pool is exhausted
        with pool.get_connection() as conn1:
            with pool.get_connection() as conn2:
                assert isinstance(conn1, sqlite3.Connection)
                assert isinstance(conn2, sqlite3.Connection)


class TestDatabaseInitialization:
    """Test database initialization."""
    
    def test_init_db_creates_tables(self, temp_db):
        """Test that init_db creates required tables."""
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = temp_db
            init_db()
        
        # Check that tables exist
        conn = sqlite3.connect(temp_db)
        cursor = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='posts'"
        )
        result = cursor.fetchone()
        assert result is not None
        assert result[0] == 'posts'
        conn.close()
    
    def test_init_db_creates_indexes(self, temp_db):
        """Test that init_db creates required indexes."""
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = temp_db
            init_db()
        
        conn = sqlite3.connect(temp_db)
        cursor = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index'"
        )
        indexes = [row[0] for row in cursor.fetchall()]
        
        expected_indexes = ['idx_posts_status', 'idx_posts_created_at']
        for index in expected_indexes:
            assert index in indexes
        conn.close()


class TestPostOperations:
    """Test post CRUD operations."""
    
    def test_upsert_new_posts_success(self, initialized_db):
        """Test successful post insertion."""
        posts = [
            Post(url="https://linux.do/t/test1", title="Test Post 1"),
            Post(url="https://linux.do/t/test2", title="Test Post 2"),
        ]
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            inserted = upsert_new_posts(posts)
        
        assert inserted == 2
    
    def test_upsert_duplicate_posts(self, initialized_db):
        """Test that duplicate posts are ignored."""
        posts = [
            Post(url="https://linux.do/t/test1", title="Test Post 1"),
            Post(url="https://linux.do/t/test1", title="Test Post 1 Updated"),  # Same URL
        ]
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            inserted = upsert_new_posts(posts)
        
        # Only one should be inserted due to URL uniqueness
        assert inserted == 1
    
    def test_upsert_invalid_posts(self, initialized_db):
        """Test handling of invalid posts."""
        posts = [
            Post(url="", title="Invalid URL"),  # Empty URL
            Post(url="https://linux.do/t/test1", title=""),  # Empty title
            Post(url="invalid-url", title="Invalid URL format"),  # Invalid URL
        ]
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            inserted = upsert_new_posts(posts)
        
        # No posts should be inserted due to validation failures
        assert inserted == 0
    
    def test_fetch_new_posts(self, initialized_db):
        """Test fetching new posts."""
        # Insert test data
        posts = [
            Post(url="https://linux.do/t/test1", title="Test Post 1"),
            Post(url="https://linux.do/t/test2", title="Test Post 2"),
        ]
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            upsert_new_posts(posts)
            
            # Fetch new posts
            new_posts = fetch_new_posts()
        
        assert len(new_posts) == 2
        assert all(isinstance(post[0], int) for post in new_posts)  # ID
        assert all(isinstance(post[1], str) for post in new_posts)  # URL
        assert all(isinstance(post[2], str) for post in new_posts)  # Title
    
    def test_fetch_new_posts_with_limit(self, initialized_db):
        """Test fetching new posts with limit."""
        # Insert test data
        posts = [Post(url=f"https://linux.do/t/test{i}", title=f"Test Post {i}") 
                for i in range(5)]
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            upsert_new_posts(posts)
            
            # Fetch with limit
            new_posts = fetch_new_posts(limit=3)
        
        assert len(new_posts) == 3
    
    def test_update_status_success(self, initialized_db):
        """Test successful status update."""
        # Insert test data
        posts = [Post(url="https://linux.do/t/test1", title="Test Post 1")]
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            upsert_new_posts(posts)
            
            # Get the post ID
            new_posts = fetch_new_posts()
            post_id = new_posts[0][0]
            
            # Update status
            success = update_status(post_id, "notified")
        
        assert success is True
    
    def test_update_status_invalid_id(self, initialized_db):
        """Test status update with invalid ID."""
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            success = update_status(99999, "notified")
        
        assert success is False
    
    def test_update_status_invalid_status(self, initialized_db):
        """Test status update with invalid status."""
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            success = update_status(1, "invalid_status")
        
        assert success is False
    
    def test_batch_update_status(self, initialized_db):
        """Test batch status updates."""
        # Insert test data
        posts = [
            Post(url="https://linux.do/t/test1", title="Test Post 1"),
            Post(url="https://linux.do/t/test2", title="Test Post 2"),
        ]
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            upsert_new_posts(posts)
            
            # Get post IDs
            new_posts = fetch_new_posts()
            updates = [(post[0], "notified") for post in new_posts]
            
            # Batch update
            updated_count = batch_update_status(updates)
        
        assert updated_count == 2
    
    def test_batch_update_status_invalid(self, initialized_db):
        """Test batch update with invalid status."""
        updates = [(1, "invalid_status")]
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            updated_count = batch_update_status(updates)
        
        assert updated_count == 0


class TestCleanupOperations:
    """Test cleanup operations."""
    
    def test_cleanup_old_posts(self, initialized_db):
        """Test cleanup of old posts."""
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            
            # Insert and immediately mark as processed (simulating old posts)
            posts = [Post(url="https://linux.do/t/test1", title="Test Post 1")]
            upsert_new_posts(posts)
            
            # Get post ID and update status
            new_posts = fetch_new_posts()
            post_id = new_posts[0][0]
            update_status(post_id, "notified")
            
            # Manually update processed_at to be old
            conn = sqlite3.connect(initialized_db)
            conn.execute(
                "UPDATE posts SET processed_at = datetime('now', '-31 days') WHERE id = ?",
                (post_id,)
            )
            conn.commit()
            conn.close()
            
            # Run cleanup
            deleted_count = cleanup_old_posts(days_old=30)
        
        assert deleted_count == 1


class TestErrorHandling:
    """Test error handling in storage operations."""
    
    def test_database_connection_error(self):
        """Test handling of database connection errors."""
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = "/invalid/path/database.db"
            
            # This should handle the error gracefully
            posts = [Post(url="https://linux.do/t/test1", title="Test Post 1")]
            inserted = upsert_new_posts(posts)
            
            # Should return 0 on error
            assert inserted == 0
    
    def test_database_corruption_handling(self, temp_db):
        """Test handling of database corruption."""
        # Create a corrupted database file
        with open(temp_db, 'w') as f:
            f.write("This is not a valid SQLite database")
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = temp_db
            
            # This should handle corruption gracefully
            posts = [Post(url="https://linux.do/t/test1", title="Test Post 1")]
            inserted = upsert_new_posts(posts)
            
            assert inserted == 0
    
    @patch('linuxdo.storage.sqlite3.connect')
    def test_transaction_rollback(self, mock_connect, initialized_db):
        """Test transaction rollback on error."""
        # Mock connection to raise error during executemany
        mock_conn = MagicMock()
        mock_conn.executemany.side_effect = sqlite3.DatabaseError("Test error")
        mock_connect.return_value = mock_conn
        
        posts = [Post(url="https://linux.do/t/test1", title="Test Post 1")]
        inserted = upsert_new_posts(posts)
        
        # Should rollback and return 0
        assert inserted == 0
        mock_conn.rollback.assert_called_once()


class TestPerformance:
    """Test performance-related functionality."""
    
    def test_large_batch_insert(self, initialized_db):
        """Test inserting large batch of posts."""
        # Create a large number of posts
        posts = [
            Post(url=f"https://linux.do/t/test{i}", title=f"Test Post {i}")
            for i in range(1000)
        ]
        
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = initialized_db
            
            import time
            start_time = time.time()
            inserted = upsert_new_posts(posts)
            duration = time.time() - start_time
        
        assert inserted == 1000
        # Should complete within reasonable time (adjust as needed)
        assert duration < 5.0  # 5 seconds for 1000 inserts
    
    def test_connection_pool_performance(self, temp_db):
        """Test connection pool performance under load."""
        pool = ConnectionPool(temp_db, pool_size=5)
        
        import time
        start_time = time.time()
        
        # Simulate concurrent access
        for _ in range(100):
            with pool.get_connection() as conn:
                conn.execute("SELECT 1")
        
        duration = time.time() - start_time
        
        # Should be reasonably fast
        assert duration < 2.0  # 2 seconds for 100 operations