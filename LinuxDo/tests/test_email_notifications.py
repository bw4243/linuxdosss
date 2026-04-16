"""
测试邮件通知功能
"""

import pytest
import sqlite3
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock

from linuxdo.notification_manager import NotificationManager, NotificationError
from linuxdo.email_sender import EmailSender, EmailTemplate, EmailSendError
from linuxdo.background_tasks import EmailNotificationTask
from linuxdo.config import Config


@pytest.fixture
def mock_config():
    """创建模拟配置"""
    config = Mock(spec=Config)
    config.email_enabled = True
    config.smtp_host = "smtp.example.com"
    config.smtp_port = 587
    config.smtp_username = "test@example.com"
    config.smtp_password = "password"
    config.smtp_use_tls = True
    config.smtp_use_ssl = False
    config.email_from_address = "test@example.com"
    config.email_from_name = "Test Sender"
    config.web_ui_domain = "http://localhost:8080"
    return config


@pytest.fixture
def notification_manager(mock_config):
    """创建通知管理器实例"""
    return NotificationManager(config=mock_config)


class TestEmailTemplate:
    """测试邮件模板生成"""
    
    def test_generate_notification_email(self):
        """测试生成通知邮件"""
        messages = [
            {
                'title': '测试消息1',
                'url': 'http://example.com/1',
                'site': 'linuxdo',
                'created_at': datetime.now().isoformat()
            },
            {
                'title': '测试消息2',
                'url': 'http://example.com/2',
                'site': 'zuanke8',
                'created_at': datetime.now().isoformat()
            }
        ]
        
        html_body, text_body = EmailTemplate.generate_notification_email(
            messages,
            "http://localhost:8080"
        )
        
        # 验证HTML邮件
        assert '测试消息1' in html_body
        assert '测试消息2' in html_body
        assert 'linuxdo' in html_body
        assert 'zuanke8' in html_body
        assert '2' in html_body  # 消息数量
        
        # 验证纯文本邮件
        assert '测试消息1' in text_body
        assert '测试消息2' in text_body
        assert 'http://example.com/1' in text_body
        assert 'http://example.com/2' in text_body
    
    def test_generate_digest_email_hourly(self):
        """测试生成每小时摘要邮件"""
        messages = [
            {
                'title': f'消息{i}',
                'url': f'http://example.com/{i}',
                'site': 'linuxdo' if i % 2 == 0 else 'zuanke8',
                'created_at': datetime.now().isoformat()
            }
            for i in range(15)
        ]
        
        html_body, text_body = EmailTemplate.generate_digest_email(
            messages,
            'hourly',
            "http://localhost:8080"
        )
        
        # 验证HTML邮件
        assert '每小时' in html_body
        assert '15' in html_body  # 总消息数
        assert 'linuxdo' in html_body
        assert 'zuanke8' in html_body
        
        # 验证纯文本邮件
        assert '每小时' in text_body
        assert '15' in text_body
    
    def test_generate_digest_email_daily(self):
        """测试生成每日摘要邮件"""
        messages = [
            {
                'title': f'消息{i}',
                'url': f'http://example.com/{i}',
                'site': 'linuxdo',
                'created_at': datetime.now().isoformat()
            }
            for i in range(5)
        ]
        
        html_body, text_body = EmailTemplate.generate_digest_email(
            messages,
            'daily',
            "http://localhost:8080"
        )
        
        # 验证HTML邮件
        assert '每日' in html_body
        assert '5' in html_body
        
        # 验证纯文本邮件
        assert '每日' in text_body


class TestEmailSender:
    """测试邮件发送器"""
    
    @patch('linuxdo.email_sender.smtplib.SMTP')
    def test_send_email_with_tls(self, mock_smtp):
        """测试使用TLS发送邮件"""
        # 设置mock
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server
        
        sender = EmailSender(
            smtp_host="smtp.example.com",
            smtp_port=587,
            username="test@example.com",
            password="password",
            use_tls=True,
            use_ssl=False
        )
        
        result = sender.send_email(
            to_address="recipient@example.com",
            subject="Test Subject",
            html_body="<p>Test HTML</p>",
            text_body="Test Text"
        )
        
        assert result is True
        mock_server.starttls.assert_called_once()
        mock_server.login.assert_called_once_with("test@example.com", "password")
        mock_server.send_message.assert_called_once()
    
    @patch('linuxdo.email_sender.smtplib.SMTP_SSL')
    def test_send_email_with_ssl(self, mock_smtp_ssl):
        """测试使用SSL发送邮件"""
        # 设置mock
        mock_server = MagicMock()
        mock_smtp_ssl.return_value.__enter__.return_value = mock_server
        
        sender = EmailSender(
            smtp_host="smtp.example.com",
            smtp_port=465,
            username="test@example.com",
            password="password",
            use_tls=False,
            use_ssl=True
        )
        
        result = sender.send_email(
            to_address="recipient@example.com",
            subject="Test Subject",
            html_body="<p>Test HTML</p>"
        )
        
        assert result is True
        mock_server.login.assert_called_once_with("test@example.com", "password")
        mock_server.send_message.assert_called_once()
    
    @patch('linuxdo.email_sender.smtplib.SMTP')
    def test_send_email_authentication_error(self, mock_smtp):
        """测试SMTP认证失败"""
        import smtplib
        
        mock_server = MagicMock()
        mock_server.login.side_effect = smtplib.SMTPAuthenticationError(535, b'Authentication failed')
        mock_smtp.return_value.__enter__.return_value = mock_server
        
        sender = EmailSender(
            smtp_host="smtp.example.com",
            smtp_port=587,
            username="test@example.com",
            password="wrong_password",
            use_tls=True
        )
        
        with pytest.raises(EmailSendError):
            sender.send_email(
                to_address="recipient@example.com",
                subject="Test",
                html_body="<p>Test</p>"
            )
    
    @patch('linuxdo.email_sender.smtplib.SMTP')
    def test_test_connection_success(self, mock_smtp):
        """测试连接测试成功"""
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server
        
        sender = EmailSender(
            smtp_host="smtp.example.com",
            smtp_port=587,
            username="test@example.com",
            password="password",
            use_tls=True
        )
        
        result = sender.test_connection()
        
        assert result is True
        mock_server.login.assert_called_once()


class TestNotificationManagerEmail:
    """测试通知管理器的邮件功能"""
    
    @patch('linuxdo.notification_manager.EmailSender')
    def test_send_email_notification_success(self, mock_email_sender_class, 
                                            notification_manager, mock_config):
        """测试成功发送邮件通知"""
        # 设置mock
        mock_sender = MagicMock()
        mock_email_sender_class.return_value = mock_sender
        
        # 模拟用户设置
        with patch.object(notification_manager, 'get_notification_settings') as mock_get_settings:
            mock_get_settings.return_value = {
                'email_notifications': True,
                'email_address': 'user@example.com',
                'email_frequency': 'realtime'
            }
            
            messages = [
                {
                    'title': '测试消息',
                    'url': 'http://example.com/1',
                    'site': 'linuxdo',
                    'created_at': datetime.now().isoformat()
                }
            ]
            
            result = notification_manager.send_email_notification(
                user_id=1,
                messages=messages,
                frequency='realtime'
            )
            
            assert result is True
            mock_sender.send_email.assert_called_once()
    
    def test_send_email_notification_disabled(self, notification_manager):
        """测试邮件通知未启用"""
        with patch.object(notification_manager, 'get_notification_settings') as mock_get_settings:
            mock_get_settings.return_value = {
                'email_notifications': False,
                'email_address': 'user@example.com',
                'email_frequency': 'realtime'
            }
            
            messages = [{'title': 'Test', 'url': 'http://example.com', 'site': 'test', 'created_at': '2024-01-01'}]
            
            result = notification_manager.send_email_notification(
                user_id=1,
                messages=messages
            )
            
            assert result is False
    
    def test_send_email_notification_no_address(self, notification_manager):
        """测试没有邮箱地址"""
        with patch.object(notification_manager, 'get_notification_settings') as mock_get_settings:
            mock_get_settings.return_value = {
                'email_notifications': True,
                'email_address': None,
                'email_frequency': 'realtime'
            }
            
            messages = [{'title': 'Test', 'url': 'http://example.com', 'site': 'test', 'created_at': '2024-01-01'}]
            
            result = notification_manager.send_email_notification(
                user_id=1,
                messages=messages
            )
            
            assert result is False
    
    def test_send_email_notification_empty_messages(self, notification_manager):
        """测试空消息列表"""
        result = notification_manager.send_email_notification(
            user_id=1,
            messages=[]
        )
        
        assert result is False
    
    def test_send_email_notification_invalid_user_id(self, notification_manager):
        """测试无效的用户ID"""
        with pytest.raises(NotificationError):
            notification_manager.send_email_notification(
                user_id=0,
                messages=[{'title': 'Test'}]
            )
    
    @patch('linuxdo.notification_manager.EmailSender')
    def test_test_email_configuration(self, mock_email_sender_class, 
                                     notification_manager):
        """测试邮件配置测试"""
        mock_sender = MagicMock()
        mock_sender.test_connection.return_value = True
        mock_email_sender_class.return_value = mock_sender
        
        result = notification_manager.test_email_configuration()
        
        assert result is True
        mock_sender.test_connection.assert_called_once()
    
    @patch('linuxdo.notification_manager.EmailSender')
    def test_send_test_email(self, mock_email_sender_class, notification_manager):
        """测试发送测试邮件"""
        mock_sender = MagicMock()
        mock_email_sender_class.return_value = mock_sender
        
        result = notification_manager.send_test_email('test@example.com')
        
        assert result is True
        mock_sender.send_email.assert_called_once()


class TestEmailNotificationTask:
    """测试邮件通知后台任务"""
    
    @patch('linuxdo.notification_manager.NotificationManager')
    @patch('linuxdo.permission_manager.PermissionManager')
    @patch('linuxdo.background_tasks._get_connection')
    def test_email_notification_task_hourly(self, mock_get_conn, 
                                           mock_perm_manager_class,
                                           mock_notif_manager_class):
        """测试每小时邮件通知任务"""
        # 设置mock
        mock_notif_manager = MagicMock()
        mock_notif_manager.get_users_for_notification.return_value = [1, 2]
        mock_notif_manager.send_email_notification.return_value = True
        mock_notif_manager_class.return_value = mock_notif_manager
        
        mock_perm_manager = MagicMock()
        mock_perm_manager.get_user_sites.return_value = ['linuxdo']
        mock_perm_manager_class.return_value = mock_perm_manager
        
        # 模拟数据库连接
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [
            {'id': 1, 'title': 'Test', 'url': 'http://example.com', 
             'site': 'linuxdo', 'created_at': datetime.now().isoformat()}
        ]
        mock_conn.execute.return_value = mock_cursor
        mock_get_conn.return_value.__enter__.return_value = mock_conn
        
        # 运行任务
        task = EmailNotificationTask(frequency='hourly')
        result = task.run()
        
        assert result['users_notified'] == 2
        assert result['total_messages'] == 2
        assert result['errors'] == 0
    
    def test_email_notification_task_invalid_frequency(self):
        """测试无效的频率"""
        with pytest.raises(ValueError):
            EmailNotificationTask(frequency='invalid')


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
