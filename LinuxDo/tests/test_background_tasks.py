"""
Tests for background tasks module
"""

import os
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path for imports
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from linuxdo.background_tasks import (
    AutoReadTask,
    SiteHealthCheckTask,
    StatisticsUpdateTask,
    TaskScheduler
)
from linuxdo.site_config_manager import SiteConfigManager
from linuxdo.analytics import StatisticsCache


class TestAutoReadTask(unittest.TestCase):
    """Test AutoReadTask functionality"""
    
    def setUp(self):
        """Set up test database"""
        self.db_fd, self.db_path = tempfile.mkstemp()
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        
        # Create necessary tables
        self.conn.executescript("""
            CREATE TABLE posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                site TEXT NOT NULL DEFAULT 'linuxdo',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'user'
            );
            
            CREATE TABLE user_post_status (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                post_id INTEGER NOT NULL,
                is_read BOOLEAN DEFAULT 0,
                read_at DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, post_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
            );
        """)
        self.conn.commit()
        
        # Insert test data
        self._insert_test_data()
    
    def tearDown(self):
        """Clean up test database"""
        self.conn.close()
        os.close(self.db_fd)
        os.unlink(self.db_path)
    
    def _insert_test_data(self):
        """Insert test data"""
        # Create test user
        self.conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            ('testuser', 'hash', 'user')
        )
        
        # Create posts with different ages
        now = datetime.now()
        
        # Old post (50 hours ago)
        old_time = (now - timedelta(hours=50)).strftime('%Y-%m-%d %H:%M:%S')
        self.conn.execute(
            "INSERT INTO posts (url, title, status, created_at) VALUES (?, ?, ?, ?)",
            ('http://test.com/old', 'Old Post', 'notified', old_time)
        )
        
        # Recent post (24 hours ago)
        recent_time = (now - timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S')
        self.conn.execute(
            "INSERT INTO posts (url, title, status, created_at) VALUES (?, ?, ?, ?)",
            ('http://test.com/recent', 'Recent Post', 'notified', recent_time)
        )
        
        # Create unread status for both posts
        self.conn.execute(
            "INSERT INTO user_post_status (user_id, post_id, is_read) VALUES (1, 1, 0)"
        )
        self.conn.execute(
            "INSERT INTO user_post_status (user_id, post_id, is_read) VALUES (1, 2, 0)"
        )
        
        self.conn.commit()
    
    def test_auto_read_marks_old_messages(self):
        """Test that auto-read task marks old messages as read"""
        # Mock the _get_connection to use our test database
        import linuxdo.background_tasks as bt_module
        original_get_connection = bt_module._get_connection
        
        def mock_get_connection():
            from contextlib import contextmanager
            @contextmanager
            def _conn():
                yield self.conn
            return _conn()
        
        bt_module._get_connection = mock_get_connection
        
        try:
            # Run the task
            task = AutoReadTask(hours_threshold=48)
            affected = task.run()
            
            # Should mark 1 message as read (the 50-hour old one)
            self.assertEqual(affected, 1)
            
            # Verify the old post is marked as read
            cursor = self.conn.execute(
                "SELECT is_read FROM user_post_status WHERE post_id = 1"
            )
            row = cursor.fetchone()
            self.assertEqual(row['is_read'], 1)
            
            # Verify the recent post is still unread
            cursor = self.conn.execute(
                "SELECT is_read FROM user_post_status WHERE post_id = 2"
            )
            row = cursor.fetchone()
            self.assertEqual(row['is_read'], 0)
            
        finally:
            bt_module._get_connection = original_get_connection
    
    def test_auto_read_with_no_old_messages(self):
        """Test auto-read task when there are no old messages"""
        # Mark all as read first
        self.conn.execute("UPDATE user_post_status SET is_read = 1")
        self.conn.commit()
        
        import linuxdo.background_tasks as bt_module
        original_get_connection = bt_module._get_connection
        
        def mock_get_connection():
            from contextlib import contextmanager
            @contextmanager
            def _conn():
                yield self.conn
            return _conn()
        
        bt_module._get_connection = mock_get_connection
        
        try:
            task = AutoReadTask(hours_threshold=48)
            affected = task.run()
            
            # Should not mark any messages
            self.assertEqual(affected, 0)
            
        finally:
            bt_module._get_connection = original_get_connection
    
    def test_auto_read_custom_threshold(self):
        """Test auto-read task with custom threshold"""
        import linuxdo.background_tasks as bt_module
        original_get_connection = bt_module._get_connection
        
        def mock_get_connection():
            from contextlib import contextmanager
            @contextmanager
            def _conn():
                yield self.conn
            return _conn()
        
        bt_module._get_connection = mock_get_connection
        
        try:
            # Use 12-hour threshold - should mark both posts
            task = AutoReadTask(hours_threshold=12)
            affected = task.run()
            
            # Should mark both messages as read
            self.assertEqual(affected, 2)
            
        finally:
            bt_module._get_connection = original_get_connection


class TestSiteHealthCheckTask(unittest.TestCase):
    """Test SiteHealthCheckTask functionality"""
    
    def setUp(self):
        """Set up test database"""
        self.db_fd, self.db_path = tempfile.mkstemp()
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        
        # Create necessary tables
        self.conn.executescript("""
            CREATE TABLE site_configs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT UNIQUE NOT NULL,
                site_name TEXT NOT NULL,
                display_name TEXT NOT NULL,
                site_url TEXT NOT NULL,
                site_type TEXT NOT NULL,
                config_json TEXT,
                is_active BOOLEAN DEFAULT 1,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            
            CREATE TABLE site_health_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                status TEXT NOT NULL,
                response_time REAL,
                status_code INTEGER,
                error_message TEXT,
                checked_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        self.conn.commit()
        
        # Insert test site
        self.conn.execute("""
            INSERT INTO site_configs 
            (site_id, site_name, display_name, site_url, site_type, is_active)
            VALUES (?, ?, ?, ?, ?, ?)
        """, ('test_site', 'test.com', 'Test Site', 'http://httpbin.org/status/200', 'test', 1))
        self.conn.commit()
    
    def tearDown(self):
        """Clean up test database"""
        self.conn.close()
        os.close(self.db_fd)
        os.unlink(self.db_path)
    
    def test_health_check_records_result(self):
        """Test that health check records results in database"""
        # Mock the database connection
        import linuxdo.site_config_manager as scm_module
        import linuxdo.background_tasks as bt_module
        
        original_get_connection = scm_module._get_connection
        
        def mock_get_connection():
            from contextlib import contextmanager
            @contextmanager
            def _conn():
                yield self.conn
            return _conn()
        
        scm_module._get_connection = mock_get_connection
        bt_module._get_connection = mock_get_connection

        # Prevent builtin site auto-injection so assertions are based
        # only on the test site inserted in setUp.
        from unittest.mock import patch as _patch
        builtin_patch = _patch.object(
            SiteConfigManager, 'ensure_builtin_sites', return_value=True)
        builtin_patch.start()

        try:
            task = SiteHealthCheckTask(failure_threshold=3)
            results = task.run()

            # Should have checked 1 site (the one inserted in setUp)
            self.assertEqual(results['total_sites'], 1)
            
            # Verify health log was created
            cursor = self.conn.execute(
                "SELECT COUNT(*) as count FROM site_health_logs WHERE site_id = 'test_site'"
            )
            count = cursor.fetchone()['count']
            self.assertGreater(count, 0)
            
        finally:
            builtin_patch.stop()
            scm_module._get_connection = original_get_connection
            bt_module._get_connection = original_get_connection


class TestStatisticsUpdateTask(unittest.TestCase):
    """Test StatisticsUpdateTask functionality"""
    
    def setUp(self):
        """Set up test database"""
        self.db_fd, self.db_path = tempfile.mkstemp()
        self.cache = StatisticsCache(db_path=self.db_path)
    
    def tearDown(self):
        """Clean up test database"""
        os.close(self.db_fd)
        os.unlink(self.db_path)
    
    def test_statistics_task_clears_expired_cache(self):
        """Test that statistics task clears expired cache"""
        # Add some cache entries
        self.cache.set('test_key_1', {'data': 'value1'}, expires_minutes=0)  # Already expired
        self.cache.set('test_key_2', {'data': 'value2'}, expires_minutes=60)  # Not expired
        
        # Wait a moment to ensure expiration
        time.sleep(0.1)
        
        # Run the task
        task = StatisticsUpdateTask()
        task.cache_manager = self.cache
        deleted = task.run()
        
        # Should have deleted 1 expired entry
        self.assertEqual(deleted, 1)
        
        # Verify the non-expired entry still exists
        cached = self.cache.get('test_key_2')
        self.assertIsNotNone(cached)
        self.assertEqual(cached['data'], 'value2')


class TestTaskScheduler(unittest.TestCase):
    """Test TaskScheduler functionality"""
    
    def test_scheduler_initialization(self):
        """Test scheduler initialization"""
        scheduler = TaskScheduler(
            auto_read_enabled=True,
            health_check_enabled=False,
            statistics_enabled=True
        )
        
        self.assertTrue(scheduler.auto_read_enabled)
        self.assertFalse(scheduler.health_check_enabled)
        self.assertTrue(scheduler.statistics_enabled)
        self.assertFalse(scheduler.is_running())
    
    def test_scheduler_start_stop(self):
        """Test scheduler start and stop"""
        scheduler = TaskScheduler(
            auto_read_enabled=True,
            auto_read_interval_hours=24,  # Long interval to avoid actual execution
            health_check_enabled=False,
            statistics_enabled=False
        )
        
        # Start scheduler
        scheduler.start()
        self.assertTrue(scheduler.is_running())
        
        # Give threads time to start
        time.sleep(0.5)
        
        # Check status
        status = scheduler.get_status()
        self.assertTrue(status['scheduler_running'])
        self.assertTrue(status['auto_read']['enabled'])
        self.assertTrue(status['auto_read']['running'])
        
        # Stop scheduler
        scheduler.stop()
        self.assertFalse(scheduler.is_running())
        
        # Give threads time to stop
        time.sleep(0.5)
    
    def test_scheduler_get_status(self):
        """Test scheduler status reporting"""
        scheduler = TaskScheduler(
            auto_read_enabled=True,
            health_check_enabled=True,
            statistics_enabled=False
        )
        
        status = scheduler.get_status()
        
        self.assertIn('scheduler_running', status)
        self.assertIn('auto_read', status)
        self.assertIn('health_check', status)
        self.assertIn('statistics', status)
        
        self.assertTrue(status['auto_read']['enabled'])
        self.assertTrue(status['health_check']['enabled'])
        self.assertFalse(status['statistics']['enabled'])


def run_tests():
    """Run all tests"""
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Add all test classes
    suite.addTests(loader.loadTestsFromTestCase(TestAutoReadTask))
    suite.addTests(loader.loadTestsFromTestCase(TestSiteHealthCheckTask))
    suite.addTests(loader.loadTestsFromTestCase(TestStatisticsUpdateTask))
    suite.addTests(loader.loadTestsFromTestCase(TestTaskScheduler))
    
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    success = run_tests()
    sys.exit(0 if success else 1)
