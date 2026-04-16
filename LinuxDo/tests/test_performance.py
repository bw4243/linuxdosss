"""Performance tests for site permission management system."""
import unittest
import os
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta
from unittest.mock import patch
from linuxdo.permission_manager import PermissionManager
from linuxdo import storage

class TestQueryPerformance(unittest.TestCase):
    def setUp(self):
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        self.temp_db.close()
        self.db_path = self.temp_db.name
        self.test_pool = storage.ConnectionPool(self.db_path)
        self.patcher = patch('linuxdo.storage.get_connection_pool', return_value=self.test_pool)
        self.mock_get_pool = self.patcher.start()
        self._init_database()
        self.permission_manager = PermissionManager(self.db_path)
    
    def tearDown(self):
        self.patcher.stop()
        self.test_pool.close_all()
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)
    
    def _init_database(self):
        conn = sqlite3.connect(self.db_path)
        conn.executescript('''
            CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, password_hash TEXT, role TEXT);
            CREATE TABLE user_site_permissions (id INTEGER PRIMARY KEY, user_id INTEGER, site_id TEXT);
            CREATE TABLE site_configs (id INTEGER PRIMARY KEY, site_id TEXT, site_name TEXT, display_name TEXT, site_url TEXT, site_type TEXT, is_active BOOLEAN);
            INSERT INTO site_configs VALUES (1, 'linuxdo', 'linux.do', 'Linux', 'https://linux.do', 'linuxdo', 1);
            INSERT INTO users VALUES (1, 'user1', 'hash', 'user');
        ''')
        conn.commit()
        conn.close()
    
    def test_permission_check_performance(self):
        start = time.time()
        for _ in range(100):
            self.permission_manager.has_site_permission(1, 'linuxdo')
        elapsed = time.time() - start
        self.assertLess(elapsed, 1.0)
        print(f'Permission checks: {elapsed:.3f}s for 100 checks')

if __name__ == '__main__':
    unittest.main(verbosity=2)
