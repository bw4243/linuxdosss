"""
测试用户偏好设置管理模块
"""

import pytest
import sqlite3
import tempfile
import os
from unittest.mock import patch, MagicMock

from linuxdo.user_preferences import UserPreferencesManager, PreferencesError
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


def test_get_preferences_default(temp_db):
    """测试获取默认偏好设置"""
    manager = UserPreferencesManager()
    prefs = manager.get_preferences(1)
    
    assert prefs['theme'] == 'light'
    assert prefs['items_per_page'] == 20
    assert prefs['default_sort'] == 'time_desc'
    assert prefs['default_view'] == 'list'
    assert prefs['browser_notifications'] is False
    assert prefs['email_notifications'] is False
    assert prefs['email_address'] is None
    assert prefs['email_frequency'] == 'realtime'


def test_get_preferences_existing(temp_db):
    """测试获取已存在的偏好设置"""
    # 先插入设置
    conn = sqlite3.connect(temp_db)
    conn.execute("""
        INSERT INTO user_preferences (
            user_id, theme, items_per_page, default_sort, default_view,
            browser_notifications, email_notifications, email_address, email_frequency
        )
        VALUES (1, 'dark', 50, 'score_desc', 'card', 1, 1, 'test@example.com', 'hourly')
    """)
    conn.commit()
    conn.close()
    
    manager = UserPreferencesManager()
    prefs = manager.get_preferences(1)
    
    assert prefs['theme'] == 'dark'
    assert prefs['items_per_page'] == 50
    assert prefs['default_sort'] == 'score_desc'
    assert prefs['default_view'] == 'card'
    assert prefs['browser_notifications'] is True
    assert prefs['email_notifications'] is True
    assert prefs['email_address'] == 'test@example.com'
    assert prefs['email_frequency'] == 'hourly'


def test_get_preferences_invalid_user_id(temp_db):
    """测试使用无效用户ID获取偏好设置"""
    manager = UserPreferencesManager()
    
    with pytest.raises(PreferencesError, match="Invalid user_id"):
        manager.get_preferences(0)
    
    with pytest.raises(PreferencesError, match="Invalid user_id"):
        manager.get_preferences(-1)


def test_update_preferences_new(temp_db):
    """测试更新新用户的偏好设置"""
    manager = UserPreferencesManager()
    
    prefs = {
        'theme': 'dark',
        'items_per_page': 50,
        'default_sort': 'score_desc',
        'default_view': 'card'
    }
    
    result = manager.update_preferences(1, prefs)
    assert result is True
    
    # 验证设置已保存
    saved_prefs = manager.get_preferences(1)
    assert saved_prefs['theme'] == 'dark'
    assert saved_prefs['items_per_page'] == 50
    assert saved_prefs['default_sort'] == 'score_desc'
    assert saved_prefs['default_view'] == 'card'


def test_update_preferences_existing(temp_db):
    """测试更新已存在的偏好设置"""
    manager = UserPreferencesManager()
    
    # 先创建初始设置
    initial_prefs = {
        'theme': 'light',
        'items_per_page': 20
    }
    manager.update_preferences(1, initial_prefs)
    
    # 更新部分设置
    updated_prefs = {
        'theme': 'dark',
        'default_view': 'compact'
    }
    result = manager.update_preferences(1, updated_prefs)
    assert result is True
    
    # 验证设置已更新
    saved_prefs = manager.get_preferences(1)
    assert saved_prefs['theme'] == 'dark'
    assert saved_prefs['items_per_page'] == 20  # 未更改
    assert saved_prefs['default_view'] == 'compact'


def test_update_preferences_invalid_theme(temp_db):
    """测试使用无效主题更新设置"""
    manager = UserPreferencesManager()
    
    prefs = {
        'theme': 'invalid'
    }
    
    with pytest.raises(PreferencesError, match="Invalid theme"):
        manager.update_preferences(1, prefs)


def test_update_preferences_invalid_items_per_page(temp_db):
    """测试使用无效每页数量更新设置"""
    manager = UserPreferencesManager()
    
    prefs = {
        'items_per_page': 15  # 不在有效值列表中
    }
    
    with pytest.raises(PreferencesError, match="Invalid items_per_page"):
        manager.update_preferences(1, prefs)


def test_update_preferences_invalid_sort(temp_db):
    """测试使用无效排序方式更新设置"""
    manager = UserPreferencesManager()
    
    prefs = {
        'default_sort': 'invalid'
    }
    
    with pytest.raises(PreferencesError, match="Invalid default_sort"):
        manager.update_preferences(1, prefs)


def test_update_preferences_invalid_view(temp_db):
    """测试使用无效视图模式更新设置"""
    manager = UserPreferencesManager()
    
    prefs = {
        'default_view': 'invalid'
    }
    
    with pytest.raises(PreferencesError, match="Invalid default_view"):
        manager.update_preferences(1, prefs)


def test_update_preferences_invalid_email_frequency(temp_db):
    """测试使用无效邮件频率更新设置"""
    manager = UserPreferencesManager()
    
    prefs = {
        'email_frequency': 'invalid'
    }
    
    with pytest.raises(PreferencesError, match="Invalid email_frequency"):
        manager.update_preferences(1, prefs)


def test_update_preferences_email_without_address(temp_db):
    """测试启用邮件通知但未提供邮件地址"""
    manager = UserPreferencesManager()
    
    prefs = {
        'email_notifications': True
    }
    
    with pytest.raises(PreferencesError, match="Email address is required"):
        manager.update_preferences(1, prefs)


def test_get_theme(temp_db):
    """测试获取主题"""
    manager = UserPreferencesManager()
    
    # 设置主题
    manager.update_preferences(1, {'theme': 'dark'})
    
    # 获取主题
    theme = manager.get_theme(1)
    assert theme == 'dark'


def test_set_theme(temp_db):
    """测试设置主题"""
    manager = UserPreferencesManager()
    
    result = manager.set_theme(1, 'dark')
    assert result is True
    
    # 验证主题已设置
    theme = manager.get_theme(1)
    assert theme == 'dark'


def test_set_theme_invalid(temp_db):
    """测试设置无效主题"""
    manager = UserPreferencesManager()
    
    with pytest.raises(PreferencesError, match="Invalid theme"):
        manager.set_theme(1, 'invalid')


def test_get_items_per_page(temp_db):
    """测试获取每页显示数量"""
    manager = UserPreferencesManager()
    
    # 设置每页数量
    manager.update_preferences(1, {'items_per_page': 50})
    
    # 获取每页数量
    items = manager.get_items_per_page(1)
    assert items == 50


def test_set_items_per_page(temp_db):
    """测试设置每页显示数量"""
    manager = UserPreferencesManager()
    
    result = manager.set_items_per_page(1, 100)
    assert result is True
    
    # 验证已设置
    items = manager.get_items_per_page(1)
    assert items == 100


def test_set_items_per_page_invalid(temp_db):
    """测试设置无效每页数量"""
    manager = UserPreferencesManager()
    
    with pytest.raises(PreferencesError, match="Invalid items_per_page"):
        manager.set_items_per_page(1, 15)


def test_get_default_sort(temp_db):
    """测试获取默认排序方式"""
    manager = UserPreferencesManager()
    
    # 设置排序方式
    manager.update_preferences(1, {'default_sort': 'score_desc'})
    
    # 获取排序方式
    sort = manager.get_default_sort(1)
    assert sort == 'score_desc'


def test_set_default_sort(temp_db):
    """测试设置默认排序方式"""
    manager = UserPreferencesManager()
    
    result = manager.set_default_sort(1, 'time_asc')
    assert result is True
    
    # 验证已设置
    sort = manager.get_default_sort(1)
    assert sort == 'time_asc'


def test_set_default_sort_invalid(temp_db):
    """测试设置无效排序方式"""
    manager = UserPreferencesManager()
    
    with pytest.raises(PreferencesError, match="Invalid sort option"):
        manager.set_default_sort(1, 'invalid')


def test_get_default_view(temp_db):
    """测试获取默认视图模式"""
    manager = UserPreferencesManager()
    
    # 设置视图模式
    manager.update_preferences(1, {'default_view': 'card'})
    
    # 获取视图模式
    view = manager.get_default_view(1)
    assert view == 'card'


def test_set_default_view(temp_db):
    """测试设置默认视图模式"""
    manager = UserPreferencesManager()
    
    result = manager.set_default_view(1, 'compact')
    assert result is True
    
    # 验证已设置
    view = manager.get_default_view(1)
    assert view == 'compact'


def test_set_default_view_invalid(temp_db):
    """测试设置无效视图模式"""
    manager = UserPreferencesManager()
    
    with pytest.raises(PreferencesError, match="Invalid view mode"):
        manager.set_default_view(1, 'invalid')


def test_reset_preferences(temp_db):
    """测试重置偏好设置"""
    manager = UserPreferencesManager()
    
    # 先设置一些自定义偏好
    custom_prefs = {
        'theme': 'dark',
        'items_per_page': 100,
        'default_sort': 'score_desc',
        'default_view': 'card'
    }
    manager.update_preferences(1, custom_prefs)
    
    # 重置偏好
    result = manager.reset_preferences(1)
    assert result is True
    
    # 验证已重置为默认值
    prefs = manager.get_preferences(1)
    assert prefs['theme'] == 'light'
    assert prefs['items_per_page'] == 20
    assert prefs['default_sort'] == 'time_desc'
    assert prefs['default_view'] == 'list'


def test_all_valid_themes(temp_db):
    """测试所有有效主题"""
    manager = UserPreferencesManager()
    
    for theme in ['light', 'dark', 'auto']:
        result = manager.set_theme(1, theme)
        assert result is True
        assert manager.get_theme(1) == theme


def test_all_valid_items_per_page(temp_db):
    """测试所有有效每页数量"""
    manager = UserPreferencesManager()
    
    for items in [10, 20, 50, 100]:
        result = manager.set_items_per_page(1, items)
        assert result is True
        assert manager.get_items_per_page(1) == items


def test_all_valid_sort_options(temp_db):
    """测试所有有效排序方式"""
    manager = UserPreferencesManager()
    
    for sort in ['time_desc', 'time_asc', 'score_desc', 'score_asc', 'site']:
        result = manager.set_default_sort(1, sort)
        assert result is True
        assert manager.get_default_sort(1) == sort


def test_all_valid_view_modes(temp_db):
    """测试所有有效视图模式"""
    manager = UserPreferencesManager()
    
    for view in ['list', 'card', 'compact']:
        result = manager.set_default_view(1, view)
        assert result is True
        assert manager.get_default_view(1) == view


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
