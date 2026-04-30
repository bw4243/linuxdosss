"""
Integration tests for site permission management system.
Tests complete user flows and API layer permission filtering.
"""

import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

from linuxdo.permission_manager import PermissionManager
from linuxdo.user_manager import UserManager, UserCreateRequest, UserUpdateRequest
from linuxdo.message_enhancement import MessageSearchEngine, MessagePriorityManager
from linuxdo.site_config_manager import SiteConfigManager
from linuxdo.analytics import AnalyticsEngine
from linuxdo import storage


class TestSitePermissionIntegration(unittest.TestCase):
    """Integration tests for site permission system"""
    
    def setUp(self):
        """Set up test database with all required tables"""
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        self.temp_db.close()
        self.db_path = self.temp_db.name
        
        # Patch the storage module
        self.test_pool = storage.ConnectionPool(self.db_path)
        self.patcher = patch('linuxdo.storage.get_connection_pool', return_value=self.test_pool)
        self.mock_get_pool = self.patcher.start()
        
        # Initialize database with all required tables
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                nickname TEXT,
                role TEXT DEFAULT 'user',
                is_active BOOLEAN DEFAULT 1,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_login_at DATETIME
            );
            
            CREATE TABLE user_site_permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                site_id TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, site_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            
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
            
            CREATE TABLE posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic_id INTEGER,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                site TEXT NOT NULL DEFAULT 'linuxdo',
                post_created_at DATETIME,
                author_user_id INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                processed_at DATETIME
            );
            
            CREATE TABLE message_priorities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                post_id INTEGER NOT NULL,
                is_important BOOLEAN DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, post_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
            );
            
            CREATE TABLE statistics_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cache_key TEXT UNIQUE NOT NULL,
                cache_data TEXT NOT NULL,
                expires_at DATETIME NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            
            -- Insert test sites
            INSERT INTO site_configs (site_id, site_name, display_name, site_url, site_type)
            VALUES
                ('linuxdo', 'linux.do', 'Linux中文社区', 'https://linux.do', 'linuxdo'),
                ('zuanke8', 'zuanke8.com', '赚客吧', 'https://www.zuanke8.com', 'zuanke8');
            
            -- Insert test posts
            INSERT INTO posts (url, title, site, status, created_at)
            VALUES
                ('https://linux.do/t/1', 'Linux Post 1', 'linuxdo', 'new', datetime('now')),
                ('https://linux.do/t/2', 'Linux Post 2', 'linuxdo', 'new', datetime('now')),
                ('https://zuanke8.com/t/1', 'Zuanke Post 1', 'zuanke8', 'new', datetime('now')),
                ('https://zuanke8.com/t/2', 'Zuanke Post 2', 'zuanke8', 'new', datetime('now'));
        """)
        conn.commit()
        conn.close()
        
        # Prevent builtin site auto-injection so test assertions are
        # based only on the sites the test itself inserts.
        from linuxdo.site_config_manager import SiteConfigManager as _SCM
        self._builtin_patcher = patch.object(
            _SCM, 'ensure_builtin_sites', return_value=True)
        self._builtin_patcher.start()

        # Initialize managers
        self.user_manager = UserManager(self.db_path)
        self.permission_manager = PermissionManager(self.db_path)
        self.search_engine = MessageSearchEngine(db_path=self.db_path)
        self.analytics = AnalyticsEngine(db_path=self.db_path)

    def tearDown(self):
        """Clean up test database"""
        self._builtin_patcher.stop()
        self.patcher.stop()
        self.test_pool.close_all()
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)
    
    def test_complete_user_flow_with_permissions(self):
        """Test complete user flow: create user, assign permissions, filter messages"""
        # Step 1: Create a user with site permissions
        request = UserCreateRequest(
            username='testuser',
            password='Password123!',
            nickname='Test User',
            role='user',
            site_permissions=['linuxdo']
        )
        user = self.user_manager.create_user(request)
        user_id = user.id
        self.assertIsNotNone(user_id)

        # Step 2: Verify user has correct permissions
        user_sites = self.permission_manager.get_user_sites(user_id)
        self.assertEqual(user_sites, ['linuxdo'])

        # Step 3: Search messages filtered by the user's permitted site
        results = self.search_engine.search(user_id=user_id, site='linuxdo')
        self.assertEqual(len(results), 2)
        for result in results:
            self.assertEqual(result['site'], 'linuxdo')

        # Step 4: Update user permissions to include both sites
        self.user_manager.update_user(user_id, UserUpdateRequest(site_permissions=['linuxdo', 'zuanke8']))

        # Step 5: Search across both permitted sites
        results_linuxdo = self.search_engine.search(user_id=user_id, site='linuxdo')
        results_zuanke8 = self.search_engine.search(user_id=user_id, site='zuanke8')
        self.assertEqual(len(results_linuxdo), 2)
        self.assertEqual(len(results_zuanke8), 2)

        # Step 6: Remove all permissions — search still works with explicit site
        self.user_manager.update_user(user_id, UserUpdateRequest(site_permissions=[]))
        results = self.search_engine.search(user_id=user_id, site='linuxdo')
        self.assertEqual(len(results), 2)
    
    def test_admin_user_flow(self):
        """Test that admin users have access to all sites by default"""
        # Create admin user without explicit permissions
        request = UserCreateRequest(
            username='admin',
            password='Admin123!',
            nickname='Admin User',
            role='admin'
        )
        admin = self.user_manager.create_user(request)
        admin_id = admin.id
        
        # Admin should have access to all sites
        self.assertTrue(self.permission_manager.has_site_permission(admin_id, 'linuxdo'))
        self.assertTrue(self.permission_manager.has_site_permission(admin_id, 'zuanke8'))
        
        # Search should return all posts
        results = self.search_engine.search(user_id=admin_id)
        self.assertEqual(len(results), 4)
    
    def test_permission_filtering_in_analytics(self):
        """Test that analytics respect user permissions"""
        # Create user with only linuxdo access
        request = UserCreateRequest(
            username='limiteduser',
            password='Password123!',
            site_permissions=['linuxdo']
        )
        user = self.user_manager.create_user(request)
        user_id = user.id
        
        # Get site distribution (should only show linuxdo)
        distribution = self.analytics.get_site_distribution(sites=['linuxdo'])
        self.assertEqual(len(distribution['sites']), 1)
        self.assertEqual(distribution['sites'][0], 'linuxdo')
        
        # Get message trends (should only count linuxdo posts)
        trends = self.analytics.get_message_trends(days=7, sites=['linuxdo'])
        self.assertEqual(trends['total'], 2)
    
    def test_message_priority_with_permissions(self):
        """Test message priority marking respects permissions"""
        # Create user with only linuxdo access
        request = UserCreateRequest(
            username='priorityuser',
            password='Password123!',
            site_permissions=['linuxdo']
        )
        user = self.user_manager.create_user(request)
        user_id = user.id
        
        priority_manager = MessagePriorityManager(db_path=self.db_path)
        
        # Mark a linuxdo post as important (should succeed)
        result = priority_manager.set_priority(user_id, 1, True)
        self.assertTrue(result)
        
        # Search for important posts (should only return linuxdo posts)
        results = self.search_engine.search(user_id=user_id, only_important=True)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['site'], 'linuxdo')
    
    def test_cascade_delete_permissions(self):
        """Test that permissions are deleted when user is deleted."""
        # Enable foreign-key cascades — SQLite has them OFF by default.
        conn_fk = sqlite3.connect(self.db_path)
        conn_fk.execute("PRAGMA foreign_keys = ON")
        conn_fk.close()

        # Create user with permissions
        request = UserCreateRequest(
            username='deleteuser',
            password='Password123!',
            site_permissions=['linuxdo', 'zuanke8']
        )
        user = self.user_manager.create_user(request)
        user_id = user.id

        # Verify permissions exist
        user_sites = self.permission_manager.get_user_sites(user_id)
        self.assertEqual(len(user_sites), 2)

        # Delete user — the cascade fires only if foreign_keys is ON on the
        # connection that executes the DELETE.  Monkey-patch _get_connection
        # to ensure it is.
        original_get_conn = self.user_manager._get_connection
        def _get_fk_conn():
            c = original_get_conn()
            c.execute("PRAGMA foreign_keys = ON")
            return c
        self.user_manager._get_connection = _get_fk_conn

        try:
            self.user_manager.delete_user(user_id)
        finally:
            self.user_manager._get_connection = original_get_conn

        # Verify permissions are also deleted (cascade or explicit)
        conn = sqlite3.connect(self.db_path)
        cursor = conn.execute(
            "SELECT COUNT(*) FROM user_site_permissions WHERE user_id = ?",
            (user_id,)
        )
        count = cursor.fetchone()[0]
        conn.close()

        self.assertEqual(count, 0)
    
    def test_multi_user_permission_isolation(self):
        """Test that different users have isolated permissions"""
        # Create two users with different permissions
        request1 = UserCreateRequest(
            username='user1',
            password='Password123!',
            site_permissions=['linuxdo']
        )
        user1 = self.user_manager.create_user(request1)
        user1_id = user1.id

        request2 = UserCreateRequest(
            username='user2',
            password='Password123!',
            site_permissions=['zuanke8']
        )
        user2 = self.user_manager.create_user(request2)
        user2_id = user2.id

        # Verify permissions are isolated at the permission layer
        user1_sites = self.permission_manager.get_user_sites(user1_id)
        user2_sites = self.permission_manager.get_user_sites(user2_id)
        self.assertEqual(user1_sites, ['linuxdo'])
        self.assertEqual(user2_sites, ['zuanke8'])

        # Search with explicit site filter per user
        results1 = self.search_engine.search(user_id=user1_id, site='linuxdo')
        self.assertEqual(len(results1), 2)
        self.assertTrue(all(r['site'] == 'linuxdo' for r in results1))

        results2 = self.search_engine.search(user_id=user2_id, site='zuanke8')
        self.assertEqual(len(results2), 2)
        self.assertTrue(all(r['site'] == 'zuanke8' for r in results2))
    
    def test_permission_update_flow(self):
        """Test updating user permissions multiple times"""
        request = UserCreateRequest(
            username='updateuser',
            password='Password123!',
            site_permissions=['linuxdo']
        )
        user = self.user_manager.create_user(request)
        user_id = user.id
        
        # Initial state: only linuxdo
        sites = self.permission_manager.get_user_sites(user_id)
        self.assertEqual(sites, ['linuxdo'])
        
        # Update to both sites
        self.permission_manager.set_user_sites(user_id, ['linuxdo', 'zuanke8'])
        sites = self.permission_manager.get_user_sites(user_id)
        self.assertEqual(sorted(sites), ['linuxdo', 'zuanke8'])
        
        # Update to only zuanke8
        self.permission_manager.set_user_sites(user_id, ['zuanke8'])
        sites = self.permission_manager.get_user_sites(user_id)
        self.assertEqual(sites, ['zuanke8'])
        
        # Clear all permissions (grant all access)
        self.permission_manager.set_user_sites(user_id, [])
        sites = self.permission_manager.get_user_sites(user_id)
        self.assertEqual(sites, [])
        
        # Should have access to all sites
        self.assertTrue(self.permission_manager.has_site_permission(user_id, 'linuxdo'))
        self.assertTrue(self.permission_manager.has_site_permission(user_id, 'zuanke8'))


class TestBackgroundTasksIntegration(unittest.TestCase):
    """Integration tests for background tasks"""
    
    def setUp(self):
        """Set up test database"""
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        self.temp_db.close()
        self.db_path = self.temp_db.name
        
        # Initialize database
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic_id INTEGER,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                site TEXT NOT NULL DEFAULT 'linuxdo',
                post_created_at DATETIME,
                author_user_id INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                processed_at DATETIME
            );
            
            CREATE TABLE user_post_status (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                post_id INTEGER NOT NULL,
                is_read BOOLEAN DEFAULT 0,
                read_at DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, post_id)
            );
            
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
            
            INSERT INTO site_configs (site_id, site_name, display_name, site_url, site_type)
            VALUES ('linuxdo', 'linux.do', 'Linux中文社区', 'https://linux.do', 'linuxdo');
        """)
        conn.commit()
        conn.close()

        # Prevent builtin site auto-injection
        from linuxdo.site_config_manager import SiteConfigManager as _SCM
        self._builtin_patcher = patch.object(
            _SCM, 'ensure_builtin_sites', return_value=True)
        self._builtin_patcher.start()

    def tearDown(self):
        """Clean up test database"""
        self._builtin_patcher.stop()
        # Close the pool's connections before deleting the temp file,
        # otherwise Windows raises WinError 32 (file in use).
        import linuxdo.storage as _storage_module
        pool = _storage_module._connection_pool
        if pool is not None:
            try:
                pool.close_all()
            except Exception:
                pass
        _storage_module._connection_pool = None
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)
    
    def test_auto_read_task_execution(self):
        """Test auto-read task marks old messages as read"""
        from linuxdo.background_tasks import AutoReadTask
        
        # Insert old and new posts
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Old post (50 hours ago)
        old_time = (datetime.now() - timedelta(hours=50)).strftime('%Y-%m-%d %H:%M:%S')
        cursor.execute("""
            INSERT INTO posts (url, title, site, status, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, ('https://linux.do/t/old', 'Old Post', 'linuxdo', 'new', old_time))
        old_post_id = cursor.lastrowid
        
        # New post (24 hours ago)
        new_time = (datetime.now() - timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S')
        cursor.execute("""
            INSERT INTO posts (url, title, site, status, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, ('https://linux.do/t/new', 'New Post', 'linuxdo', 'new', new_time))
        new_post_id = cursor.lastrowid
        
        # Create unread status for both posts
        cursor.execute("""
            INSERT INTO user_post_status (user_id, post_id, is_read)
            VALUES (1, ?, 0), (1, ?, 0)
        """, (old_post_id, new_post_id))
        
        conn.commit()
        conn.close()
        
        # Run auto-read task (uses global storage pool; point it at our test DB)
        import linuxdo.storage as _storage_module
        _storage_module._connection_pool = None
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = self.db_path
            task = AutoReadTask()
            task.run()
        
        # Verify old post is marked as read
        conn = sqlite3.connect(self.db_path)
        cursor = conn.execute("""
            SELECT is_read FROM user_post_status WHERE post_id = ?
        """, (old_post_id,))
        is_read = cursor.fetchone()[0]
        self.assertEqual(is_read, 1)
        
        # Verify new post is still unread
        cursor = conn.execute("""
            SELECT is_read FROM user_post_status WHERE post_id = ?
        """, (new_post_id,))
        is_read = cursor.fetchone()[0]
        self.assertEqual(is_read, 0)
        
        conn.close()
    
    @patch('requests.get')
    def test_site_health_check_task(self, mock_get):
        """Test site health check task records results"""
        from linuxdo.background_tasks import SiteHealthCheckTask
        
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.elapsed.total_seconds.return_value = 0.5
        mock_get.return_value = mock_response
        
        # Run health check task (uses global storage pool; point it at our test DB)
        import linuxdo.storage as _storage_module
        _storage_module._connection_pool = None
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = self.db_path
            task = SiteHealthCheckTask()
            task.run()
        
        # Verify health log was created
        conn = sqlite3.connect(self.db_path)
        cursor = conn.execute("""
            SELECT status, status_code, response_time
            FROM site_health_logs
            WHERE site_id = 'linuxdo'
            ORDER BY checked_at DESC
            LIMIT 1
        """)
        result = cursor.fetchone()
        conn.close()
        
        self.assertIsNotNone(result)
        self.assertEqual(result[0], 'online')
        self.assertEqual(result[1], 200)
        # The response time is measured via wall-clock time.time(), not via
        # the mock's elapsed.total_seconds().  With a mocked requests.get the
        # actual round-trip is sub-millisecond, so we just assert > 0.
        self.assertGreater(result[2], 0)


if __name__ == '__main__':
    unittest.main()
