"""Tests for Zuanke8CookieManager implementation."""

import pytest
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from cryptography.fernet import Fernet
import requests

from linuxdo.sites.zuanke8_cookie_manager import Zuanke8CookieManager


@pytest.fixture
def temp_dir():
    """Create temporary directory for test files."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield Path(temp_dir)


@pytest.fixture
def mock_config(temp_dir):
    """Mock configuration for Zuanke8CookieManager."""
    return {
        'cookie_file': str(temp_dir / 'test_cookies.json'),
        'base_url': 'https://www.zuanke8.com/',
        'login_check_url': 'home.php?mod=space'
    }


@pytest.fixture
def cookie_manager(mock_config):
    """Create Zuanke8CookieManager instance."""
    return Zuanke8CookieManager(mock_config)


@pytest.fixture
def sample_cookies():
    """Sample cookie data for testing."""
    return {
        'discuz_uid': '12345',
        'discuz_pw': 'abcdef123456',
        'discuz_sid': 'session123',
        'auth_token': 'token456'
    }


class TestZuanke8CookieManagerInitialization:
    """Test cookie manager initialization."""
    
    def test_initialization_with_config(self, mock_config):
        """Test successful initialization with config."""
        manager = Zuanke8CookieManager(mock_config)
        
        assert manager.config == mock_config
        assert str(manager.cookie_file) == mock_config['cookie_file']
        assert manager.base_url == mock_config['base_url']
        assert manager.login_check_url == mock_config['login_check_url']
    
    def test_initialization_with_defaults(self, temp_dir):
        """Test initialization with default values."""
        config = {}
        manager = Zuanke8CookieManager(config)
        
        assert manager.base_url == 'https://www.zuanke8.com/'
        assert manager.login_check_url == 'home.php?mod=space'
        assert 'zuanke8_cookies.json' in str(manager.cookie_file)
    
    def test_directory_creation(self, temp_dir):
        """Test that cookie directory is created if it doesn't exist."""
        nested_path = temp_dir / 'nested' / 'path' / 'cookies.json'
        config = {'cookie_file': str(nested_path)}
        
        manager = Zuanke8CookieManager(config)
        
        assert nested_path.parent.exists()
    
    def test_encryption_key_generation(self, cookie_manager):
        """Test that encryption key is generated."""
        assert cookie_manager._encryption_key is not None
        assert len(cookie_manager._encryption_key) == 44  # Base64 encoded 32-byte key


class TestCookieLoadingSaving:
    """Test cookie loading and saving functionality."""
    
    def test_load_cookies_empty_file(self, cookie_manager):
        """Test loading cookies when file doesn't exist."""
        cookies = cookie_manager.load_cookies()
        assert cookies == {}
    
    def test_save_and_load_cookies(self, cookie_manager, sample_cookies):
        """Test saving and loading cookies."""
        # Save cookies
        cookie_manager.save_cookies(sample_cookies)
        
        # Load cookies
        loaded_cookies = cookie_manager.load_cookies()
        
        assert loaded_cookies == sample_cookies
    
    def test_cookie_encryption(self, cookie_manager, sample_cookies):
        """Test that cookies are encrypted when saved."""
        cookie_manager.save_cookies(sample_cookies)
        
        # Read raw file content
        with open(cookie_manager.cookie_file, 'r') as f:
            raw_data = json.load(f)
        
        # Should be encrypted format
        assert raw_data.get('encrypted') is True
        assert 'cookies' in raw_data
        assert raw_data['cookies'] != json.dumps(sample_cookies)
    
    def test_load_legacy_unencrypted_cookies(self, cookie_manager, sample_cookies):
        """Test loading legacy unencrypted cookie files."""
        # Save unencrypted cookies directly
        with open(cookie_manager.cookie_file, 'w') as f:
            json.dump(sample_cookies, f)
        
        # Should still load correctly
        loaded_cookies = cookie_manager.load_cookies()
        assert loaded_cookies == sample_cookies
    
    def test_corrupted_cookie_file(self, cookie_manager):
        """Test handling of corrupted cookie file."""
        # Write invalid JSON
        with open(cookie_manager.cookie_file, 'w') as f:
            f.write("invalid json content")
        
        cookies = cookie_manager.load_cookies()
        assert cookies == {}
    
    def test_file_permissions(self, cookie_manager, sample_cookies):
        """Test that cookie file has correct permissions."""
        cookie_manager.save_cookies(sample_cookies)
        
        # Check file permissions (should be readable/writable by owner only)
        file_stat = cookie_manager.cookie_file.stat()
        permissions = oct(file_stat.st_mode)[-3:]
        assert permissions == '600'


class TestBrowserImport:
    """Test browser cookie import functionality."""
    
    def test_import_chrome_json_format(self, cookie_manager):
        """Test importing Chrome JSON format cookies."""
        chrome_cookies = json.dumps([
            {
                "name": "discuz_uid",
                "value": "12345",
                "domain": ".zuanke8.com",
                "path": "/",
                "secure": True
            },
            {
                "name": "discuz_pw",
                "value": "abcdef123456",
                "domain": ".zuanke8.com",
                "path": "/",
                "secure": True
            }
        ])
        
        result = cookie_manager.import_from_browser(chrome_cookies)
        
        assert result is True
        loaded_cookies = cookie_manager.load_cookies()
        assert loaded_cookies['discuz_uid'] == '12345'
        assert loaded_cookies['discuz_pw'] == 'abcdef123456'
    
    def test_import_firefox_json_format(self, cookie_manager):
        """Test importing Firefox JSON format cookies."""
        firefox_cookies = json.dumps([
            {
                "Name": "session_id",
                "Value": "session123",
                "Domain": "zuanke8.com"
            },
            {
                "NAME": "auth_token",
                "VALUE": "token456",
                "DOMAIN": "zuanke8.com"
            }
        ])
        
        result = cookie_manager.import_from_browser(firefox_cookies)
        
        assert result is True
        loaded_cookies = cookie_manager.load_cookies()
        assert loaded_cookies['session_id'] == 'session123'
        assert loaded_cookies['auth_token'] == 'token456'
    
    def test_import_simple_dict_format(self, cookie_manager):
        """Test importing simple dictionary format."""
        simple_cookies = json.dumps({
            "user_id": "12345",
            "session": "abc123"
        })
        
        result = cookie_manager.import_from_browser(simple_cookies)
        
        assert result is True
        loaded_cookies = cookie_manager.load_cookies()
        assert loaded_cookies['user_id'] == '12345'
        assert loaded_cookies['session'] == 'abc123'
    
    def test_import_netscape_format(self, cookie_manager):
        """Test importing Netscape format cookies."""
        netscape_cookies = """# Netscape HTTP Cookie File
.zuanke8.com	TRUE	/	FALSE	1234567890	discuz_uid	12345
.zuanke8.com	TRUE	/	FALSE	1234567890	discuz_pw	abcdef123456
"""
        
        result = cookie_manager.import_from_browser(netscape_cookies)
        
        assert result is True
        loaded_cookies = cookie_manager.load_cookies()
        assert loaded_cookies['discuz_uid'] == '12345'
        assert loaded_cookies['discuz_pw'] == 'abcdef123456'
    
    def test_import_invalid_json(self, cookie_manager):
        """Test importing invalid JSON data."""
        invalid_data = "not valid json at all"
        
        result = cookie_manager.import_from_browser(invalid_data)
        
        assert result is False
    
    def test_import_no_zuanke8_cookies(self, cookie_manager):
        """Test importing cookies with no Zuanke8 domain."""
        other_site_cookies = json.dumps([
            {
                "name": "session",
                "value": "123",
                "domain": "example.com"
            }
        ])
        
        result = cookie_manager.import_from_browser(other_site_cookies)
        
        assert result is False
    
    def test_import_mixed_domains(self, cookie_manager):
        """Test importing cookies with mixed domains."""
        mixed_cookies = json.dumps([
            {
                "name": "zuanke8_session",
                "value": "123",
                "domain": ".zuanke8.com"
            },
            {
                "name": "other_session",
                "value": "456",
                "domain": "example.com"
            }
        ])
        
        result = cookie_manager.import_from_browser(mixed_cookies)
        
        assert result is True
        loaded_cookies = cookie_manager.load_cookies()
        assert 'zuanke8_session' in loaded_cookies
        assert 'other_session' not in loaded_cookies


class TestLoginValidation:
    """Test login validation functionality."""
    
    def test_validate_login_success(self, cookie_manager):
        """Test successful login validation."""
        mock_response = Mock()
        mock_response.url = 'https://www.zuanke8.com/home.php?mod=space'
        mock_response.text = '<div>用户信息</div><a href="home.php?mod=space">个人资料</a>'
        mock_response.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        
        result = cookie_manager.validate_login(mock_session)
        
        assert result is True
        mock_session.get.assert_called_once()
    
    def test_validate_login_redirected_to_login(self, cookie_manager):
        """Test login validation when redirected to login page."""
        mock_response = Mock()
        mock_response.url = 'https://www.zuanke8.com/member.php?mod=logging'
        mock_response.text = '<form>登录表单</form>'
        mock_response.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        
        result = cookie_manager.validate_login(mock_session)
        
        assert result is False
    
    def test_validate_login_contains_login_form(self, cookie_manager):
        """Test login validation when page contains login form."""
        mock_response = Mock()
        mock_response.url = 'https://www.zuanke8.com/home.php'
        mock_response.text = '<form>请登录</form><input type="password">'
        mock_response.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.return_value = mock_session
        
        result = cookie_manager.validate_login(mock_session)
        
        assert result is False
    
    def test_validate_login_has_user_indicators(self, cookie_manager):
        """Test login validation with user indicators."""
        mock_response = Mock()
        mock_response.url = 'https://www.zuanke8.com/forum.php'
        mock_response.text = '''
        <div>欢迎回来</div>
        <a href="home.php?mod=space&uid=12345">我的帖子</a>
        <a href="member.php?mod=logging&action=logout">退出</a>
        '''
        mock_response.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        
        result = cookie_manager.validate_login(mock_session)
        
        assert result is True
    
    def test_validate_login_network_error(self, cookie_manager):
        """Test login validation with network error."""
        mock_session = Mock()
        mock_session.get.side_effect = requests.RequestException("Network error")
        
        result = cookie_manager.validate_login(mock_session)
        
        assert result is False
    
    def test_validate_login_timeout(self, cookie_manager):
        """Test login validation with timeout."""
        mock_session = Mock()
        mock_session.get.side_effect = requests.Timeout("Request timeout")
        
        result = cookie_manager.validate_login(mock_session)
        
        assert result is False
    
    def test_validate_login_http_error(self, cookie_manager):
        """Test login validation with HTTP error."""
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = requests.HTTPError("404 Not Found")
        
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        
        result = cookie_manager.validate_login(mock_session)
        
        assert result is False


class TestCookieHeaders:
    """Test cookie header generation."""
    
    def test_get_cookie_headers_with_cookies(self, cookie_manager, sample_cookies):
        """Test getting cookie headers with existing cookies."""
        cookie_manager.save_cookies(sample_cookies)
        
        headers = cookie_manager.get_cookie_headers()
        
        assert 'Cookie' in headers
        cookie_string = headers['Cookie']
        
        # Check that all cookies are included
        for name, value in sample_cookies.items():
            assert f"{name}={value}" in cookie_string
    
    def test_get_cookie_headers_no_cookies(self, cookie_manager):
        """Test getting cookie headers with no cookies."""
        headers = cookie_manager.get_cookie_headers()
        
        assert headers == {}
    
    def test_get_cookie_headers_empty_cookies(self, cookie_manager):
        """Test getting cookie headers with empty cookie dict."""
        cookie_manager.save_cookies({})
        
        headers = cookie_manager.get_cookie_headers()
        
        assert headers == {}
    
    def test_cookie_string_format(self, cookie_manager):
        """Test cookie string formatting."""
        test_cookies = {
            'cookie1': 'value1',
            'cookie2': 'value2',
            'cookie3': 'value3'
        }
        cookie_manager.save_cookies(test_cookies)
        
        headers = cookie_manager.get_cookie_headers()
        cookie_string = headers['Cookie']
        
        # Should be semicolon-separated
        parts = cookie_string.split('; ')
        assert len(parts) == 3
        
        # Each part should be name=value
        for part in parts:
            assert '=' in part
            name, value = part.split('=', 1)
            assert name in test_cookies
            assert test_cookies[name] == value


class TestCookieManagement:
    """Test cookie management operations."""
    
    def test_clear_cookies(self, cookie_manager, sample_cookies):
        """Test clearing cookies."""
        # Save some cookies first
        cookie_manager.save_cookies(sample_cookies)
        assert cookie_manager.cookie_file.exists()
        
        # Clear cookies
        cookie_manager.clear_cookies()
        
        assert not cookie_manager.cookie_file.exists()
    
    def test_clear_cookies_no_file(self, cookie_manager):
        """Test clearing cookies when no file exists."""
        # Should not raise an error
        cookie_manager.clear_cookies()
        
        assert not cookie_manager.cookie_file.exists()
    
    def test_get_cookie_summary(self, cookie_manager, sample_cookies):
        """Test getting cookie summary."""
        cookie_manager.save_cookies(sample_cookies)
        
        summary = cookie_manager.get_cookie_summary()
        
        assert summary['total_cookies'] == len(sample_cookies)
        assert summary['has_auth_cookies'] is True  # discuz_uid should be detected
        assert summary['file_exists'] is True
        assert summary['encrypted'] is True
        assert set(summary['cookie_names']) == set(sample_cookies.keys())
        assert summary['last_modified'] is not None
    
    def test_get_cookie_summary_no_cookies(self, cookie_manager):
        """Test getting cookie summary with no cookies."""
        summary = cookie_manager.get_cookie_summary()
        
        assert summary['total_cookies'] == 0
        assert summary['has_auth_cookies'] is False
        assert summary['file_exists'] is False
        assert summary['cookie_names'] == []
    
    def test_export_cookies_for_browser(self, cookie_manager, sample_cookies):
        """Test exporting cookies for browser."""
        cookie_manager.save_cookies(sample_cookies)
        
        exported = cookie_manager.export_cookies_for_browser()
        
        assert exported is not None
        
        # Parse exported JSON
        browser_cookies = json.loads(exported)
        assert isinstance(browser_cookies, list)
        assert len(browser_cookies) == len(sample_cookies)
        
        # Check format
        for cookie in browser_cookies:
            assert 'name' in cookie
            assert 'value' in cookie
            assert 'domain' in cookie
            assert cookie['domain'] == '.zuanke8.com'
            assert cookie['path'] == '/'
    
    def test_export_cookies_no_cookies(self, cookie_manager):
        """Test exporting cookies when none exist."""
        exported = cookie_manager.export_cookies_for_browser()
        
        assert exported is None
    
    def test_is_cookie_expired(self, cookie_manager):
        """Test checking if cookies are expired."""
        mock_session = Mock()
        
        # Mock successful validation
        with patch.object(cookie_manager, 'validate_login', return_value=True):
            assert cookie_manager.is_cookie_expired(mock_session) is False
        
        # Mock failed validation
        with patch.object(cookie_manager, 'validate_login', return_value=False):
            assert cookie_manager.is_cookie_expired(mock_session) is True
    
    def test_update_cookies_from_session(self, cookie_manager):
        """Test updating cookies from session."""
        # Create mock session with cookies
        mock_session = Mock()
        mock_cookie1 = Mock()
        mock_cookie1.name = 'new_cookie'
        mock_cookie1.value = 'new_value'
        mock_cookie1.domain = 'zuanke8.com'
        
        mock_cookie2 = Mock()
        mock_cookie2.name = 'other_cookie'
        mock_cookie2.value = 'other_value'
        mock_cookie2.domain = 'example.com'  # Should be ignored
        
        mock_session.cookies = [mock_cookie1, mock_cookie2]
        
        # Save some existing cookies
        existing_cookies = {'existing': 'value'}
        cookie_manager.save_cookies(existing_cookies)
        
        # Update from session
        cookie_manager.update_cookies_from_session(mock_session)
        
        # Check updated cookies
        updated_cookies = cookie_manager.load_cookies()
        assert 'existing' in updated_cookies  # Should preserve existing
        assert 'new_cookie' in updated_cookies  # Should add new zuanke8 cookie
        assert 'other_cookie' not in updated_cookies  # Should ignore non-zuanke8


class TestEncryption:
    """Test encryption and decryption functionality."""
    
    def test_encrypt_decrypt_data(self, cookie_manager):
        """Test data encryption and decryption."""
        test_data = "sensitive cookie data"
        
        encrypted = cookie_manager._encrypt_data(test_data)
        decrypted = cookie_manager._decrypt_data(encrypted)
        
        assert encrypted != test_data
        assert decrypted == test_data
    
    def test_encrypt_empty_string(self, cookie_manager):
        """Test encrypting empty string."""
        test_data = ""
        
        encrypted = cookie_manager._encrypt_data(test_data)
        decrypted = cookie_manager._decrypt_data(encrypted)
        
        assert decrypted == test_data
    
    def test_encrypt_unicode_data(self, cookie_manager):
        """Test encrypting Unicode data."""
        test_data = "测试数据 🔒 encryption"
        
        encrypted = cookie_manager._encrypt_data(test_data)
        decrypted = cookie_manager._decrypt_data(encrypted)
        
        assert decrypted == test_data
    
    def test_decrypt_invalid_data(self, cookie_manager):
        """Test decrypting invalid data."""
        invalid_data = "not encrypted data"
        
        # Should return original data if decryption fails
        result = cookie_manager._decrypt_data(invalid_data)
        assert result == invalid_data
    
    def test_encryption_key_persistence(self, mock_config):
        """Test that encryption key is persistent across instances."""
        # Create first manager
        manager1 = Zuanke8CookieManager(mock_config)
        key1 = manager1._encryption_key
        
        # Create second manager with same config
        manager2 = Zuanke8CookieManager(mock_config)
        key2 = manager2._encryption_key
        
        # Keys should be the same
        assert key1 == key2
    
    def test_encryption_key_file_creation(self, temp_dir):
        """Test that encryption key file is created."""
        config = {'cookie_file': str(temp_dir / 'cookies.json')}
        
        manager = Zuanke8CookieManager(config)
        
        key_file = temp_dir / '.zuanke8_key'
        assert key_file.exists()
        
        # Key file should have restricted permissions
        file_stat = key_file.stat()
        permissions = oct(file_stat.st_mode)[-3:]
        assert permissions == '600'


class TestErrorHandling:
    """Test error handling in various scenarios."""
    
    def test_save_cookies_permission_error(self, cookie_manager, sample_cookies):
        """Test handling permission errors when saving cookies."""
        # Make directory read-only
        cookie_manager.cookie_file.parent.chmod(0o444)
        
        try:
            # Should not raise exception, but log error
            cookie_manager.save_cookies(sample_cookies)
        finally:
            # Restore permissions for cleanup
            cookie_manager.cookie_file.parent.chmod(0o755)
    
    def test_load_cookies_permission_error(self, cookie_manager, sample_cookies):
        """Test handling permission errors when loading cookies."""
        # Save cookies first
        cookie_manager.save_cookies(sample_cookies)
        
        # Make file unreadable
        cookie_manager.cookie_file.chmod(0o000)
        
        try:
            # Should return empty dict on error
            cookies = cookie_manager.load_cookies()
            assert cookies == {}
        finally:
            # Restore permissions for cleanup
            cookie_manager.cookie_file.chmod(0o600)
    
    def test_validate_login_malformed_response(self, cookie_manager):
        """Test login validation with malformed response."""
        mock_response = Mock()
        mock_response.url = 'https://www.zuanke8.com/home.php'
        mock_response.text = None  # Malformed response
        mock_response.raise_for_status = Mock()
        
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        
        # Should handle gracefully
        result = cookie_manager.validate_login(mock_session)
        assert result is False
    
    def test_import_browser_malformed_netscape(self, cookie_manager):
        """Test importing malformed Netscape format."""
        malformed_netscape = """# Netscape HTTP Cookie File
invalid line without tabs
.zuanke8.com	incomplete	line
"""
        
        result = cookie_manager.import_from_browser(malformed_netscape)
        
        # Should handle gracefully and return False
        assert result is False


class TestIntegration:
    """Integration tests combining multiple operations."""
    
    def test_full_cookie_lifecycle(self, cookie_manager):
        """Test complete cookie lifecycle."""
        # 1. Import cookies from browser
        browser_data = json.dumps([
            {"name": "session", "value": "abc123", "domain": ".zuanke8.com"}
        ])
        
        import_result = cookie_manager.import_from_browser(browser_data)
        assert import_result is True
        
        # 2. Load and verify cookies
        cookies = cookie_manager.load_cookies()
        assert cookies['session'] == 'abc123'
        
        # 3. Get cookie headers
        headers = cookie_manager.get_cookie_headers()
        assert 'session=abc123' in headers['Cookie']
        
        # 4. Update with additional cookies
        additional_cookies = {'auth': 'token456'}
        cookie_manager.save_cookies({**cookies, **additional_cookies})
        
        # 5. Verify all cookies present
        all_cookies = cookie_manager.load_cookies()
        assert len(all_cookies) == 2
        assert all_cookies['session'] == 'abc123'
        assert all_cookies['auth'] == 'token456'
        
        # 6. Export for browser
        exported = cookie_manager.export_cookies_for_browser()
        exported_data = json.loads(exported)
        assert len(exported_data) == 2
        
        # 7. Clear cookies
        cookie_manager.clear_cookies()
        final_cookies = cookie_manager.load_cookies()
        assert final_cookies == {}
    
    def test_concurrent_access(self, mock_config, sample_cookies):
        """Test concurrent access to cookie file."""
        # Create two managers with same config
        manager1 = Zuanke8CookieManager(mock_config)
        manager2 = Zuanke8CookieManager(mock_config)
        
        # Save cookies with first manager
        manager1.save_cookies(sample_cookies)
        
        # Load with second manager
        loaded_cookies = manager2.load_cookies()
        
        assert loaded_cookies == sample_cookies
    
    def test_cookie_validation_workflow(self, cookie_manager, sample_cookies):
        """Test typical cookie validation workflow."""
        # Save cookies
        cookie_manager.save_cookies(sample_cookies)
        
        # Create mock session
        mock_session = Mock()
        
        # Test successful validation
        mock_response = Mock()
        mock_response.url = 'https://www.zuanke8.com/home.php'
        mock_response.text = '<a href="home.php?mod=space">个人资料</a>'
        mock_response.raise_for_status = Mock()
        mock_session.get.return_value = mock_response
        
        # Validate login
        is_logged_in = cookie_manager.validate_login(mock_session)
        assert is_logged_in is True
        
        # Check if expired (should be False since validation succeeded)
        is_expired = cookie_manager.is_cookie_expired(mock_session)
        assert is_expired is False
        
        # Get summary
        summary = cookie_manager.get_cookie_summary()
        assert summary['total_cookies'] > 0
        assert summary['has_auth_cookies'] is True