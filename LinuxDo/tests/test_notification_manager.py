"""
测试通知管理器模块
"""

import pytest
import sqlite3
import tempfile
import os
from unittest.mock import patch, MagicMock

from linuxdo.notification_manager import NotificationManager, NotificationError
from linuxdo import storage


@pytest.fixture
def temp_db(monkeypatch):
    """创建临时数据库"""
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    
    # 初始化数据库
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        
        CREATE TABLE IF NOT EXISTS user_preferences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            theme TEXT DEFAULT 'light',
            items_per_page INTEGER DEFAULT 20,
            default_sort TEXT DEFAULT 'time_desc',
            default_view TEXT DEFAULT 'list',
            browser_notifications BOOLEAN DEFAULT 0,
            email_notifications BOOLEAN DEFAULT 0,
            email_address TEXT,
            email_frequency TEXT DEFAULT 'realtime',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        
        INSERT INTO users (id, username, password_hash, role) VALUES
            (1, 'testuser', 'hash1', 'user'),
            (2, 'admin', 'hash2', 'admin');
    """)
    conn.commit()
    conn.close()
    
    # Monkeypatch the connection pool to use our test database
    test_pool = storage.ConnectionPool(path)
    monkeypatch.setattr(storage, '_connection_pool', test_pool)
    
    yield path
    
    # 清理
    test_pool.close_all()
    try:
        os.unlink(path)
    except:
        pass


def test_get_notification_settings_default(temp_db):
    """测试获取默认通知设置"""
    manager = NotificationManager()
    settings = manager.get_notification_settings(1)
    
    assert settings['browser_notifications'] is False
    assert settings['email_notifications'] is False
    assert settings['email_address'] is None
    assert settings['email_frequency'] == 'realtime'


def test_get_notification_settings_existing(temp_db):
    """测试获取已存在的通知设置"""
    # 先插入设置
    conn = sqlite3.connect(temp_db)
    conn.execute("""
        INSERT INTO user_preferences (user_id, browser_notifications, email_notifications, email_address, email_frequency)
        VALUES (1, 1, 1, 'test@example.com', 'hourly')
    """)
    conn.commit()
    conn.close()
    
    manager = NotificationManager()
    settings = manager.get_notification_settings(1)
    
    assert settings['browser_notifications'] is True
    assert settings['email_notifications'] is True
    assert settings['email_address'] == 'test@example.com'
    assert settings['email_frequency'] == 'hourly'


def test_get_notification_settings_invalid_user_id(temp_db):
    """测试使用无效用户ID获取设置"""
    manager = NotificationManager()
    
    with pytest.raises(NotificationError, match="Invalid user_id"):
        manager.get_notification_settings(0)
    
    with pytest.raises(NotificationError, match="Invalid user_id"):
        manager.get_notification_settings(-1)


def test_update_notification_settings_new(temp_db):
    """测试更新新用户的通知设置"""
    manager = NotificationManager()
    
    settings = {
        'browser_notifications': True,
        'email_notifications': True,
        'email_address': 'test@example.com',
        'email_frequency': 'daily'
    }
    
    result = manager.update_notification_settings(1, settings)
    assert result is True
    
    # 验证设置已保存
    saved_settings = manager.get_notification_settings(1)
    assert saved_settings['browser_notifications'] is True
    assert saved_settings['email_notifications'] is True
    assert saved_settings['email_address'] == 'test@example.com'
    assert saved_settings['email_frequency'] == 'daily'


def test_update_notification_settings_existing(temp_db):
    """测试更新已存在的通知设置"""
    manager = NotificationManager()
    
    # 先创建初始设置
    initial_settings = {
        'browser_notifications': False,
        'email_notifications': False,
        'email_address': None,
        'email_frequency': 'realtime'
    }
    manager.update_notification_settings(1, initial_settings)
    
    # 更新设置
    updated_settings = {
        'browser_notifications': True,
        'email_frequency': 'hourly'
    }
    result = manager.update_notification_settings(1, updated_settings)
    assert result is True
    
    # 验证设置已更新
    saved_settings = manager.get_notification_settings(1)
    assert saved_settings['browser_notifications'] is True
    assert saved_settings['email_notifications'] is False  # 未更改
    assert saved_settings['email_frequency'] == 'hourly'


def test_update_notification_settings_invalid_frequency(temp_db):
    """测试使用无效频率更新设置"""
    manager = NotificationManager()
    
    settings = {
        'email_frequency': 'invalid'
    }
    
    with pytest.raises(NotificationError, match="Invalid email_frequency"):
        manager.update_notification_settings(1, settings)


def test_update_notification_settings_email_without_address(temp_db):
    """测试启用邮件通知但未提供邮件地址"""
    manager = NotificationManager()
    
    settings = {
        'email_notifications': True
    }
    
    with pytest.raises(NotificationError, match="Email address is required"):
        manager.update_notification_settings(1, settings)


def test_update_notification_settings_invalid_user_id(temp_db):
    """测试使用无效用户ID更新设置"""
    manager = NotificationManager()
    
    with pytest.raises(NotificationError, match="Invalid user_id"):
        manager.update_notification_settings(0, {})


def test_send_browser_notification_enabled(temp_db):
    """测试发送浏览器通知（已启用）"""
    manager = NotificationManager()
    
    # 启用浏览器通知
    manager.update_notification_settings(1, {'browser_notifications': True})
    
    message = {
        'title': 'Test Notification',
        'body': 'This is a test',
        'url': 'https://example.com'
    }
    
    result = manager.send_browser_notification(1, message)
    assert result is True


def test_send_browser_notification_disabled(temp_db):
    """测试发送浏览器通知（未启用）"""
    manager = NotificationManager()
    
    message = {
        'title': 'Test Notification',
        'body': 'This is a test',
        'url': 'https://example.com'
    }
    
    result = manager.send_browser_notification(1, message)
    assert result is False


def test_send_browser_notification_missing_fields(temp_db):
    """测试发送浏览器通知（缺少必需字段）"""
    manager = NotificationManager()
    
    # 启用浏览器通知
    manager.update_notification_settings(1, {'browser_notifications': True})
    
    message = {
        'title': 'Test Notification'
        # 缺少 body 和 url
    }
    
    with pytest.raises(NotificationError, match="missing required field"):
        manager.send_browser_notification(1, message)


def test_send_email_notification_enabled(temp_db):
    """测试发送邮件通知（已启用）"""
    manager = NotificationManager()
    
    # 启用邮件通知
    manager.update_notification_settings(1, {
        'email_notifications': True,
        'email_address': 'test@example.com'
    })
    
    messages = [
        {
            'title': 'Test Message 1',
            'url': 'https://example.com/1',
            'created_at': '2024-01-01 12:00:00'
        },
        {
            'title': 'Test Message 2',
            'url': 'https://example.com/2',
            'created_at': '2024-01-01 13:00:00'
        }
    ]
    
    result = manager.send_email_notification(1, messages)
    assert result is True


def test_send_email_notification_disabled(temp_db):
    """测试发送邮件通知（未启用）"""
    manager = NotificationManager()
    
    messages = [
        {
            'title': 'Test Message',
            'url': 'https://example.com',
            'created_at': '2024-01-01 12:00:00'
        }
    ]
    
    result = manager.send_email_notification(1, messages)
    assert result is False


def test_send_email_notification_no_address(temp_db):
    """测试发送邮件通知（未设置邮件地址）"""
    manager = NotificationManager()
    
    # 启用邮件通知但不设置地址
    manager.update_notification_settings(1, {'email_notifications': True, 'email_address': 'test@example.com'})
    
    # 然后清除地址
    conn = sqlite3.connect(temp_db)
    conn.execute("UPDATE user_preferences SET email_address = NULL WHERE user_id = 1")
    conn.commit()
    conn.close()
    
    messages = [
        {
            'title': 'Test Message',
            'url': 'https://example.com',
            'created_at': '2024-01-01 12:00:00'
        }
    ]
    
    result = manager.send_email_notification(1, messages)
    assert result is False


def test_send_email_notification_empty_messages(temp_db):
    """测试发送邮件通知（空消息列表）"""
    manager = NotificationManager()
    
    result = manager.send_email_notification(1, [])
    assert result is False


def test_get_users_for_notification(temp_db):
    """测试获取需要接收通知的用户列表"""
    manager = NotificationManager()
    
    # 设置不同用户的通知偏好
    manager.update_notification_settings(1, {
        'email_notifications': True,
        'email_address': 'user1@example.com',
        'email_frequency': 'realtime'
    })
    
    manager.update_notification_settings(2, {
        'email_notifications': True,
        'email_address': 'user2@example.com',
        'email_frequency': 'hourly'
    })
    
    # 获取实时通知用户
    realtime_users = manager.get_users_for_notification('realtime')
    assert 1 in realtime_users
    assert 2 not in realtime_users
    
    # 获取每小时通知用户
    hourly_users = manager.get_users_for_notification('hourly')
    assert 2 in hourly_users
    assert 1 not in hourly_users


def test_get_users_for_notification_invalid_frequency(temp_db):
    """测试使用无效频率获取用户列表"""
    manager = NotificationManager()
    
    with pytest.raises(NotificationError, match="Invalid frequency"):
        manager.get_users_for_notification('invalid')


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
