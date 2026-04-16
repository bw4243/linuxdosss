"""Tests for permission manager module."""

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from linuxdo.permission_manager import PermissionManager, PermissionError


class TestPermissionManager(unittest.TestCase):
    """Test PermissionManager class."""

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
            
            -- Insert test users
            INSERT INTO users (id, username, password_hash, nickname, role) 
            VALUES 
                (1, 'admin', 'hash1', 'Admin User', 'admin'),
                (2, 'user1', 'hash2', 'Regular User', 'user');
            
            -- Insert test sites
            INSERT INTO site_configs (site_id, site_name, display_name, site_url, site_type)
            VALUES
                ('linuxdo', 'linux.do', 'Linux中文社区', 'https://linux.do', 'linuxdo'),
                ('zuanke8', 'zuanke8.com', '赚客吧', 'https://www.zuanke8.com', 'zuanke8');
        """)
        conn.commit()
        conn.close()
        
        self.manager = PermissionManager(self.db_path)

    def tearDown(self):
        """Clean up test database."""
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        os.rmdir(self.temp_dir)

    def test_get_user_sites_no_permissions(self):
        """Test getting sites for user with no permissions (should return empty list for all sites)."""
        sites = self.manager.get_user_sites(2)
        self.assertEqual(sites, [])

    def test_set_user_sites(self):
        """Test setting user site permissions."""
        result = self.manager.set_user_sites(2, ['linuxdo'])
        self.assertTrue(result)
        
        sites = self.manager.get_user_sites(2)
        self.assertEqual(sites, ['linuxdo'])

    def test_set_multiple_sites(self):
        """Test setting multiple site permissions."""
        result = self.manager.set_user_sites(2, ['linuxdo', 'zuanke8'])
        self.assertTrue(result)
        
        sites = self.manager.get_user_sites(2)
        self.assertEqual(sorted(sites), ['linuxdo', 'zuanke8'])

    def test_set_user_sites_invalid_site(self):
        """Test setting invalid site ID."""
        with self.assertRaises(PermissionError):
            self.manager.set_user_sites(2, ['invalid_site'])

    def test_set_user_sites_invalid_user(self):
        """Test setting sites for non-existent user."""
        with self.assertRaises(PermissionError):
            self.manager.set_user_sites(999, ['linuxdo'])

    def test_has_site_permission_with_permission(self):
        """Test checking permission when user has it."""
        self.manager.set_user_sites(2, ['linuxdo'])
        self.assertTrue(self.manager.has_site_permission(2, 'linuxdo'))

    def test_has_site_permission_without_permission(self):
        """Test checking permission when user doesn't have it."""
        self.manager.set_user_sites(2, ['linuxdo'])
        self.assertFalse(self.manager.has_site_permission(2, 'zuanke8'))

    def test_has_site_permission_no_restrictions(self):
        """Test checking permission when user has no restrictions (all sites)."""
        # User with no permissions should have access to all sites
        self.assertTrue(self.manager.has_site_permission(2, 'linuxdo'))
        self.assertTrue(self.manager.has_site_permission(2, 'zuanke8'))

    def test_admin_default_all_sites(self):
        """Test that admin without explicit permissions has access to all sites."""
        sites = self.manager.get_user_sites(1)
        self.assertEqual(sites, [])  # Empty list means all sites
        
        self.assertTrue(self.manager.has_site_permission(1, 'linuxdo'))
        self.assertTrue(self.manager.has_site_permission(1, 'zuanke8'))

    def test_get_all_sites(self):
        """Test getting all available sites."""
        sites = self.manager.get_all_sites()
        self.assertEqual(len(sites), 2)
        
        site_ids = [s['id'] for s in sites]
        self.assertIn('linuxdo', site_ids)
        self.assertIn('zuanke8', site_ids)
        
        # Check site structure
        linuxdo_site = next(s for s in sites if s['id'] == 'linuxdo')
        self.assertEqual(linuxdo_site['name'], 'linux.do')
        self.assertEqual(linuxdo_site['display_name'], 'Linux中文社区')
        self.assertEqual(linuxdo_site['url'], 'https://linux.do')
        self.assertEqual(linuxdo_site['type'], 'linuxdo')
        self.assertTrue(linuxdo_site['is_active'])

    def test_clear_user_sites(self):
        """Test clearing user site permissions (granting all sites)."""
        # First set some permissions
        self.manager.set_user_sites(2, ['linuxdo'])
        sites = self.manager.get_user_sites(2)
        self.assertEqual(sites, ['linuxdo'])
        
        # Clear permissions
        self.manager.set_user_sites(2, [])
        sites = self.manager.get_user_sites(2)
        self.assertEqual(sites, [])  # Empty means all sites
        
        # Should have access to all sites now
        self.assertTrue(self.manager.has_site_permission(2, 'linuxdo'))
        self.assertTrue(self.manager.has_site_permission(2, 'zuanke8'))


if __name__ == '__main__':
    unittest.main()
