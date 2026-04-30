"""Tests for configuration management."""

import os
import tempfile
import pytest
from unittest.mock import patch

from linuxdo.config import Config, _validate_url, _validate_path, _validate_positive_int
from linuxdo.config_validator import validate_config


class TestConfigValidation:
    """Test configuration validation functions."""
    
    def test_validate_url_valid(self):
        """Test valid URL validation."""
        valid_urls = [
            "https://linux.do/",
            "http://example.com/path",
            "https://api.example.com:8080/v1"
        ]
        
        for url in valid_urls:
            result = _validate_url(url, "TEST_URL")
            assert result == url
    
    def test_validate_url_invalid(self):
        """Test invalid URL validation."""
        invalid_urls = [
            "",
            "not-a-url",
            "ftp://example.com",
            "javascript:alert(1)"
        ]
        
        for url in invalid_urls:
            with pytest.raises(ValueError):
                _validate_url(url, "TEST_URL")
    
    def test_validate_path_creation(self):
        """Test path validation with directory creation."""
        with tempfile.TemporaryDirectory() as temp_dir:
            test_path = os.path.join(temp_dir, "subdir", "file.db")
            result = _validate_path(test_path, "TEST_PATH")
            
            # Should create parent directory
            assert os.path.exists(os.path.dirname(result))
            assert os.path.isabs(result)
    
    def test_validate_positive_int(self):
        """Test positive integer validation."""
        assert _validate_positive_int("10", "TEST_INT") == 10
        assert _validate_positive_int("1", "TEST_INT", min_val=1) == 1
        
        with pytest.raises(ValueError):
            _validate_positive_int("0", "TEST_INT", min_val=1)
        
        with pytest.raises(ValueError):
            _validate_positive_int("not-a-number", "TEST_INT")


class TestConfigFromEnv:
    """Test configuration loading from environment."""
    
    def test_minimal_config(self):
        """Test loading minimal valid configuration."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            
            assert config.scrape_interval_minutes == 10
            assert config.base_url == "https://linux.do/"
            assert config.headless is True
            assert config.relevance_threshold == 0.7
    
    def test_boolean_parsing(self):
        """Test boolean environment variable parsing."""
        test_cases = [
            ("true", True),
            ("1", True), 
            ("yes", True),
            ("false", False),
            ("0", False),
            ("no", False)
        ]
        
        for env_value, expected in test_cases:
            env_vars = {
                "HEADLESS": env_value,
                "SCRAPE_INTERVAL_MINUTES": "10",
                "LINUXDO_BASE_URL": "https://linux.do/",
                "USER_DATA_DIR_PATH": "./test_user_data",
                "DB_PATH": "./test_data/posts.db", 
                "LOCK_FILE_PATH": "./test_data/lock.file",
                "MAX_NEW_ITEMS_PER_RUN": "20",
                "RELEVANCE_THRESHOLD": "0.7",
                "INTEREST_PROMPT": "test prompt",
                "NAV_TIMEOUT_MS": "30000",
                "MAX_RETRIES": "3",
                "BASE_BACKOFF_SECONDS": "1.5"
            }
            
            with patch.dict(os.environ, env_vars, clear=True):
                config = Config.from_env()
                assert config.headless == expected

    def test_cf_phase_e_defaults_when_env_unset(self):
        """CF-8: new env vars fall back to the documented defaults and match
        the legacy hardcoded values so existing deployments don't shift."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            # Defaults baked into the old hardcoded paths
            assert config.circuit_breaker_threshold == 3
            assert config.circuit_breaker_timeout_seconds == 300
            # REPLY_RETRY_MAX_ATTEMPTS inherits from MAX_RETRIES when unset
            assert config.reply_retry_max_attempts == 3
            # REPLY_RETRY_BASE_BACKOFF_SECONDS inherits from BASE_BACKOFF_SECONDS
            assert config.reply_retry_base_backoff_seconds == 1.5
            assert config.reply_retry_max_backoff_seconds == 30.0

    def test_cf_phase_e_env_vars_honored(self):
        """CF-8: operators can tune each knob independently via .env."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5",
            "CIRCUIT_BREAKER_THRESHOLD": "5",
            "CIRCUIT_BREAKER_TIMEOUT_SECONDS": "600",
            "REPLY_RETRY_MAX_ATTEMPTS": "7",
            "REPLY_RETRY_BASE_BACKOFF_SECONDS": "2.0",
            "REPLY_RETRY_MAX_BACKOFF_SECONDS": "60.0",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            assert config.circuit_breaker_threshold == 5
            assert config.circuit_breaker_timeout_seconds == 600
            assert config.reply_retry_max_attempts == 7
            assert config.reply_retry_base_backoff_seconds == 2.0
            assert config.reply_retry_max_backoff_seconds == 60.0

    def test_cf_phase_e_rejects_max_backoff_below_base(self):
        """Guard against a common operator mistake: MAX_BACKOFF < BASE_BACKOFF
        would let exponential backoff exceed the cap immediately on the first
        retry and silently waste the max value."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5",
            "REPLY_RETRY_BASE_BACKOFF_SECONDS": "10.0",
            "REPLY_RETRY_MAX_BACKOFF_SECONDS": "5.0",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(Exception) as exc_info:
                Config.from_env()
            assert "REPLY_RETRY_MAX_BACKOFF_SECONDS" in str(exc_info.value)

    def test_cf7_clearance_ttl_defaults_to_one_hour(self):
        """CF-7: absent env → 3600s default matches the Plans.md contract."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            assert config.cf_clearance_ttl_seconds == 3600
            assert config.auto_refresh_cookies is True

    def test_cf7_clearance_ttl_zero_is_valid_kill_switch(self):
        """CF_CLEARANCE_TTL_SECONDS=0 must pass validation so operators can
        disable proactive refresh without editing code."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5",
            "CF_CLEARANCE_TTL_SECONDS": "0",
            "AUTO_REFRESH_COOKIES": "false",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            assert config.cf_clearance_ttl_seconds == 0
            assert config.auto_refresh_cookies is False


class TestConfigValidator:
    """Test comprehensive configuration validator."""
    
    def test_validate_config_minimal(self):
        """Test config validation with minimal setup."""
        env_vars = {
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            
            assert isinstance(result, dict)
            assert "valid" in result
            assert "errors" in result
            assert "warnings" in result
    
    def test_validate_config_with_api_keys(self):
        """Test config validation with API keys."""
        env_vars = {
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "WECHAT_WEBHOOK": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            
            # Should have fewer warnings with API keys set
            assert len(result["warnings"]) < 2
    
    def test_validate_config_invalid_values(self):
        """Test config validation with invalid values."""
        env_vars = {
            "GOOGLE_API_KEY": "short",  # Too short
            "WECHAT_WEBHOOK": "not-a-url",  # Invalid URL
            "RELEVANCE_THRESHOLD": "2.0",  # Out of range
            "MAX_RETRIES": "0"  # Below minimum
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            
            assert not result["valid"]
            assert len(result["errors"]) > 0


class TestAIReplyConfig:
    """Test AI reply configuration."""
    
    def test_ai_reply_disabled_by_default(self):
        """Test that AI reply is disabled by default."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            assert config.ai_reply_enabled is False
            assert config.ai_reply_keywords == "抽奖,抽取,送,免费,赠送,活动"
            assert config.ai_reply_interval_minutes == 30
            assert config.ai_reply_max_per_run == 5
            assert config.ai_reply_min_reply_length == 20
    
    def test_ai_reply_enabled_config(self):
        """Test AI reply enabled configuration."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5",
            "AI_REPLY_ENABLED": "true",
            "AI_REPLY_KEYWORDS": "test,keywords",
            "AI_REPLY_INTERVAL_MINUTES": "60",
            "AI_REPLY_MAX_PER_RUN": "3",
            "AI_REPLY_MIN_REPLY_LENGTH": "20",
            "AI_REPLY_MAX_REPLY_LENGTH": "150"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            assert config.ai_reply_enabled is True
            assert config.ai_reply_keywords == "test,keywords"
            assert config.ai_reply_interval_minutes == 60
            assert config.ai_reply_max_per_run == 3
            assert config.ai_reply_min_reply_length == 20
            assert config.ai_reply_max_reply_length == 150
    
    def test_ai_reply_validation_without_api_key(self):
        """Test AI reply validation fails without Google API key."""
        env_vars = {
            "AI_REPLY_ENABLED": "true",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("GOOGLE_API_KEY" in error for error in result["errors"])
    
    def test_ai_reply_validation_with_api_key(self):
        """Test AI reply validation passes with Google API key."""
        env_vars = {
            "AI_REPLY_ENABLED": "true",
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            # Should not have API key related errors
            assert not any("GOOGLE_API_KEY" in error for error in result["errors"])
    
    def test_ai_reply_invalid_interval(self):
        """Test AI reply validation with invalid interval."""
        env_vars = {
            "AI_REPLY_ENABLED": "true",
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "AI_REPLY_INTERVAL_MINUTES": "2",  # Too low
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("AI_REPLY_INTERVAL_MINUTES" in error for error in result["errors"])


class TestZuanke8Config:
    """Test Zuanke8 configuration."""
    
    def test_zuanke8_disabled_by_default(self):
        """Test that Zuanke8 is disabled by default."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            assert config.zuanke8_enabled is False
            assert config.zuanke8_base_url == "https://www.zuanke8.com/"
            assert config.zuanke8_target_forum == "forum-2-1.html"
            assert config.zuanke8_max_posts_per_run == 30
            assert config.zuanke8_ai_keywords == "薅羊毛,立减金,优惠券,返现,免费,福利,抽奖,活动"
            assert config.zuanke8_interest_prompt == "对薅羊毛线报、立减金活动、优惠券信息、返现活动感兴趣"
    
    def test_zuanke8_enabled_config(self):
        """Test Zuanke8 enabled configuration."""
        env_vars = {
            "SCRAPE_INTERVAL_MINUTES": "10",
            "LINUXDO_BASE_URL": "https://linux.do/",
            "USER_DATA_DIR_PATH": "./test_user_data",
            "DB_PATH": "./test_data/posts.db",
            "LOCK_FILE_PATH": "./test_data/lock.file",
            "MAX_NEW_ITEMS_PER_RUN": "20",
            "HEADLESS": "true",
            "RELEVANCE_THRESHOLD": "0.7",
            "INTEREST_PROMPT": "test prompt",
            "NAV_TIMEOUT_MS": "30000",
            "MAX_RETRIES": "3",
            "BASE_BACKOFF_SECONDS": "1.5",
            "ZUANKE8_ENABLED": "true",
            "ZUANKE8_BASE_URL": "https://test.zuanke8.com/",
            "ZUANKE8_TARGET_FORUM": "test-forum.html",
            "ZUANKE8_MAX_POSTS_PER_RUN": "50",
            "ZUANKE8_AI_KEYWORDS": "test,keywords",
            "ZUANKE8_INTEREST_PROMPT": "test interest prompt",
            "ZUANKE8_REQUEST_DELAY_MIN": "1.0",
            "ZUANKE8_REQUEST_DELAY_MAX": "3.0"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            assert config.zuanke8_enabled is True
            assert config.zuanke8_base_url == "https://test.zuanke8.com/"
            assert config.zuanke8_target_forum == "test-forum.html"
            assert config.zuanke8_max_posts_per_run == 50
            assert config.zuanke8_ai_keywords == "test,keywords"
            assert config.zuanke8_interest_prompt == "test interest prompt"
            assert config.zuanke8_request_delay_min == 1.0
            assert config.zuanke8_request_delay_max == 3.0
    
    def test_zuanke8_validation_without_api_key(self):
        """Test Zuanke8 validation fails without Google API key."""
        env_vars = {
            "ZUANKE8_ENABLED": "true",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("GOOGLE_API_KEY" in error for error in result["errors"])
    
    def test_zuanke8_validation_with_api_key(self):
        """Test Zuanke8 validation passes with Google API key."""
        env_vars = {
            "ZUANKE8_ENABLED": "true",
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            # Should not have API key related errors
            assert not any("GOOGLE_API_KEY" in error for error in result["errors"])
    
    def test_zuanke8_invalid_base_url(self):
        """Test Zuanke8 validation with invalid base URL."""
        env_vars = {
            "ZUANKE8_ENABLED": "true",
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "ZUANKE8_BASE_URL": "not-a-url",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("ZUANKE8_BASE_URL" in error for error in result["errors"])
    
    def test_zuanke8_empty_target_forum(self):
        """Test Zuanke8 validation with empty target forum."""
        env_vars = {
            "ZUANKE8_ENABLED": "true",
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "ZUANKE8_TARGET_FORUM": "",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("ZUANKE8_TARGET_FORUM" in error for error in result["errors"])
    
    def test_zuanke8_empty_keywords(self):
        """Test Zuanke8 validation with empty keywords."""
        env_vars = {
            "ZUANKE8_ENABLED": "true",
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "ZUANKE8_AI_KEYWORDS": "",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("ZUANKE8_AI_KEYWORDS" in error for error in result["errors"])
    
    def test_zuanke8_short_interest_prompt(self):
        """Test Zuanke8 validation with short interest prompt."""
        env_vars = {
            "ZUANKE8_ENABLED": "true",
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "ZUANKE8_INTEREST_PROMPT": "hi",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("ZUANKE8_INTEREST_PROMPT" in error for error in result["errors"])
    
    def test_zuanke8_invalid_max_posts(self):
        """Test Zuanke8 validation with invalid max posts."""
        env_vars = {
            "ZUANKE8_ENABLED": "true",
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "ZUANKE8_MAX_POSTS_PER_RUN": "150",  # Too high
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("ZUANKE8_MAX_POSTS_PER_RUN" in error for error in result["errors"])
    
    def test_zuanke8_invalid_delay_range(self):
        """Test Zuanke8 validation with invalid delay range."""
        env_vars = {
            "ZUANKE8_ENABLED": "true",
            "GOOGLE_API_KEY": "AIzaSyDxKL_valid_key_1234567890",
            "ZUANKE8_REQUEST_DELAY_MIN": "5.0",
            "ZUANKE8_REQUEST_DELAY_MAX": "3.0",  # Min > Max
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("ZUANKE8_REQUEST_DELAY_MIN" in error for error in result["errors"])
    
    def test_zuanke8_disabled_warning(self):
        """Test Zuanke8 disabled warning."""
        env_vars = {
            "ZUANKE8_ENABLED": "false",
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert any("ZUANKE8_ENABLED is false" in warning for warning in result["warnings"])
    
    def test_zuanke8_boolean_validation(self):
        """Test Zuanke8 boolean value validation."""
        test_cases = [
            ("true", True),
            ("1", True), 
            ("yes", True),
            ("false", False),
            ("0", False),
            ("no", False)
        ]
        
        for env_value, expected in test_cases:
            env_vars = {
                "ZUANKE8_ENABLED": env_value,
                "SCRAPE_INTERVAL_MINUTES": "10",
                "LINUXDO_BASE_URL": "https://linux.do/",
                "USER_DATA_DIR_PATH": "./test_user_data",
                "DB_PATH": "./test_data/posts.db", 
                "LOCK_FILE_PATH": "./test_data/lock.file",
                "MAX_NEW_ITEMS_PER_RUN": "20",
                "RELEVANCE_THRESHOLD": "0.7",
                "INTEREST_PROMPT": "test prompt",
                "NAV_TIMEOUT_MS": "30000",
                "MAX_RETRIES": "3",
                "BASE_BACKOFF_SECONDS": "1.5"
            }
            
            with patch.dict(os.environ, env_vars, clear=True):
                config = Config.from_env()
                assert config.zuanke8_enabled == expected
    
    def test_zuanke8_invalid_boolean(self):
        """Test Zuanke8 validation with invalid boolean value."""
        env_vars = {
            "ZUANKE8_ENABLED": "maybe",  # Invalid boolean
            "LINUXDO_BASE_URL": "https://linux.do/"
        }
        
        with patch.dict(os.environ, env_vars, clear=True):
            result = validate_config()
            assert not result["valid"]
            assert any("ZUANKE8_ENABLED must be true/false" in error for error in result["errors"])
