#!/usr/bin/env python3
"""Test database migrations."""

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from linuxdo.db_migrate import DatabaseMigrator


class TestDatabaseMigrations(unittest.TestCase):
    """Test database migration functionality."""

    def setUp(self):
        """Set up test database."""
        self.temp_db = tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.db')
        self.temp_db.close()
        self.db_path = self.temp_db.name
        self.migrator = DatabaseMigrator(db_path=self.db_path)

    def tearDown(self):
        """Clean up test database."""
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_run_migrations(self):
        """Test running migrations on fresh database."""
        result = self.migrator.migrate()
        
        self.assertEqual(result['status'], 'success')
        self.assertGreater(result['applied'], 0)
        self.assertEqual(result['total'], result['applied'])

    def test_migration_idempotency(self):
        """Test that migrations are idempotent."""
        # Run migrations first time
        result1 = self.migrator.migrate()
        self.assertGreater(result1['applied'], 0)
        
        # Run migrations second time
        result2 = self.migrator.migrate()
        self.assertEqual(result2['applied'], 0)
        self.assertEqual(result2['message'], 'Database is up to date')

    def test_migration_status(self):
        """Test migration status reporting."""
        # Before migrations
        status_before = self.migrator.status()
        self.assertEqual(status_before['total_applied'], 0)
        self.assertGreater(status_before['total_pending'], 0)
        
        # Run migrations
        self.migrator.migrate()
        
        # After migrations
        status_after = self.migrator.status()
        self.assertGreater(status_after['total_applied'], 0)
        self.assertEqual(status_after['total_pending'], 0)

    def test_required_tables_created(self):
        """Test that all required tables are created."""
        # Run migrations
        self.migrator.migrate()
        
        # Check tables
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        expected_tables = [
            'users',
            'user_sessions',
            'user_post_status',
            'audit_logs',
            'user_site_permissions',
            'message_priorities',
            'user_filter_rules',
            'site_configs',
            'site_health_logs',
            'user_preferences',
            'statistics_cache',
            'schema_migrations'
        ]
        
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        
        for table in expected_tables:
            self.assertIn(table, tables, f"Table {table} not found")
        
        conn.close()

    def test_default_site_configs(self):
        """Test that default site configs are created."""
        # Run migrations
        self.migrator.migrate()
        
        # Check site configs
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT site_id, display_name FROM site_configs ORDER BY site_id")
        sites = cursor.fetchall()
        
        # Migrations 001–005 insert linuxdo + zuanke8 + xianbao.
        site_ids = [row[0] for row in sites]
        self.assertIn('linuxdo', site_ids)
        self.assertIn('zuanke8', site_ids)
        self.assertIn('xianbao', site_ids)
        
        conn.close()

    def test_indexes_created(self):
        """Test that required indexes are created."""
        # Run migrations
        self.migrator.migrate()
        
        # Check indexes
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        expected_indexes = [
            'idx_user_site_permissions_user_id',
            'idx_user_site_permissions_site_id',
            'idx_message_priorities_user_post',
            'idx_site_configs_site_id',
            'idx_site_health_logs_site_time',
            'idx_statistics_cache_key_expires'
        ]
        
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index'")
        indexes = [row[0] for row in cursor.fetchall()]
        
        for index in expected_indexes:
            self.assertIn(index, indexes, f"Index {index} not found")
        
        conn.close()

    def test_foreign_keys(self):
        """Test that foreign key constraints are properly set."""
        # Run migrations
        self.migrator.migrate()
        
        # Check foreign keys
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Enable foreign keys
        cursor.execute("PRAGMA foreign_keys = ON")
        
        # Test foreign key constraint on user_site_permissions
        cursor.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                      ('test_user', 'hash', 'user'))
        user_id = cursor.lastrowid
        
        # This should work
        cursor.execute("INSERT INTO user_site_permissions (user_id, site_id) VALUES (?, ?)",
                      (user_id, 'linuxdo'))
        
        # This should fail (invalid user_id)
        with self.assertRaises(sqlite3.IntegrityError):
            cursor.execute("INSERT INTO user_site_permissions (user_id, site_id) VALUES (?, ?)",
                          (99999, 'linuxdo'))
        
        conn.close()


def run_tests():
    """Run all migration tests."""
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestDatabaseMigrations)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


if __name__ == '__main__':
    success = run_tests()
    sys.exit(0 if success else 1)
