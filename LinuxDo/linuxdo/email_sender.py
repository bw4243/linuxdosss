"""
邮件发送模块

提供邮件发送功能和邮件模板。
"""

import logging
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formataddr, formatdate
from typing import List, Dict, Optional
from datetime import datetime

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class EmailSendError(Exception):
    """邮件发送错误"""
    pass


class EmailSender:
    """邮件发送器
    
    负责发送邮件通知。
    """
    
    def __init__(self, smtp_host: str, smtp_port: int, 
                 username: str, password: str,
                 use_tls: bool = True, use_ssl: bool = False,
                 from_address: str = None, from_name: str = "LinuxDo Monitor"):
        """初始化邮件发送器
        
        Args:
            smtp_host: SMTP服务器地址
            smtp_port: SMTP服务器端口
            username: SMTP用户名
            password: SMTP密码
            use_tls: 是否使用TLS (STARTTLS)
            use_ssl: 是否使用SSL (SMTP_SSL)
            from_address: 发件人邮箱地址
            from_name: 发件人显示名称
        """
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.use_tls = use_tls
        self.use_ssl = use_ssl
        self.from_address = from_address or username
        self.from_name = from_name
    
    def send_email(self, to_address: str, subject: str, 
                   html_body: str, text_body: Optional[str] = None) -> bool:
        """发送邮件
        
        Args:
            to_address: 收件人邮箱地址
            subject: 邮件主题
            html_body: HTML格式的邮件正文
            text_body: 纯文本格式的邮件正文（可选）
            
        Returns:
            True表示发送成功，False表示失败
            
        Raises:
            EmailSendError: 发送邮件失败时
        """
        try:
            # 创建邮件消息
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = formataddr((self.from_name, self.from_address))
            msg['To'] = to_address
            msg['Date'] = formatdate(localtime=True)
            
            # 添加纯文本部分
            if text_body:
                part1 = MIMEText(text_body, 'plain', 'utf-8')
                msg.attach(part1)
            
            # 添加HTML部分
            part2 = MIMEText(html_body, 'html', 'utf-8')
            msg.attach(part2)
            
            # 发送邮件
            if self.use_ssl:
                # 使用SSL连接
                context = ssl.create_default_context()
                with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, context=context) as server:
                    server.login(self.username, self.password)
                    server.send_message(msg)
            else:
                # 使用普通连接或TLS
                with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                    if self.use_tls:
                        context = ssl.create_default_context()
                        server.starttls(context=context)
                    server.login(self.username, self.password)
                    server.send_message(msg)
            
            log.info(f"Email sent successfully to {to_address}: {subject}")
            return True
            
        except smtplib.SMTPAuthenticationError as e:
            log.error(f"SMTP authentication failed: {e}")
            raise EmailSendError(f"SMTP authentication failed: {e}")
        except smtplib.SMTPException as e:
            log.error(f"SMTP error occurred: {e}")
            raise EmailSendError(f"SMTP error: {e}")
        except Exception as e:
            log.exception(f"Failed to send email to {to_address}: {e}")
            raise EmailSendError(f"Failed to send email: {e}")
    
    def test_connection(self) -> bool:
        """测试SMTP连接
        
        Returns:
            True表示连接成功，False表示失败
        """
        try:
            if self.use_ssl:
                context = ssl.create_default_context()
                with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, 
                                     context=context, timeout=10) as server:
                    server.login(self.username, self.password)
            else:
                with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as server:
                    if self.use_tls:
                        context = ssl.create_default_context()
                        server.starttls(context=context)
                    server.login(self.username, self.password)
            
            log.info("SMTP connection test successful")
            return True
            
        except Exception as e:
            log.error(f"SMTP connection test failed: {e}")
            return False


class EmailTemplate:
    """邮件模板生成器"""
    
    @staticmethod
    def generate_notification_email(messages: List[Dict], 
                                    web_ui_domain: str = "http://localhost:8080") -> tuple:
        """生成通知邮件
        
        Args:
            messages: 消息列表
            web_ui_domain: Web UI域名
            
        Returns:
            (html_body, text_body) 元组
        """
        # 生成HTML邮件
        html_body = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
        }}
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 8px 8px 0 0;
            text-align: center;
        }}
        .header h1 {{
            margin: 0;
            font-size: 24px;
        }}
        .content {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 0 0 8px 8px;
        }}
        .message-card {{
            background: white;
            border-left: 4px solid #667eea;
            padding: 15px;
            margin-bottom: 15px;
            border-radius: 4px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        .message-title {{
            font-size: 16px;
            font-weight: bold;
            color: #2c3e50;
            margin-bottom: 8px;
        }}
        .message-meta {{
            font-size: 12px;
            color: #7f8c8d;
            margin-bottom: 8px;
        }}
        .message-link {{
            display: inline-block;
            background: #667eea;
            color: white;
            padding: 8px 16px;
            text-decoration: none;
            border-radius: 4px;
            font-size: 14px;
            margin-top: 8px;
        }}
        .message-link:hover {{
            background: #5568d3;
        }}
        .footer {{
            text-align: center;
            margin-top: 20px;
            padding-top: 20px;
            border-top: 1px solid #ddd;
            color: #7f8c8d;
            font-size: 12px;
        }}
        .summary {{
            background: white;
            padding: 15px;
            border-radius: 4px;
            margin-bottom: 20px;
            text-align: center;
        }}
        .summary-count {{
            font-size: 32px;
            font-weight: bold;
            color: #667eea;
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1>📬 LinuxDo 新消息通知</h1>
    </div>
    <div class="content">
        <div class="summary">
            <div class="summary-count">{len(messages)}</div>
            <div>条新消息</div>
        </div>
"""
        
        # 添加每条消息
        for msg in messages:
            title = msg.get('title', '无标题')
            url = msg.get('url', '#')
            site = msg.get('site', 'unknown')
            created_at = msg.get('created_at', '')
            
            # 格式化时间
            if created_at:
                try:
                    dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                    time_str = dt.strftime('%Y-%m-%d %H:%M')
                except:
                    time_str = created_at
            else:
                time_str = '未知时间'
            
            html_body += f"""
        <div class="message-card">
            <div class="message-title">{title}</div>
            <div class="message-meta">
                📍 {site} | 🕒 {time_str}
            </div>
            <a href="{url}" class="message-link">查看详情 →</a>
        </div>
"""
        
        html_body += f"""
    </div>
    <div class="footer">
        <p>这是一封自动发送的邮件，请勿直接回复。</p>
        <p><a href="{web_ui_domain}">访问 LinuxDo Monitor</a></p>
    </div>
</body>
</html>
"""
        
        # 生成纯文本邮件
        text_body = f"LinuxDo 新消息通知\n\n您有 {len(messages)} 条新消息：\n\n"
        
        for i, msg in enumerate(messages, 1):
            title = msg.get('title', '无标题')
            url = msg.get('url', '#')
            site = msg.get('site', 'unknown')
            created_at = msg.get('created_at', '')
            
            if created_at:
                try:
                    dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                    time_str = dt.strftime('%Y-%m-%d %H:%M')
                except:
                    time_str = created_at
            else:
                time_str = '未知时间'
            
            text_body += f"{i}. {title}\n"
            text_body += f"   站点: {site} | 时间: {time_str}\n"
            text_body += f"   链接: {url}\n\n"
        
        text_body += f"\n访问 LinuxDo Monitor: {web_ui_domain}\n"
        text_body += "\n这是一封自动发送的邮件，请勿直接回复。"
        
        return html_body, text_body
    
    @staticmethod
    def generate_digest_email(messages: List[Dict], 
                             frequency: str,
                             web_ui_domain: str = "http://localhost:8080") -> tuple:
        """生成摘要邮件（每小时/每天）
        
        Args:
            messages: 消息列表
            frequency: 频率 ('hourly' 或 'daily')
            web_ui_domain: Web UI域名
            
        Returns:
            (html_body, text_body) 元组
        """
        frequency_text = {
            'hourly': '每小时',
            'daily': '每日'
        }.get(frequency, '定期')
        
        # 按站点分组
        by_site = {}
        for msg in messages:
            site = msg.get('site', 'unknown')
            if site not in by_site:
                by_site[site] = []
            by_site[site].append(msg)
        
        # 生成HTML邮件
        html_body = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
        }}
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 8px 8px 0 0;
            text-align: center;
        }}
        .header h1 {{
            margin: 0;
            font-size: 24px;
        }}
        .content {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 0 0 8px 8px;
        }}
        .site-section {{
            background: white;
            padding: 15px;
            margin-bottom: 15px;
            border-radius: 4px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        .site-header {{
            font-size: 18px;
            font-weight: bold;
            color: #667eea;
            margin-bottom: 10px;
            padding-bottom: 10px;
            border-bottom: 2px solid #667eea;
        }}
        .message-item {{
            padding: 8px 0;
            border-bottom: 1px solid #eee;
        }}
        .message-item:last-child {{
            border-bottom: none;
        }}
        .message-title {{
            font-size: 14px;
            color: #2c3e50;
            margin-bottom: 4px;
        }}
        .message-link {{
            color: #667eea;
            text-decoration: none;
            font-size: 12px;
        }}
        .message-link:hover {{
            text-decoration: underline;
        }}
        .footer {{
            text-align: center;
            margin-top: 20px;
            padding-top: 20px;
            border-top: 1px solid #ddd;
            color: #7f8c8d;
            font-size: 12px;
        }}
        .summary {{
            background: white;
            padding: 15px;
            border-radius: 4px;
            margin-bottom: 20px;
            text-align: center;
        }}
        .summary-count {{
            font-size: 32px;
            font-weight: bold;
            color: #667eea;
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1>📊 LinuxDo {frequency_text}摘要</h1>
    </div>
    <div class="content">
        <div class="summary">
            <div class="summary-count">{len(messages)}</div>
            <div>条新消息</div>
        </div>
"""
        
        # 按站点添加消息
        for site, site_messages in by_site.items():
            html_body += f"""
        <div class="site-section">
            <div class="site-header">📍 {site} ({len(site_messages)} 条)</div>
"""
            for msg in site_messages[:10]:  # 每个站点最多显示10条
                title = msg.get('title', '无标题')
                url = msg.get('url', '#')
                
                html_body += f"""
            <div class="message-item">
                <div class="message-title">{title}</div>
                <a href="{url}" class="message-link">查看详情 →</a>
            </div>
"""
            
            if len(site_messages) > 10:
                html_body += f"""
            <div class="message-item" style="text-align: center; color: #7f8c8d;">
                还有 {len(site_messages) - 10} 条消息...
            </div>
"""
            
            html_body += """
        </div>
"""
        
        html_body += f"""
    </div>
    <div class="footer">
        <p>这是一封自动发送的邮件，请勿直接回复。</p>
        <p><a href="{web_ui_domain}">访问 LinuxDo Monitor</a></p>
    </div>
</body>
</html>
"""
        
        # 生成纯文本邮件
        text_body = f"LinuxDo {frequency_text}摘要\n\n共有 {len(messages)} 条新消息：\n\n"
        
        for site, site_messages in by_site.items():
            text_body += f"=== {site} ({len(site_messages)} 条) ===\n\n"
            
            for i, msg in enumerate(site_messages[:10], 1):
                title = msg.get('title', '无标题')
                url = msg.get('url', '#')
                text_body += f"{i}. {title}\n   {url}\n\n"
            
            if len(site_messages) > 10:
                text_body += f"   还有 {len(site_messages) - 10} 条消息...\n\n"
        
        text_body += f"\n访问 LinuxDo Monitor: {web_ui_domain}\n"
        text_body += "\n这是一封自动发送的邮件，请勿直接回复。"
        
        return html_body, text_body
