"""Tests for UserManager site permissions integration."""

import os
import sqlite3
import tempfile
import unittest

from linuxdo.user_manager import UserManager, UserCreateRequest, UserUpdateRequest


class TestUserManagerPermissions(unittest.TestCase):
    """Test UserManager with site permissions."""

    def setUp(self):
        """Set up test database."""
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test.db")
        
        # Create test database with required tables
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
            
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                resource_type TEXT,
                resource_id INTEGER,
                details TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            
            -- Insert test sites
            INSERT INTO site_configs (site_id, site_name, display_name, site_url, site_type)
            VALUES
                ('linuxdo', 'linux.do', 'Linux中文社区', 'https://linux.do', 'linuxdo'),
                ('zuanke8', 'zuanke8.com', '赚客吧', 'https://www.zuanke8.com', 'zuanke8');
        """)
        conn.commit()
        conn.close()
        
        self.manager = UserManager(self.db_path)

    def tearDown(self):
        """Clean up test database."""
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        os.rmdir(self.temp_dir)

    def test_create_user_with_site_permissions(self):
        """Test creating user with site permissions."""
        request = UserCreateRequest(
            username='testuser',
            password='Test1234',
            nickname='Test User',
            site_permissions=['linuxdo']
        )
        
        user = self.manager.create_user(request)
        self.assertIsNotNone(user)
        self.assertEqual(user.username, 'testuser')
        
        # Verify permissions were set
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
            "SELECT site_id FROM user_site_permissions WHERE user_id = ?",
            (user.id,)
        )
        sites = [row['site_id'] for row in cursor.fetchall()]
        conn.close()
        
        self.assertEqual(sites, ['linuxdo'])

    def test_create_user_without_site_permissions(self):
        """Test creating user without specifying site permissions."""
        request = UserCreateRequest(
            username='testuser2',
            password='Test1234',
            nickname='Test User 2'
        )
        
        user = self.manager.create_user(request)
        self.assertIsNotNone(user)
        
        # Verify no permissions were set (meaning all sites)
        conn = sqlite3.connect(self.db_path)
        cursor = conn.execute(
            "SELECT COUNT(*) as count FROM user_site_permissions WHERE user_id = ?",
            (user.id,)
        )
        count = cursor.fetchone()[0]
        conn.close()
        
        self.assertEqual(count, 0)

    def test_update_user_site_permissions(self):
        """Test updating user site permissions."""
        # Create user first
        request = UserCreateRequest(
            username='testuser3',
            password='Test1234',
            site_permissions=['linuxdo']
        )
        user = self.manager.create_user(request)
        
        # Update permissions
        update_request = UserUpdateRequest(
            site_permissions=['linuxdo', 'zuanke8']
        )
        updated_user = self.manager.update_user(user.id, update_request)
        
        # Verify permissions were updated
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
            "SELECT site_id FROM user_site_permissions WHERE user_id = ? ORDER BY site_id",
            (user.id,)
        )
        sites = [row['site_id'] for row in cursor.fetchall()]
        conn.close()
        
        self.assertEqual(sorted(sites), ['linuxdo', 'zuanke8'])

    def test_list_users_includes_site_permissions(self):
        """Test that list_users includes site permissions."""
        # Create users with different permissions
        request1 = UserCreateRequest(
            username='user1',
            password='Test1234',
            site_permissions=['linuxdo']
        )
        user1 = self.manager.create_user(request1)
        
        request2 = UserCreateRequest(
            username='user2',
            password='Test1234',
            site_permissions=['zuanke8']
        )
        user2 = self.manager.create_user(request2)
        
        # List users
        result = self.manager.list_users(page=1, limit=10)
        
        self.assertEqual(len(result['users']), 2)
        
        # Find users in result
        user1_data = next(u for u in result['users'] if u['username'] == 'user1')
        user2_data = next(u for u in result['users'] if u['username'] == 'user2')
        
        self.assertEqual(user1_data['site_permissions'], ['linuxdo'])
        self.assertEqual(user2_data['site_permissions'], ['zuanke8'])

    def test_list_users_with_no_permissions(self):
        """Test that list_users shows empty list for users with no restrictions."""
        request = UserCreateRequest(
            username='user_all',
            password='Test1234'
        )
        user = self.manager.create_user(request)
        
        result = self.manager.list_users(page=1, limit=10)
        user_data = next(u for u in result['users'] if u['username'] == 'user_all')
        
        # Empty list means access to all sites
        self.assertEqual(user_data['site_permissions'], [])


if __name__ == '__main__':
    unittest.main()
