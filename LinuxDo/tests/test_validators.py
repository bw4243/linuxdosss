"""Tests for validation utilities."""

import pytest
from linuxdo.validators import (
    sanitize_title, validate_url, validate_post_status, 
    sanitize_log_message, validate_batch_size, validate_score,
    validate_api_key, sanitize_reason, ValidationError
)


class TestSanitizeTitle:
    """Test title sanitization."""
    
    def test_basic_sanitization(self):
        """Test basic title sanitization."""
        assert sanitize_title("  Hello World  ") == "Hello World"
        assert sanitize_title("Hello\n\nWorld") == "Hello World"
        assert sanitize_title("Hello\tWorld") == "Hello World"
    
    def test_control_characters(self):
        """Test control character removal."""
        title_with_control = "Hello\x00\x1f\x7fWorld"
        assert sanitize_title(title_with_control) == "HelloWorld"
    
    def test_length_limit(self):
        """Test title length limiting."""
        long_title = "A" * 600
        result = sanitize_title(long_title)
        assert len(result) <= 503  # 500 + "..."
        assert result.endswith("...")
    
    def test_empty_title(self):
        """Test empty title handling."""
        with pytest.raises(ValidationError):
            sanitize_title("")
        
        with pytest.raises(ValidationError):
            sanitize_title("   ")
    
    def test_invalid_type(self):
        """Test invalid input type."""
        with pytest.raises(ValidationError):
            sanitize_title(123)


class TestValidateUrl:
    """Test URL validation."""
    
    def test_valid_urls(self):
        """Test valid URL validation."""
        valid_urls = [
            "https://linux.do/topic/123",
            "http://linux.do/t/test",
            "https://linux.do/"
        ]
        
        for url in valid_urls:
            result = validate_url(url, allowed_domains=['linux.do'])
            assert result.startswith(('http://', 'https://'))
    
    def test_invalid_schemes(self):
        """Test invalid URL schemes."""
        with pytest.raises(ValidationError):
            validate_url("ftp://linux.do/test")
        
        with pytest.raises(ValidationError):
            validate_url("javascript:alert(1)")
    
    def test_domain_whitelist(self):
        """Test domain whitelist enforcement."""
        with pytest.raises(ValidationError):
            validate_url("https://evil.com/test", allowed_domains=['linux.do'])
    
    def test_path_encoding(self):
        """Test URL path encoding."""
        url_with_chinese = "https://linux.do/t/测试"
        result = validate_url(url_with_chinese, allowed_domains=['linux.do'])
        assert "测试" not in result  # Should be encoded
    
    def test_empty_url(self):
        """Test empty URL handling."""
        with pytest.raises(ValidationError):
            validate_url("")


class TestValidatePostStatus:
    """Test post status validation."""
    
    def test_valid_statuses(self):
        """Test valid status values."""
        valid_statuses = ['new', 'notified', 'filtered', 'error']
        
        for status in valid_statuses:
            assert validate_post_status(status) == status
            assert validate_post_status(status.upper()) == status  # Case insensitive
    
    def test_invalid_status(self):
        """Test invalid status values."""
        with pytest.raises(ValidationError):
            validate_post_status("invalid")
        
        with pytest.raises(ValidationError):
            validate_post_status("")


class TestValidateBatchSize:
    """Test batch size validation."""
    
    def test_valid_sizes(self):
        """Test valid batch sizes."""
        assert validate_batch_size(10) == 10
        assert validate_batch_size(50, max_size=100) == 50
    
    def test_size_limiting(self):
        """Test batch size limiting."""
        assert validate_batch_size(200, max_size=100) == 100
    
    def test_invalid_sizes(self):
        """Test invalid batch sizes."""
        with pytest.raises(ValidationError):
            validate_batch_size(0)
        
        with pytest.raises(ValidationError):
            validate_batch_size(-1)
        
        with pytest.raises(ValidationError):
            validate_batch_size("10")


class TestValidateScore:
    """Test score validation."""
    
    def test_valid_scores(self):
        """Test valid score values."""
        assert validate_score(0.0) == 0.0
        assert validate_score(0.5) == 0.5
        assert validate_score(1.0) == 1.0
        assert validate_score(1) == 1.0  # Int to float conversion
    
    def test_invalid_scores(self):
        """Test invalid score values."""
        with pytest.raises(ValidationError):
            validate_score(-0.1)
        
        with pytest.raises(ValidationError):
            validate_score(1.1)
        
        with pytest.raises(ValidationError):
            validate_score("0.5")


class TestValidateApiKey:
    """Test API key validation."""
    
    def test_valid_api_key(self):
        """Test valid API key."""
        valid_key = "AIzaSyDxKL_1234567890abcdef"
        assert validate_api_key(valid_key) == valid_key
    
    def test_short_api_key(self):
        """Test short API key rejection."""
        with pytest.raises(ValidationError):
            validate_api_key("short")
    
    def test_placeholder_keys(self):
        """Test placeholder key rejection."""
        placeholder_keys = [
            "your_api_key",
            "test-key",
            "fake_key",
            "placeholder",
            "xxxxxxxxxxxxx",
            "aaaaaaaaaa",
            "1234567890"
        ]
        
        for key in placeholder_keys:
            with pytest.raises(ValidationError):
                validate_api_key(key)
    
    def test_empty_api_key(self):
        """Test empty API key handling."""
        with pytest.raises(ValidationError):
            validate_api_key("")
        
        with pytest.raises(ValidationError):
            validate_api_key("   ")


class TestSanitizeLogMessage:
    """Test log message sanitization."""
    
    def test_basic_sanitization(self):
        """Test basic log message sanitization."""
        message = "Hello\nWorld\r\nTest"
        result = sanitize_log_message(message)
        assert "\n" not in result
        assert "\r" not in result
    
    def test_length_limiting(self):
        """Test log message length limiting."""
        long_message = "A" * 1500
        result = sanitize_log_message(long_message)
        assert len(result) <= 1015  # 1000 + "... [truncated]"
        assert result.endswith("... [truncated]")
    
    def test_non_string_input(self):
        """Test non-string input handling."""
        assert sanitize_log_message(123) == "123"
        assert sanitize_log_message(None) == "None"


class TestSanitizeReason:
    """Test reason sanitization."""
    
    def test_basic_sanitization(self):
        """Test basic reason sanitization."""
        assert sanitize_reason("Good reason") == "Good reason"
        assert sanitize_reason("  Spaced  ") == "Spaced"
    
    def test_length_limiting(self):
        """Test reason length limiting."""
        long_reason = "A" * 300
        result = sanitize_reason(long_reason)
        assert len(result) <= 203  # 200 + "..."
        assert result.endswith("...")
    
    def test_empty_reason(self):
        """Test empty reason handling."""
        assert sanitize_reason("") == "no_reason_provided"
        assert sanitize_reason("   ") == "no_reason_provided"
    
    def test_non_string_input(self):
        """Test non-string input handling."""
        assert sanitize_reason(123) == "123"