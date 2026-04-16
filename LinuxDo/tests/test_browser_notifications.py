"""
Tests for browser notification functionality.
"""

import unittest
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from linuxdo.notification_manager import NotificationManager, NotificationError
from linuxdo.storage import init_db


class TestBrowserNotifications(unittest.TestCase):
    """Test browser notification functionality."""
    
    def setUp(self):
        """Set up test database."""
        # Use in-memory database for testing
        os.environ['DB_PATH'] = ':memory:'
        init_db()
        
        self.notification_manager = NotificationManager()
        
        # Create a test user
        from linuxdo.user_manager import UserManager, UserCreateRequest
        self.user_manager = UserManager()
        request = UserCreateRequest(
            username='testuser',
            password='testpass123',
            role='user'
        )
        user = self.user_manager.create_user(request)
        self.test_user_id = user.id
    
    def test_get_notification_settings_default(self):
        """Test getting default notification settings."""
        settings = self.notification_manager.get_notification_settings(self.test_user_id)
        
        self.assertIsInstance(settings, dict)
        self.assertFalse(settings['browser_notifications'])
        self.assertFalse(settings['email_notifications'])
        self.assertIsNone(settings['email_address'])
        self.assertEqual(settings['email_frequency'], 'realtime')
    
    def test_update_notification_settings_browser(self):
        """Test updating browser notification settings."""
        success = self.notification_manager.update_notification_settings(
            self.test_user_id,
            {'browser_notifications': True}
        )
        
        self.assertTrue(success)
        
        # Verify the update
        settings = self.notification_manager.get_notification_settings(self.test_user_id)
        self.assertTrue(settings['browser_notifications'])
    
    def test_update_notification_settings_email(self):
        """Test updating email notification settings."""
        success = self.notification_manager.update_notification_settings(
            self.test_user_id,
            {
                'email_notifications': True,
                'email_address': 'test@example.com',
                'email_frequency': 'hourly'
            }
        )
        
        self.assertTrue(success)
        
        # Verify the update
        settings = self.notification_manager.get_notification_settings(self.test_user_id)
        self.assertTrue(settings['email_notifications'])
        self.assertEqual(settings['email_address'], 'test@example.com')
        self.assertEqual(settings['email_frequency'], 'hourly')
    
    def test_update_notification_settings_invalid_frequency(self):
        """Test updating with invalid email frequency."""
        with self.assertRaises(NotificationError):
            self.notification_manager.update_notification_settings(
                self.test_user_id,
                {'email_frequency': 'invalid'}
            )
    
    def test_update_notification_settings_email_without_address(self):
        """Test enabling email notifications without providing address."""
        with self.assertRaises(NotificationError):
            self.notification_manager.update_notification_settings(
                self.test_user_id,
                {'email_notifications': True}
            )
    
    def test_send_browser_notification_disabled(self):
        """Test sending browser notification when disabled."""
        message = {
            'title': 'Test Notification',
            'body': 'Test body',
            'url': '/test'
        }
        
        result = self.notification_manager.send_browser_notification(
            self.test_user_id,
            message
        )
        
        # Should return False when notifications are disabled
        self.assertFalse(result)
    
    def test_send_browser_notification_enabled(self):
        """Test sending browser notification when enabled."""
        # Enable browser notifications
        self.notification_manager.update_notification_settings(
            self.test_user_id,
            {'browser_notifications': True}
        )
        
        message = {
            'title': 'Test Notification',
            'body': 'Test body',
            'url': '/test'
        }
        
        result = self.notification_manager.send_browser_notification(
            self.test_user_id,
            message
        )
        
        # Should return True when notifications are enabled
        self.assertTrue(result)
    
    def test_send_browser_notification_missing_fields(self):
        """Test sending browser notification with missing required fields."""
        # Enable browser notifications
        self.notification_manager.update_notification_settings(
            self.test_user_id,
            {'browser_notifications': True}
        )
        
        # Missing body
        with self.assertRaises(NotificationError):
            self.notification_manager.send_browser_notification(
                self.test_user_id,
                {'title': 'Test', 'url': '/test'}
            )
        
        # Missing title
        with self.assertRaises(NotificationError):
            self.notification_manager.send_browser_notification(
                self.test_user_id,
                {'body': 'Test', 'url': '/test'}
            )
        
        # Missing url
        with self.assertRaises(NotificationError):
            self.notification_manager.send_browser_notification(
                self.test_user_id,
                {'title': 'Test', 'body': 'Test'}
            )
    
    def test_send_browser_notification_invalid_user(self):
        """Test sending browser notification with invalid user ID."""
        message = {
            'title': 'Test',
            'body': 'Test',
            'url': '/test'
        }
        
        with self.assertRaises(NotificationError):
            self.notification_manager.send_browser_notification(
                -1,
                message
            )
        
        with self.assertRaises(NotificationError):
            self.notification_manager.send_browser_notification(
                'invalid',
                message
            )
    
    def test_get_users_for_notification(self):
        """Test getting users for notification by frequency."""
        # Create multiple users with different settings
        from linuxdo.user_manager import UserCreateRequest
        
        request2 = UserCreateRequest(
            username='user2',
            password='pass123',
            role='user'
        )
        user2 = self.user_manager.create_user(request2)
        user2_id = user2.id
        
        request3 = UserCreateRequest(
            username='user3',
            password='pass123',
            role='user'
        )
        user3 = self.user_manager.create_user(request3)
        user3_id = user3.id
        
        # Set different notification preferences
        self.notification_manager.update_notification_settings(
            self.test_user_id,
            {
                'email_notifications': True,
                'email_address': 'user1@example.com',
                'email_frequency': 'realtime'
            }
        )
        
        self.notification_manager.update_notification_settings(
            user2_id,
            {
                'email_notifications': True,
                'email_address': 'user2@example.com',
                'email_frequency': 'hourly'
            }
        )
        
        self.notification_manager.update_notification_settings(
            user3_id,
            {
                'email_notifications': True,
                'email_address': 'user3@example.com',
                'email_frequency': 'daily'
            }
        )
        
        # Test getting users by frequency
        realtime_users = self.notification_manager.get_users_for_notification('realtime')
        self.assertEqual(len(realtime_users), 1)
        self.assertIn(self.test_user_id, realtime_users)
        
        hourly_users = self.notification_manager.get_users_for_notification('hourly')
        self.assertEqual(len(hourly_users), 1)
        self.assertIn(user2_id, hourly_users)
        
        daily_users = self.notification_manager.get_users_for_notification('daily')
        self.assertEqual(len(daily_users), 1)
        self.assertIn(user3_id, daily_users)
    
    def test_notification_settings_persistence(self):
        """Test that notification settings persist across manager instances."""
        # Update settings
        self.notification_manager.update_notification_settings(
            self.test_user_id,
            {
                'browser_notifications': True,
                'email_notifications': True,
                'email_address': 'test@example.com',
                'email_frequency': 'daily'
            }
        )
        
        # Create new manager instance
        new_manager = NotificationManager()
        
        # Verify settings persist
        settings = new_manager.get_notification_settings(self.test_user_id)
        self.assertTrue(settings['browser_notifications'])
        self.assertTrue(settings['email_notifications'])
        self.assertEqual(settings['email_address'], 'test@example.com')
        self.assertEqual(settings['email_frequency'], 'daily')


def run_tests():
    """Run all tests."""
    unittest.main(argv=[''], verbosity=2, exit=False)


if __name__ == '__main__':
    run_tests()
