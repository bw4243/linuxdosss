"""赚客吧 Cookie 管理器."""

import json
import os
import re
import time
from pathlib import Path
from typing import Dict, Any, Optional, Union
from urllib.parse import urljoin
import logging
import base64
import hashlib
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

try:
    from ..structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class Zuanke8CookieManager:
    """赚客吧 Cookie 管理器，支持加密存储和登录状态验证."""
    
    def __init__(self, config: Dict[str, Any]):
        """初始化 Cookie 管理器.
        
        Args:
            config: 配置字典，包含 cookie_file, base_url, login_check_url 等
        """
        self.config = config
        self.cookie_file = Path(config.get('cookie_file', './user_data/zuanke8_cookies.json'))
        self.base_url = config.get('base_url', 'https://www.zuanke8.com/')
        self.login_check_url = config.get('login_check_url', 'home.php?mod=space')
        
        # 确保目录存在
        self.cookie_file.parent.mkdir(parents=True, exist_ok=True)
        
        # 初始化加密密钥
        self._encryption_key = self._get_or_create_encryption_key()
        
    def _get_or_create_encryption_key(self) -> bytes:
        """获取或创建加密密钥."""
        key_file = self.cookie_file.parent / '.zuanke8_key'
        
        if key_file.exists():
            try:
                with open(key_file, 'rb') as f:
                    return f.read()
            except Exception as e:
                log.warning(f"Failed to read encryption key, creating new one: {e}")
        
        # 创建新的加密密钥
        # 使用机器特定信息作为密码基础
        machine_info = f"{os.getenv('COMPUTERNAME', 'default')}-{os.getenv('USERNAME', 'user')}"
        password = machine_info.encode()
        
        # 生成盐值
        salt = os.urandom(16)
        
        # 使用 PBKDF2 生成密钥
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password))
        
        # 保存密钥和盐值
        key_data = {
            'key': base64.b64encode(key).decode(),
            'salt': base64.b64encode(salt).decode()
        }
        
        try:
            with open(key_file, 'w', encoding='utf-8') as f:
                json.dump(key_data, f)
            # 设置文件权限（仅所有者可读写）
            os.chmod(key_file, 0o600)
            log.info("Created new encryption key for Zuanke8 cookies")
        except Exception as e:
            log.error(f"Failed to save encryption key: {e}")
            
        return key
    
    def _encrypt_data(self, data: str) -> str:
        """加密数据."""
        try:
            fernet = Fernet(self._encryption_key)
            encrypted_data = fernet.encrypt(data.encode())
            return base64.b64encode(encrypted_data).decode()
        except Exception as e:
            log.error(f"Failed to encrypt data: {e}")
            return data  # 如果加密失败，返回原始数据
    
    def _decrypt_data(self, encrypted_data: str) -> str:
        """解密数据."""
        try:
            fernet = Fernet(self._encryption_key)
            decoded_data = base64.b64decode(encrypted_data.encode())
            decrypted_data = fernet.decrypt(decoded_data)
            return decrypted_data.decode()
        except Exception as e:
            log.warning(f"Failed to decrypt data, treating as plain text: {e}")
            return encrypted_data  # 如果解密失败，可能是未加密的数据
    
    def load_cookies(self) -> Dict[str, str]:
        """加载 Cookie 数据.
        
        Returns:
            Cookie 字典
        """
        try:
            if not self.cookie_file.exists():
                log.debug("Cookie file does not exist")
                return {}
                
            with open(self.cookie_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 检查是否为加密数据
            if isinstance(data, dict) and 'encrypted' in data and data['encrypted']:
                # 解密 Cookie 数据
                encrypted_cookies = data.get('cookies', '{}')
                cookies_json = self._decrypt_data(encrypted_cookies)
                cookies = json.loads(cookies_json)
            else:
                # 兼容未加密的旧格式
                cookies = data if isinstance(data, dict) else {}
            
            log.debug(f"Loaded {len(cookies)} cookies from {self.cookie_file}")
            return cookies
            
        except Exception as e:
            log.error(f"Failed to load cookies: {e}")
            return {}
    
    def save_cookies(self, cookies: Dict[str, str]) -> None:
        """保存 Cookie 数据（加密存储）.
        
        Args:
            cookies: Cookie 字典
        """
        try:
            # 加密 Cookie 数据
            cookies_json = json.dumps(cookies, ensure_ascii=False)
            encrypted_cookies = self._encrypt_data(cookies_json)
            
            # 构建保存数据
            save_data = {
                'encrypted': True,
                'cookies': encrypted_cookies,
                'timestamp': int(time.time()),
                'version': '1.0'
            }
            
            with open(self.cookie_file, 'w', encoding='utf-8') as f:
                json.dump(save_data, f, indent=2, ensure_ascii=False)
            
            # 设置文件权限（仅所有者可读写）
            os.chmod(self.cookie_file, 0o600)
            
            log.info(f"Saved {len(cookies)} encrypted cookies to {self.cookie_file}")
            
        except Exception as e:
            log.error(f"Failed to save cookies: {e}")
    
    def import_from_browser(self, cookie_data: str) -> bool:
        """从浏览器导入 Cookie 数据.
        
        Args:
            cookie_data: 浏览器导出的 Cookie 数据（JSON 或 Netscape 格式）
            
        Returns:
            是否导入成功
        """
        try:
            cookies = {}
            
            # 尝试解析 JSON 格式
            if cookie_data.strip().startswith('{') or cookie_data.strip().startswith('['):
                cookies_data = json.loads(cookie_data)
                
                if isinstance(cookies_data, list):
                    # Chrome/Firefox JSON 格式
                    for cookie in cookies_data:
                        if isinstance(cookie, dict):
                            # 支持多种字段名格式
                            name = (cookie.get('name') or 
                                   cookie.get('Name') or 
                                   cookie.get('NAME'))
                            value = (cookie.get('value') or 
                                    cookie.get('Value') or 
                                    cookie.get('VALUE'))
                            domain = (cookie.get('domain') or 
                                     cookie.get('Domain') or 
                                     cookie.get('DOMAIN', ''))
                            
                            # 只导入赚客吧相关的 Cookie
                            if name and value and ('zuanke8' in domain.lower() or not domain):
                                cookies[name] = value
                elif isinstance(cookies_data, dict):
                    # 简单的键值对格式
                    cookies = cookies_data
                    
            else:
                # 尝试解析 Netscape 格式
                for line in cookie_data.strip().split('\n'):
                    line = line.strip()
                    if line.startswith('#') or not line:
                        continue
                    
                    parts = line.split('\t')
                    if len(parts) >= 7:
                        domain = parts[0]
                        name = parts[5]
                        value = parts[6]
                        
                        # 只导入赚客吧相关的 Cookie
                        if 'zuanke8' in domain.lower():
                            cookies[name] = value
            
            if cookies:
                self.save_cookies(cookies)
                log.info(f"Successfully imported {len(cookies)} cookies from browser")
                return True
            else:
                log.warning("No valid Zuanke8 cookies found in the provided data")
                return False
                
        except Exception as e:
            log.error(f"Failed to import cookies from browser: {e}")
            return False
    
    def validate_login(self, session) -> bool:
        """验证登录状态.
        
        Args:
            session: requests.Session 对象
            
        Returns:
            是否已登录
        """
        try:
            # 构建检查 URL
            check_url = urljoin(self.base_url, self.login_check_url)

            # TLS verification on by default; ZUANKE8_CA_BUNDLE_PATH is the
            # escape hatch for self-signed certs (same contract as
            # Zuanke8Site.__init__).
            ca_bundle = os.getenv('ZUANKE8_CA_BUNDLE_PATH') or True
            response = session.get(check_url, timeout=30, verify=ca_bundle)
            response.raise_for_status()
            
            # 检查是否重定向到登录页面
            if 'login' in response.url.lower() or 'logging' in response.url.lower():
                log.debug("Redirected to login page, not logged in")
                return False
            
            # 检查页面内容
            content = response.text.lower()
            
            # 如果页面包含登录表单，说明未登录
            if ('登录' in content and 'form' in content) or 'login' in content:
                log.debug("Login form found in page, not logged in")
                return False
            
            # 检查是否包含用户信息相关的内容
            user_indicators = [
                'home.php?mod=space',  # 用户空间链接
                '个人资料',              # 个人资料
                '我的帖子',              # 我的帖子
                'uid=',                 # 用户ID
                '退出',                 # 退出登录
                'logout'                # 英文退出
            ]
            
            has_user_info = any(indicator in content for indicator in user_indicators)
            
            if has_user_info:
                log.debug("User information found, logged in successfully")
                return True
            else:
                log.debug("No user information found, login status unclear")
                return False
                
        except Exception as e:
            log.error(f"Failed to validate login status: {e}")
            return False
    
    def get_cookie_headers(self) -> Dict[str, str]:
        """获取用于 HTTP 请求的 Cookie 头部.
        
        Returns:
            包含 Cookie 头部的字典
        """
        cookies = self.load_cookies()
        if not cookies:
            return {}
        
        # 构建 Cookie 字符串
        cookie_parts = []
        for name, value in cookies.items():
            cookie_parts.append(f"{name}={value}")
        
        cookie_string = '; '.join(cookie_parts)
        
        return {'Cookie': cookie_string} if cookie_string else {}
    
    def clear_cookies(self) -> None:
        """清除保存的 Cookie 数据."""
        try:
            if self.cookie_file.exists():
                self.cookie_file.unlink()
                log.info("Cleared Zuanke8 cookies")
            else:
                log.debug("No cookie file to clear")
        except Exception as e:
            log.error(f"Failed to clear cookies: {e}")
    
    def get_cookie_summary(self) -> Dict[str, Any]:
        """获取 Cookie 状态摘要.
        
        Returns:
            包含 Cookie 状态信息的字典
        """
        cookies = self.load_cookies()
        
        # 检查常见的认证 Cookie
        auth_cookies = [
            'auth', 'sid', 'session', 'token', 'login',
            'discuz_uid', 'discuz_pw', 'discuz_sid'  # Discuz 论坛常见 Cookie
        ]
        
        has_auth_cookies = any(
            any(auth_name in cookie_name.lower() for auth_name in auth_cookies)
            for cookie_name in cookies.keys()
        )
        
        summary = {
            'total_cookies': len(cookies),
            'has_auth_cookies': has_auth_cookies,
            'cookie_names': list(cookies.keys()),
            'file_exists': self.cookie_file.exists(),
            'file_path': str(self.cookie_file),
            'encrypted': True,  # 新版本都是加密的
            'last_modified': None
        }
        
        # 获取文件修改时间
        if self.cookie_file.exists():
            try:
                mtime = self.cookie_file.stat().st_mtime
                summary['last_modified'] = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(mtime))
            except Exception:
                pass
        
        return summary
    
    def export_cookies_for_browser(self) -> Optional[str]:
        """导出 Cookie 数据供浏览器使用.
        
        Returns:
            JSON 格式的 Cookie 数据，如果没有 Cookie 则返回 None
        """
        cookies = self.load_cookies()
        if not cookies:
            return None
        
        try:
            # 转换为浏览器兼容的格式
            browser_cookies = []
            for name, value in cookies.items():
                browser_cookies.append({
                    'name': name,
                    'value': value,
                    'domain': '.zuanke8.com',
                    'path': '/',
                    'secure': True,
                    'httpOnly': False
                })
            
            return json.dumps(browser_cookies, indent=2, ensure_ascii=False)
            
        except Exception as e:
            log.error(f"Failed to export cookies for browser: {e}")
            return None
    
    def is_cookie_expired(self, session) -> bool:
        """检查 Cookie 是否已过期.
        
        Args:
            session: requests.Session 对象
            
        Returns:
            Cookie 是否已过期
        """
        return not self.validate_login(session)
    
    def update_cookies_from_session(self, session) -> None:
        """从 session 中更新 Cookie 数据.
        
        Args:
            session: requests.Session 对象
        """
        try:
            # 从 session 中提取 Cookie
            cookies = {}
            for cookie in session.cookies:
                if 'zuanke8' in cookie.domain.lower():
                    cookies[cookie.name] = cookie.value
            
            if cookies:
                # 合并现有 Cookie
                existing_cookies = self.load_cookies()
                existing_cookies.update(cookies)
                self.save_cookies(existing_cookies)
                log.info(f"Updated {len(cookies)} cookies from session")
            
        except Exception as e:
            log.error(f"Failed to update cookies from session: {e}")