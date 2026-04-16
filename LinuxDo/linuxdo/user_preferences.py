"""
用户偏好设置管理模块

提供用户个性化设置管理功能。
"""

import logging
import sqlite3
import json
from typing import Dict, Optional, Any
from contextlib import contextmanager

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)

from .storage import _get_connection


class PreferencesError(Exception):
    """偏好设置错误"""
    pass


class UserPreferencesManager:
    """用户偏好设置管理器
    
    管理用户的个性化设置，包括主题、界面布局、显示选项等。
    """
    
    # 默认偏好设置
    DEFAULT_PREFERENCES = {
        "theme": "light",
        "items_per_page": 20,
        "default_sort": "time_desc",
        "default_view": "list",
        "browser_notifications": False,
        "email_notifications": False,
        "email_address": None,
        "email_frequency": "realtime"
    }
    
    # 有效的设置值
    VALID_THEMES = {'light', 'dark', 'auto'}
    VALID_ITEMS_PER_PAGE = {10, 20, 50, 100}
    VALID_SORT_OPTIONS = {'time_desc', 'time_asc', 'score_desc', 'score_asc', 'site'}
    VALID_VIEW_MODES = {'list', 'card', 'compact'}
    VALID_EMAIL_FREQUENCIES = {'realtime', 'hourly', 'daily'}
    
    def __init__(self):
        """初始化用户偏好设置管理器"""
        self._ensure_tables()
    
    def _ensure_tables(self):
        """确保必要的数据库表存在"""
        with _get_connection() as conn:
            # user_preferences表应该已经在迁移中创建
            # 这里只是确认表存在
            cursor = conn.execute("""
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name='user_preferences'
            """)
            if not cursor.fetchone():
                log.warning("user_preferences table does not exist, preferences may not work properly")
    
    def get_preferences(self, user_id: int) -> Dict[str, Any]:
        """获取用户的偏好设置
        
        Args:
            user_id: 用户ID
            
        Returns:
            包含用户偏好设置的字典
            
        Raises:
            PreferencesError: 获取设置失败时
        """
        if not isinstance(user_id, int) or user_id <= 0:
            raise PreferencesError(f"Invalid user_id: {user_id}")
        
        try:
            with _get_connection() as conn:
                cursor = conn.execute("""
                    SELECT 
                        theme,
                        items_per_page,
                        default_sort,
                        default_view,
                        browser_notifications,
                        email_notifications,
                        email_address,
                        email_frequency
                    FROM user_preferences
                    WHERE user_id = ?
                """, (user_id,))
                
                row = cursor.fetchone()
                
                if row:
                    return {
                        "theme": row["theme"] or self.DEFAULT_PREFERENCES["theme"],
                        "items_per_page": row["items_per_page"] or self.DEFAULT_PREFERENCES["items_per_page"],
                        "default_sort": row["default_sort"] or self.DEFAULT_PREFERENCES["default_sort"],
                        "default_view": row["default_view"] or self.DEFAULT_PREFERENCES["default_view"],
                        "browser_notifications": bool(row["browser_notifications"]),
                        "email_notifications": bool(row["email_notifications"]),
                        "email_address": row["email_address"],
                        "email_frequency": row["email_frequency"] or self.DEFAULT_PREFERENCES["email_frequency"]
                    }
                else:
                    # 返回默认设置
                    return self.DEFAULT_PREFERENCES.copy()
                    
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get preferences for user {user_id}: {e}")
            raise PreferencesError(f"Failed to get preferences: {e}")
    
    def update_preferences(self, user_id: int, preferences: Dict[str, Any]) -> bool:
        """更新用户的偏好设置
        
        Args:
            user_id: 用户ID
            preferences: 包含偏好设置的字典，可包含以下键：
                - theme: str ('light', 'dark', 'auto')
                - items_per_page: int (10, 20, 50, 100)
                - default_sort: str ('time_desc', 'time_asc', 'score_desc', 'score_asc', 'site')
                - default_view: str ('list', 'card', 'compact')
                - browser_notifications: bool
                - email_notifications: bool
                - email_address: str
                - email_frequency: str ('realtime', 'hourly', 'daily')
                
        Returns:
            True表示更新成功，False表示失败
            
        Raises:
            PreferencesError: 更新设置失败或验证失败时
        """
        if not isinstance(user_id, int) or user_id <= 0:
            raise PreferencesError(f"Invalid user_id: {user_id}")
        
        if not isinstance(preferences, dict):
            raise PreferencesError("Preferences must be a dictionary")
        
        # 验证设置值
        if 'theme' in preferences and preferences['theme'] not in self.VALID_THEMES:
            raise PreferencesError(f"Invalid theme. Must be one of: {self.VALID_THEMES}")
        
        if 'items_per_page' in preferences:
            items = preferences['items_per_page']
            if not isinstance(items, int) or items not in self.VALID_ITEMS_PER_PAGE:
                raise PreferencesError(f"Invalid items_per_page. Must be one of: {self.VALID_ITEMS_PER_PAGE}")
        
        if 'default_sort' in preferences and preferences['default_sort'] not in self.VALID_SORT_OPTIONS:
            raise PreferencesError(f"Invalid default_sort. Must be one of: {self.VALID_SORT_OPTIONS}")
        
        if 'default_view' in preferences and preferences['default_view'] not in self.VALID_VIEW_MODES:
            raise PreferencesError(f"Invalid default_view. Must be one of: {self.VALID_VIEW_MODES}")
        
        if 'email_frequency' in preferences and preferences['email_frequency'] not in self.VALID_EMAIL_FREQUENCIES:
            raise PreferencesError(f"Invalid email_frequency. Must be one of: {self.VALID_EMAIL_FREQUENCIES}")
        
        # 如果启用邮件通知，必须提供邮件地址
        if preferences.get('email_notifications') and not preferences.get('email_address'):
            # 检查是否已有邮件地址
            current_prefs = self.get_preferences(user_id)
            if not current_prefs.get('email_address'):
                raise PreferencesError("Email address is required when email notifications are enabled")
        
        try:
            with _get_connection() as conn:
                # 检查用户偏好记录是否存在
                cursor = conn.execute(
                    "SELECT id FROM user_preferences WHERE user_id = ?",
                    (user_id,)
                )
                exists = cursor.fetchone() is not None
                
                if exists:
                    # 更新现有记录
                    update_fields = []
                    params = []
                    
                    if 'theme' in preferences:
                        update_fields.append("theme = ?")
                        params.append(preferences['theme'])
                    
                    if 'items_per_page' in preferences:
                        update_fields.append("items_per_page = ?")
                        params.append(preferences['items_per_page'])
                    
                    if 'default_sort' in preferences:
                        update_fields.append("default_sort = ?")
                        params.append(preferences['default_sort'])
                    
                    if 'default_view' in preferences:
                        update_fields.append("default_view = ?")
                        params.append(preferences['default_view'])
                    
                    if 'browser_notifications' in preferences:
                        update_fields.append("browser_notifications = ?")
                        params.append(int(preferences['browser_notifications']))
                    
                    if 'email_notifications' in preferences:
                        update_fields.append("email_notifications = ?")
                        params.append(int(preferences['email_notifications']))
                    
                    if 'email_address' in preferences:
                        update_fields.append("email_address = ?")
                        params.append(preferences['email_address'])
                    
                    if 'email_frequency' in preferences:
                        update_fields.append("email_frequency = ?")
                        params.append(preferences['email_frequency'])
                    
                    if update_fields:
                        update_fields.append("updated_at = CURRENT_TIMESTAMP")
                        params.append(user_id)
                        
                        sql = f"UPDATE user_preferences SET {', '.join(update_fields)} WHERE user_id = ?"
                        conn.execute(sql, params)
                else:
                    # 插入新记录，使用默认值填充未提供的字段
                    conn.execute("""
                        INSERT INTO user_preferences (
                            user_id,
                            theme,
                            items_per_page,
                            default_sort,
                            default_view,
                            browser_notifications,
                            email_notifications,
                            email_address,
                            email_frequency
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        user_id,
                        preferences.get('theme', self.DEFAULT_PREFERENCES['theme']),
                        preferences.get('items_per_page', self.DEFAULT_PREFERENCES['items_per_page']),
                        preferences.get('default_sort', self.DEFAULT_PREFERENCES['default_sort']),
                        preferences.get('default_view', self.DEFAULT_PREFERENCES['default_view']),
                        int(preferences.get('browser_notifications', self.DEFAULT_PREFERENCES['browser_notifications'])),
                        int(preferences.get('email_notifications', self.DEFAULT_PREFERENCES['email_notifications'])),
                        preferences.get('email_address', self.DEFAULT_PREFERENCES['email_address']),
                        preferences.get('email_frequency', self.DEFAULT_PREFERENCES['email_frequency'])
                    ))
                
                conn.commit()
                log.info(f"Updated preferences for user {user_id}")
                return True
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to update preferences for user {user_id}: {e}")
            raise PreferencesError(f"Failed to update preferences: {e}")
    
    def get_theme(self, user_id: int) -> str:
        """获取用户的主题偏好
        
        Args:
            user_id: 用户ID
            
        Returns:
            主题名称 ('light', 'dark', 'auto')
            
        Raises:
            PreferencesError: 获取主题失败时
        """
        preferences = self.get_preferences(user_id)
        return preferences['theme']
    
    def set_theme(self, user_id: int, theme: str) -> bool:
        """设置用户的主题偏好
        
        Args:
            user_id: 用户ID
            theme: 主题名称 ('light', 'dark', 'auto')
            
        Returns:
            True表示设置成功，False表示失败
            
        Raises:
            PreferencesError: 设置主题失败或主题无效时
        """
        if theme not in self.VALID_THEMES:
            raise PreferencesError(f"Invalid theme '{theme}'. Must be one of: {self.VALID_THEMES}")
        
        return self.update_preferences(user_id, {'theme': theme})
    
    def get_items_per_page(self, user_id: int) -> int:
        """获取用户的每页显示数量偏好
        
        Args:
            user_id: 用户ID
            
        Returns:
            每页显示数量
        """
        preferences = self.get_preferences(user_id)
        return preferences['items_per_page']
    
    def set_items_per_page(self, user_id: int, items: int) -> bool:
        """设置用户的每页显示数量偏好
        
        Args:
            user_id: 用户ID
            items: 每页显示数量 (10, 20, 50, 100)
            
        Returns:
            True表示设置成功
            
        Raises:
            PreferencesError: 设置失败或数量无效时
        """
        if items not in self.VALID_ITEMS_PER_PAGE:
            raise PreferencesError(f"Invalid items_per_page '{items}'. Must be one of: {self.VALID_ITEMS_PER_PAGE}")
        
        return self.update_preferences(user_id, {'items_per_page': items})
    
    def get_default_sort(self, user_id: int) -> str:
        """获取用户的默认排序方式
        
        Args:
            user_id: 用户ID
            
        Returns:
            排序方式
        """
        preferences = self.get_preferences(user_id)
        return preferences['default_sort']
    
    def set_default_sort(self, user_id: int, sort: str) -> bool:
        """设置用户的默认排序方式
        
        Args:
            user_id: 用户ID
            sort: 排序方式 ('time_desc', 'time_asc', 'score_desc', 'score_asc', 'site')
            
        Returns:
            True表示设置成功
            
        Raises:
            PreferencesError: 设置失败或排序方式无效时
        """
        if sort not in self.VALID_SORT_OPTIONS:
            raise PreferencesError(f"Invalid sort option '{sort}'. Must be one of: {self.VALID_SORT_OPTIONS}")
        
        return self.update_preferences(user_id, {'default_sort': sort})
    
    def get_default_view(self, user_id: int) -> str:
        """获取用户的默认视图模式
        
        Args:
            user_id: 用户ID
            
        Returns:
            视图模式
        """
        preferences = self.get_preferences(user_id)
        return preferences['default_view']
    
    def set_default_view(self, user_id: int, view: str) -> bool:
        """设置用户的默认视图模式
        
        Args:
            user_id: 用户ID
            view: 视图模式 ('list', 'card', 'compact')
            
        Returns:
            True表示设置成功
            
        Raises:
            PreferencesError: 设置失败或视图模式无效时
        """
        if view not in self.VALID_VIEW_MODES:
            raise PreferencesError(f"Invalid view mode '{view}'. Must be one of: {self.VALID_VIEW_MODES}")
        
        return self.update_preferences(user_id, {'default_view': view})
    
    def reset_preferences(self, user_id: int) -> bool:
        """重置用户的偏好设置为默认值
        
        Args:
            user_id: 用户ID
            
        Returns:
            True表示重置成功
            
        Raises:
            PreferencesError: 重置失败时
        """
        return self.update_preferences(user_id, self.DEFAULT_PREFERENCES.copy())
