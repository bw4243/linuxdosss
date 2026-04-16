"""
通知管理模块

提供浏览器通知和邮件通知功能。
"""

import logging
import sqlite3
import json
from typing import Dict, Optional, List
from contextlib import contextmanager
from datetime import datetime

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)

from .storage import _get_connection
from .email_sender import EmailSender, EmailTemplate, EmailSendError
from .config import Config


class NotificationError(Exception):
    """通知错误"""
    pass


class NotificationManager:
    """通知管理器
    
    管理用户的通知设置和发送通知。
    """
    
    def __init__(self, config: Optional[Config] = None):
        """初始化通知管理器
        
        Args:
            config: 配置对象，如果为None则从环境变量加载
        """
        self.config = config or Config.from_env()
        self._email_sender = None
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
                log.warning("user_preferences table does not exist, notifications may not work properly")
    
    def _get_email_sender(self) -> Optional[EmailSender]:
        """获取邮件发送器实例
        
        Returns:
            EmailSender实例，如果邮件未启用则返回None
        """
        if not self.config.email_enabled:
            return None
        
        if self._email_sender is None:
            try:
                self._email_sender = EmailSender(
                    smtp_host=self.config.smtp_host,
                    smtp_port=self.config.smtp_port,
                    username=self.config.smtp_username,
                    password=self.config.smtp_password,
                    use_tls=self.config.smtp_use_tls,
                    use_ssl=self.config.smtp_use_ssl,
                    from_address=self.config.email_from_address,
                    from_name=self.config.email_from_name
                )
                log.info("Email sender initialized successfully")
            except Exception as e:
                log.error(f"Failed to initialize email sender: {e}")
                return None
        
        return self._email_sender
    
    def get_notification_settings(self, user_id: int) -> Dict:
        """获取用户的通知设置
        
        Args:
            user_id: 用户ID
            
        Returns:
            包含通知设置的字典
            
        Raises:
            NotificationError: 获取设置失败时
        """
        if not isinstance(user_id, int) or user_id <= 0:
            raise NotificationError(f"Invalid user_id: {user_id}")
        
        try:
            with _get_connection() as conn:
                cursor = conn.execute("""
                    SELECT 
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
                        "browser_notifications": bool(row["browser_notifications"]),
                        "email_notifications": bool(row["email_notifications"]),
                        "email_address": row["email_address"],
                        "email_frequency": row["email_frequency"] or "realtime"
                    }
                else:
                    # 返回默认设置
                    return {
                        "browser_notifications": False,
                        "email_notifications": False,
                        "email_address": None,
                        "email_frequency": "realtime"
                    }
                    
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get notification settings for user {user_id}: {e}")
            raise NotificationError(f"Failed to get notification settings: {e}")
    
    def update_notification_settings(self, user_id: int, settings: Dict) -> bool:
        """更新用户的通知设置
        
        Args:
            user_id: 用户ID
            settings: 包含通知设置的字典，可包含以下键：
                - browser_notifications: bool
                - email_notifications: bool
                - email_address: str
                - email_frequency: str ('realtime', 'hourly', 'daily')
                
        Returns:
            True表示更新成功，False表示失败
            
        Raises:
            NotificationError: 更新设置失败时
        """
        if not isinstance(user_id, int) or user_id <= 0:
            raise NotificationError(f"Invalid user_id: {user_id}")
        
        if not isinstance(settings, dict):
            raise NotificationError("Settings must be a dictionary")
        
        # 验证email_frequency
        valid_frequencies = {'realtime', 'hourly', 'daily'}
        if 'email_frequency' in settings and settings['email_frequency'] not in valid_frequencies:
            raise NotificationError(f"Invalid email_frequency. Must be one of: {valid_frequencies}")
        
        # 如果启用邮件通知，必须提供邮件地址
        if settings.get('email_notifications') and not settings.get('email_address'):
            raise NotificationError("Email address is required when email notifications are enabled")
        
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
                    
                    if 'browser_notifications' in settings:
                        update_fields.append("browser_notifications = ?")
                        params.append(int(settings['browser_notifications']))
                    
                    if 'email_notifications' in settings:
                        update_fields.append("email_notifications = ?")
                        params.append(int(settings['email_notifications']))
                    
                    if 'email_address' in settings:
                        update_fields.append("email_address = ?")
                        params.append(settings['email_address'])
                    
                    if 'email_frequency' in settings:
                        update_fields.append("email_frequency = ?")
                        params.append(settings['email_frequency'])
                    
                    if update_fields:
                        update_fields.append("updated_at = CURRENT_TIMESTAMP")
                        params.append(user_id)
                        
                        sql = f"UPDATE user_preferences SET {', '.join(update_fields)} WHERE user_id = ?"
                        conn.execute(sql, params)
                else:
                    # 插入新记录
                    conn.execute("""
                        INSERT INTO user_preferences (
                            user_id,
                            browser_notifications,
                            email_notifications,
                            email_address,
                            email_frequency
                        ) VALUES (?, ?, ?, ?, ?)
                    """, (
                        user_id,
                        int(settings.get('browser_notifications', False)),
                        int(settings.get('email_notifications', False)),
                        settings.get('email_address'),
                        settings.get('email_frequency', 'realtime')
                    ))
                
                conn.commit()
                log.info(f"Updated notification settings for user {user_id}")
                return True
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to update notification settings for user {user_id}: {e}")
            raise NotificationError(f"Failed to update notification settings: {e}")
    
    def send_browser_notification(self, user_id: int, message: Dict) -> bool:
        """发送浏览器通知（准备接口）
        
        此方法为浏览器通知准备接口。实际的浏览器通知需要通过
        Web Push API或WebSocket在前端实现。
        
        Args:
            user_id: 用户ID
            message: 消息字典，应包含：
                - title: 通知标题
                - body: 通知内容
                - url: 点击通知后跳转的URL
                - icon: 通知图标URL（可选）
                
        Returns:
            True表示通知已准备发送，False表示用户未启用浏览器通知
            
        Raises:
            NotificationError: 发送通知失败时
        """
        if not isinstance(user_id, int) or user_id <= 0:
            raise NotificationError(f"Invalid user_id: {user_id}")
        
        if not isinstance(message, dict):
            raise NotificationError("Message must be a dictionary")
        
        required_fields = ['title', 'body', 'url']
        for field in required_fields:
            if field not in message:
                raise NotificationError(f"Message missing required field: {field}")
        
        try:
            # 检查用户是否启用了浏览器通知
            settings = self.get_notification_settings(user_id)
            
            if not settings['browser_notifications']:
                log.debug(f"Browser notifications disabled for user {user_id}")
                return False
            
            # TODO: 实际的浏览器通知实现
            # 这里可以：
            # 1. 将通知存储到队列中，由WebSocket服务器推送
            # 2. 使用Web Push API发送推送通知
            # 3. 存储到数据库中，前端轮询获取
            
            log.info(f"Browser notification prepared for user {user_id}: {message['title']}")
            return True
            
        except NotificationError:
            raise
        except Exception as e:
            log.exception(f"Failed to send browser notification to user {user_id}: {e}")
            raise NotificationError(f"Failed to send browser notification: {e}")
    
    def send_email_notification(self, user_id: int, messages: List[Dict], 
                               frequency: str = 'realtime') -> bool:
        """发送邮件通知
        
        Args:
            user_id: 用户ID
            messages: 消息列表，每个消息应包含：
                - title: 消息标题
                - url: 消息URL
                - created_at: 创建时间
                - site: 站点名称
            frequency: 通知频率 ('realtime', 'hourly', 'daily')
                
        Returns:
            True表示邮件发送成功，False表示用户未启用邮件通知或发送失败
            
        Raises:
            NotificationError: 发送邮件失败时
        """
        if not isinstance(user_id, int) or user_id <= 0:
            raise NotificationError(f"Invalid user_id: {user_id}")
        
        if not isinstance(messages, list):
            raise NotificationError("Messages must be a list")
        
        if not messages:
            log.debug(f"No messages to send for user {user_id}")
            return False
        
        try:
            # 检查邮件功能是否启用
            if not self.config.email_enabled:
                log.debug("Email notifications are disabled in configuration")
                return False
            
            # 检查用户是否启用了邮件通知
            settings = self.get_notification_settings(user_id)
            
            if not settings['email_notifications']:
                log.debug(f"Email notifications disabled for user {user_id}")
                return False
            
            if not settings['email_address']:
                log.warning(f"Email notifications enabled but no email address for user {user_id}")
                return False
            
            # 获取邮件发送器
            email_sender = self._get_email_sender()
            if not email_sender:
                log.error("Email sender not available")
                return False
            
            # 生成邮件内容
            if frequency == 'realtime':
                subject = f"LinuxDo 新消息通知 ({len(messages)} 条)"
                html_body, text_body = EmailTemplate.generate_notification_email(
                    messages, 
                    self.config.web_ui_domain
                )
            else:
                frequency_text = {
                    'hourly': '每小时',
                    'daily': '每日'
                }.get(frequency, '定期')
                subject = f"LinuxDo {frequency_text}摘要 ({len(messages)} 条)"
                html_body, text_body = EmailTemplate.generate_digest_email(
                    messages,
                    frequency,
                    self.config.web_ui_domain
                )
            
            # 发送邮件
            email_sender.send_email(
                to_address=settings['email_address'],
                subject=subject,
                html_body=html_body,
                text_body=text_body
            )
            
            log.info(f"Email notification sent to user {user_id} ({settings['email_address']}): {len(messages)} messages")
            return True
            
        except EmailSendError as e:
            log.error(f"Failed to send email to user {user_id}: {e}")
            # 不抛出异常，只记录错误
            return False
        except NotificationError:
            raise
        except Exception as e:
            log.exception(f"Failed to send email notification to user {user_id}: {e}")
            raise NotificationError(f"Failed to send email notification: {e}")
    
    def get_users_for_notification(self, frequency: str = 'realtime') -> List[int]:
        """获取需要接收特定频率通知的用户列表
        
        Args:
            frequency: 通知频率 ('realtime', 'hourly', 'daily')
            
        Returns:
            用户ID列表
        """
        valid_frequencies = {'realtime', 'hourly', 'daily'}
        if frequency not in valid_frequencies:
            raise NotificationError(f"Invalid frequency. Must be one of: {valid_frequencies}")
        
        try:
            with _get_connection() as conn:
                cursor = conn.execute("""
                    SELECT user_id
                    FROM user_preferences
                    WHERE email_notifications = 1
                    AND email_frequency = ?
                    AND email_address IS NOT NULL
                """, (frequency,))
                
                return [row["user_id"] for row in cursor.fetchall()]
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get users for notification frequency {frequency}: {e}")
            return []
    
    def test_email_configuration(self) -> bool:
        """测试邮件配置
        
        Returns:
            True表示配置正确且可以连接，False表示配置错误或无法连接
        """
        if not self.config.email_enabled:
            log.info("Email notifications are disabled")
            return False
        
        email_sender = self._get_email_sender()
        if not email_sender:
            log.error("Failed to create email sender")
            return False
        
        return email_sender.test_connection()
    
    def send_test_email(self, to_address: str) -> bool:
        """发送测试邮件
        
        Args:
            to_address: 收件人邮箱地址
            
        Returns:
            True表示发送成功，False表示失败
        """
        if not self.config.email_enabled:
            log.error("Email notifications are disabled")
            return False
        
        email_sender = self._get_email_sender()
        if not email_sender:
            log.error("Failed to create email sender")
            return False
        
        try:
            # 创建测试消息
            test_messages = [
                {
                    'title': '这是一条测试消息',
                    'url': f'{self.config.web_ui_domain}',
                    'site': 'test',
                    'created_at': datetime.now().isoformat()
                }
            ]
            
            html_body, text_body = EmailTemplate.generate_notification_email(
                test_messages,
                self.config.web_ui_domain
            )
            
            email_sender.send_email(
                to_address=to_address,
                subject="LinuxDo Monitor - 测试邮件",
                html_body=html_body,
                text_body=text_body
            )
            
            log.info(f"Test email sent successfully to {to_address}")
            return True
            
        except Exception as e:
            log.error(f"Failed to send test email: {e}")
            return False
