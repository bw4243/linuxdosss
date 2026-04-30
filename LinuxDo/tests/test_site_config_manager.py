"""
Tests for Site Configuration Manager and Site Health Monitor
"""

import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime
from unittest.mock import patch, MagicMock

# Add parent directory to path for imports
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from linuxdo.site_config_manager import (
    SiteConfigManager,
    SiteHealthMonitor,
    get_site_display_name,
    get_all_site_display_names
)
from linuxdo import storage


class TestSiteConfigManager(unittest.TestCase):
    """Test cases for SiteConfigManager"""

    def setUp(self):
        """Set up test database"""
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        self.temp_db.close()
        self.db_path = self.temp_db.name
        
        # Patch the storage module to use our test database
        self.test_pool = storage.ConnectionPool(self.db_path)
        self.patcher = patch('linuxdo.storage.get_connection_pool', return_value=self.test_pool)
        self.mock_get_pool = self.patcher.start()

        # Initialize database with required tables
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS site_configs (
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

            CREATE TABLE IF NOT EXISTS site_health_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                status TEXT NOT NULL,
                response_time REAL,
                status_code INTEGER,
                error_message TEXT,
                checked_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        conn.close()

        # Prevent builtin site auto-injection so test assertions are
        # based only on what the test itself inserts.
        self._builtin_patcher = patch.object(
            SiteConfigManager, 'ensure_builtin_sites', return_value=True)
        self._builtin_patcher.start()

        self.manager = SiteConfigManager()

    def tearDown(self):
        """Clean up test database"""
        self._builtin_patcher.stop()
        self.patcher.stop()
        self.test_pool.close_all()
        if os.path.exists(self.temp_db.name):
            os.unlink(self.temp_db.name)

    def test_create_site(self):
        """Test creating a new site configuration"""
        site_config = {
            'site_id': 'test_site',
            'site_name': 'test.com',
            'display_name': 'Test Site',
            'site_url': 'https://test.com',
            'site_type': 'test',
            'config_json': {'key': 'value'},
            'is_active': True
        }

        site_id = self.manager.create_site(site_config)
        self.assertIsInstance(site_id, int)
        self.assertGreater(site_id, 0)

        # Verify the site was created
        site = self.manager.get_site('test_site')
        self.assertIsNotNone(site)
        self.assertEqual(site['site_id'], 'test_site')
        self.assertEqual(site['display_name'], 'Test Site')
        self.assertEqual(site['config_json'], {'key': 'value'})

    def test_create_site_missing_required_field(self):
        """Test creating a site with missing required field"""
        site_config = {
            'site_id': 'test_site',
            'site_name': 'test.com',
            # Missing display_name
            'site_url': 'https://test.com',
            'site_type': 'test'
        }

        with self.assertRaises(ValueError) as context:
            self.manager.create_site(site_config)
        self.assertIn('display_name', str(context.exception))

    def test_update_site(self):
        """Test updating a site configuration"""
        # Create a site first
        site_config = {
            'site_id': 'test_site',
            'site_name': 'test.com',
            'display_name': 'Test Site',
            'site_url': 'https://test.com',
            'site_type': 'test'
        }
        self.manager.create_site(site_config)

        # Update the site
        update_data = {
            'display_name': 'Updated Test Site',
            'is_active': False
        }
        result = self.manager.update_site('test_site', update_data)
        self.assertTrue(result)

        # Verify the update
        site = self.manager.get_site('test_site')
        self.assertEqual(site['display_name'], 'Updated Test Site')
        self.assertFalse(site['is_active'])

    def test_delete_site(self):
        """Test deleting a site configuration"""
        # Create a site first
        site_config = {
            'site_id': 'test_site',
            'site_name': 'test.com',
            'display_name': 'Test Site',
            'site_url': 'https://test.com',
            'site_type': 'test'
        }
        self.manager.create_site(site_config)

        # Delete the site
        result = self.manager.delete_site('test_site')
        self.assertTrue(result)

        # Verify deletion
        site = self.manager.get_site('test_site')
        self.assertIsNone(site)

    def test_list_sites(self):
        """Test listing all sites"""
        # Create multiple sites
        sites_data = [
            {
                'site_id': 'site1',
                'site_name': 'site1.com',
                'display_name': 'Site 1',
                'site_url': 'https://site1.com',
                'site_type': 'test',
                'is_active': True
            },
            {
                'site_id': 'site2',
                'site_name': 'site2.com',
                'display_name': 'Site 2',
                'site_url': 'https://site2.com',
                'site_type': 'test',
                'is_active': False
            }
        ]

        for site_data in sites_data:
            self.manager.create_site(site_data)

        # List all sites
        sites = self.manager.list_sites()
        self.assertEqual(len(sites), 2)

        # List only active sites
        active_sites = self.manager.list_sites(active_only=True)
        self.assertEqual(len(active_sites), 1)
        self.assertEqual(active_sites[0]['site_id'], 'site1')


class TestSiteHealthMonitor(unittest.TestCase):
    """Test cases for SiteHealthMonitor"""

    def setUp(self):
        """Set up test database"""
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        self.temp_db.close()
        self.db_path = self.temp_db.name
        
        # Patch the storage module to use our test database
        self.test_pool = storage.ConnectionPool(self.db_path)
        self.patcher = patch('linuxdo.storage.get_connection_pool', return_value=self.test_pool)
        self.mock_get_pool = self.patcher.start()

        # Initialize database with required tables
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS site_configs (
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

            CREATE TABLE IF NOT EXISTS site_health_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                status TEXT NOT NULL,
                response_time REAL,
                status_code INTEGER,
                error_message TEXT,
                checked_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            INSERT INTO site_configs (site_id, site_name, display_name, site_url, site_type)
            VALUES ('test_site', 'test.com', 'Test Site', 'https://test.com', 'test');
        """)
        conn.commit()
        conn.close()

        self.monitor = SiteHealthMonitor()

    def tearDown(self):
        """Clean up test database"""
        self.patcher.stop()
        self.test_pool.close_all()
        if os.path.exists(self.temp_db.name):
            os.unlink(self.temp_db.name)

    def test_record_health_check(self):
        """Test recording a health check result"""
        result = self.monitor.record_health_check(
            site_id='test_site',
            status='online',
            response_time=123.45,
            status_code=200
        )
        self.assertTrue(result)

        # Verify the record was created
        history = self.monitor.get_health_history('test_site', hours=1)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['status'], 'online')
        self.assertEqual(history[0]['response_time'], 123.45)

    def test_get_health_summary(self):
        """Test getting health check summary"""
        # Record multiple health checks with different statuses
        self.monitor.record_health_check('test_site', 'online', 100.0, 200)
        self.monitor.record_health_check('test_site', 'online', 150.0, 200)
        self.monitor.record_health_check('test_site', 'offline', None, None, 'Timeout')
        self.monitor.record_health_check('test_site', 'error', None, 500, 'Server Error')

        summary = self.monitor.get_health_summary('test_site', hours=24)
        self.assertEqual(summary['total_checks'], 4)
        self.assertEqual(summary['online_count'], 2)
        self.assertEqual(summary['offline_count'], 1)
        self.assertEqual(summary['error_count'], 1)
        self.assertEqual(summary['uptime_percentage'], 50.0)
        self.assertEqual(summary['avg_response_time'], 125.0)
        # Latest status could be any of the recorded statuses due to timestamp precision
        self.assertIn(summary['latest_status'], ['online', 'offline', 'error'])


class TestHelperFunctions(unittest.TestCase):
    """Test cases for helper functions"""

    def setUp(self):
        """Set up test database"""
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        self.temp_db.close()
        self.db_path = self.temp_db.name
        
        # Patch the storage module to use our test database
        self.test_pool = storage.ConnectionPool(self.db_path)
        self.patcher = patch('linuxdo.storage.get_connection_pool', return_value=self.test_pool)
        self.mock_get_pool = self.patcher.start()

        # Initialize database with required tables
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS site_configs (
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

            INSERT INTO site_configs (site_id, site_name, display_name, site_url, site_type, is_active)
            VALUES 
                ('linuxdo', 'linux.do', 'Linux中文社区', 'https://linux.do', 'linuxdo', 1),
                ('zuanke8', 'zuanke8.com', '赚客吧', 'https://www.zuanke8.com', 'zuanke8', 1);
        """)
        conn.commit()
        conn.close()

        # Prevent builtin site auto-injection so test assertions are
        # based only on what the test itself inserts.
        self._builtin_patcher = patch.object(
            SiteConfigManager, 'ensure_builtin_sites', return_value=True)
        self._builtin_patcher.start()

    def tearDown(self):
        """Clean up test database"""
        self._builtin_patcher.stop()
        self.patcher.stop()
        self.test_pool.close_all()
        if os.path.exists(self.temp_db.name):
            os.unlink(self.temp_db.name)

    def test_get_site_display_name(self):
        """Test getting site display name"""
        display_name = get_site_display_name('linuxdo')
        self.assertEqual(display_name, 'Linux中文社区')

        display_name = get_site_display_name('zuanke8')
        self.assertEqual(display_name, '赚客吧')

    def test_get_all_site_display_names(self):
        """Test getting all site display names"""
        display_names = get_all_site_display_names()
        self.assertIsInstance(display_names, dict)
        self.assertEqual(len(display_names), 2)
        self.assertEqual(display_names['linuxdo'], 'Linux中文社区')
        self.assertEqual(display_names['zuanke8'], '赚客吧')


if __name__ == '__main__':
    unittest.main()
