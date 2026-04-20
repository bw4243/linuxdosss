"""
Tests for the ReplyPublisher class.
"""

import asyncio
import json
import pytest
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from dataclasses import dataclass

from linuxdo.reply_publisher import (
    ReplyPublisher, 
    PublishResult, 
    ReplyPublishError,
    AuthenticationError,
    ValidationError,
    RateLimitError
)
from linuxdo.api_scraper import LinuxDoAPIClient


@pytest.fixture
def mock_api_client():
    """Create a mock API client."""
    client = Mock(spec=LinuxDoAPIClient)
    client.base_url = "https://linux.do"
    client.csrf_token = "test-csrf-token"
    client.check_login_status.return_value = True
    client.get_csrf_token.return_value = "test-csrf-token"
    return client


@pytest.fixture
def reply_publisher(mock_api_client):
    """Create a ReplyPublisher instance with mock client."""
    return ReplyPublisher(api_client=mock_api_client)


class TestReplyPublisher:
    """Test cases for ReplyPublisher class."""
    
    def test_init_with_client(self, mock_api_client):
        """Test initialization with provided API client."""
        publisher = ReplyPublisher(api_client=mock_api_client)
        assert publisher.api_client is mock_api_client
        assert publisher.max_retries > 0
        assert publisher.base_backoff > 0
    
    def test_init_without_client(self):
        """Test initialization without API client creates new one."""
        with patch('linuxdo.reply_publisher_optimized.LinuxDoAPIClient') as mock_client_class:
            mock_client = Mock()
            mock_client_class.return_value = mock_client
            
            publisher = ReplyPublisher()
            assert publisher.api_client is mock_client
            mock_client_class.assert_called_once()
    
    def test_validate_reply_data_valid(self, reply_publisher):
        """Test validation with valid data."""
        # Should not raise any exception
        reply_publisher._validate_reply_data(123, "This is a valid reply")
    
    def test_validate_reply_data_invalid_topic_id(self, reply_publisher):
        """Test validation with invalid topic ID."""
        with pytest.raises(ValidationError, match="Invalid topic_id"):
            reply_publisher._validate_reply_data(0, "Valid content")
        
        with pytest.raises(ValidationError, match="Invalid topic_id"):
            reply_publisher._validate_reply_data(-1, "Valid content")
        
        with pytest.raises(ValidationError, match="Invalid topic_id"):
            reply_publisher._validate_reply_data("invalid", "Valid content")
    
    def test_validate_reply_data_empty_content(self, reply_publisher):
        """Test validation with empty content."""
        with pytest.raises(ValidationError, match="Reply content cannot be empty"):
            reply_publisher._validate_reply_data(123, "")
        
        with pytest.raises(ValidationError, match="Reply content cannot be empty"):
            reply_publisher._validate_reply_data(123, None)
        
        with pytest.raises(ValidationError, match="Reply content cannot be empty"):
            reply_publisher._validate_reply_data(123, "   ")
    
    def test_validate_reply_data_too_long(self, reply_publisher):
        """Test validation with content that's too long."""
        with patch('linuxdo.reply_publisher_optimized.cfg') as mock_cfg:
            mock_cfg.ai_reply_max_reply_length = 10
            
            with pytest.raises(ValidationError, match="Reply content too long"):
                reply_publisher._validate_reply_data(123, "This content is way too long")
    
    def test_contains_suspicious_content(self, reply_publisher):
        """Test suspicious content detection."""
        # Safe content
        assert not reply_publisher._contains_suspicious_content("This is a normal reply")
        
        # Suspicious content
        assert reply_publisher._contains_suspicious_content("<script>alert('xss')</script>")
        assert reply_publisher._contains_suspicious_content("javascript:alert('xss')")
        assert reply_publisher._contains_suspicious_content("<iframe src='evil.com'></iframe>")
        assert reply_publisher._contains_suspicious_content("data:text/html,<script>alert(1)</script>")
    
    @pytest.mark.asyncio
    async def test_ensure_authentication_success(self, reply_publisher, mock_api_client):
        """Test successful authentication check."""
        mock_api_client.check_login_status.return_value = True
        
        result = await reply_publisher._ensure_authentication()
        assert result is True
        mock_api_client.check_login_status.assert_called_once_with(require_cf_clearance=True)
    
    @pytest.mark.asyncio
    async def test_ensure_authentication_failure(self, reply_publisher, mock_api_client):
        """Test failed authentication check."""
        mock_api_client.check_login_status.return_value = False
        
        result = await reply_publisher._ensure_authentication()
        assert result is False
        mock_api_client.check_login_status.assert_called_once_with(require_cf_clearance=True)
    
    @pytest.mark.asyncio
    async def test_ensure_authentication_exception(self, reply_publisher, mock_api_client):
        """Test authentication check with exception."""
        mock_api_client.check_login_status.side_effect = Exception("Network error")
        
        result = await reply_publisher._ensure_authentication()
        assert result is False
    
    @pytest.mark.asyncio
    async def test_ensure_csrf_token_existing(self, reply_publisher, mock_api_client):
        """Test CSRF token check when token already exists."""
        mock_api_client.csrf_token = "existing-token"
        
        result = await reply_publisher._ensure_csrf_token()
        assert result is True
        mock_api_client.get_csrf_token.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_ensure_csrf_token_obtain_success(self, reply_publisher, mock_api_client):
        """Test successful CSRF token acquisition."""
        mock_api_client.csrf_token = None
        mock_api_client.get_csrf_token.return_value = "new-token"
        
        result = await reply_publisher._ensure_csrf_token()
        assert result is True
        mock_api_client.get_csrf_token.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_ensure_csrf_token_obtain_failure(self, reply_publisher, mock_api_client):
        """Test failed CSRF token acquisition."""
        mock_api_client.csrf_token = None
        mock_api_client.get_csrf_token.return_value = None
        
        result = await reply_publisher._ensure_csrf_token()
        assert result is False
        mock_api_client.get_csrf_token.assert_called_once()
    
    def test_prepare_reply_data(self, reply_publisher):
        """Test reply data preparation."""
        topic_id = 123
        content = "  This is a test reply  "

        data = reply_publisher._prepare_reply_data(topic_id, content)

        assert data['raw'] == "This is a test reply"
        assert data['topic_id'] == 123
        assert data['reply_to_post_number'] is None
        # Optimized publisher mirrors Discourse's serializedFieldsForCreate and
        # omits the legacy `category` field that the old publisher added with
        # a default of None (CF-3 consolidation).
        assert 'category' not in data
        assert data['archetype'] == 'regular'
        assert isinstance(data['typing_duration_msecs'], int)
        assert isinstance(data['composer_open_duration_msecs'], int)
    
    def test_extract_retry_after_header(self, reply_publisher):
        """Test retry-after extraction from headers."""
        # Mock response with Retry-After header
        response = Mock()
        response.headers = {'Retry-After': '120'}
        
        result = reply_publisher._extract_retry_after(response)
        assert result == 120
    
    def test_extract_retry_after_rate_limit_reset(self, reply_publisher):
        """Test retry-after extraction from rate limit reset header."""
        import time
        future_time = int(time.time()) + 300
        
        response = Mock()
        response.headers = {'X-RateLimit-Reset': str(future_time)}
        
        result = reply_publisher._extract_retry_after(response)
        assert 290 <= result <= 300  # Allow some variance for test execution time
    
    def test_extract_retry_after_default(self, reply_publisher):
        """Test retry-after default value."""
        response = Mock()
        response.headers = {}
        
        result = reply_publisher._extract_retry_after(response)
        assert result == 60
    
    def test_handle_publish_response_success(self, reply_publisher):
        """Test handling successful publish response."""
        response = Mock()
        response.status_code = 200
        response.json.return_value = {'id': 456}
        
        result = reply_publisher._handle_publish_response(response, 123)
        
        assert result.success is True
        assert result.post_id == 456
        assert result.error_message is None
    
    def test_handle_publish_response_success_no_post_id(self, reply_publisher):
        """Test handling successful response without post ID."""
        response = Mock()
        response.status_code = 200
        response.json.side_effect = json.JSONDecodeError("Invalid JSON", "", 0)
        
        result = reply_publisher._handle_publish_response(response, 123)
        
        assert result.success is True
        assert result.post_id is None
    
    def test_handle_publish_response_rate_limit(self, reply_publisher):
        """Test handling rate limit response."""
        response = Mock()
        response.status_code = 429
        response.headers = {'Retry-After': '300'}
        
        result = reply_publisher._handle_publish_response(response, 123)
        
        assert result.success is False
        assert "Rate limited" in result.error_message
        assert result.retry_after == 300
    
    def test_handle_publish_response_forbidden(self, reply_publisher):
        """Test handling forbidden response."""
        response = Mock()
        response.status_code = 403
        
        result = reply_publisher._handle_publish_response(response, 123)
        
        assert result.success is False
        assert "Forbidden" in result.error_message
        assert "authentication" in result.error_message
    
    def test_handle_publish_response_validation_error(self, reply_publisher):
        """Test handling validation error response."""
        response = Mock()
        response.status_code = 422
        response.json.return_value = {'errors': ['Content is too short', 'Invalid format']}
        
        result = reply_publisher._handle_publish_response(response, 123)
        
        assert result.success is False
        assert "Validation error" in result.error_message
        assert "Content is too short" in result.error_message
        assert "Invalid format" in result.error_message
    
    def test_handle_publish_response_other_error(self, reply_publisher):
        """Test handling other HTTP errors."""
        response = Mock()
        response.status_code = 500
        response.text = "Internal Server Error"
        
        result = reply_publisher._handle_publish_response(response, 123)
        
        assert result.success is False
        assert "HTTP 500" in result.error_message
    
    @pytest.mark.asyncio
    async def test_make_publish_request_success(self, reply_publisher, mock_api_client):
        """Test successful publish request."""
        reply_data = {'topic_id': 123, 'raw': 'Test reply'}
        
        # Mock successful response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'id': 456}
        mock_api_client._make_request.return_value = mock_response
        
        with patch('asyncio.sleep'):  # Skip the delay
            result = await reply_publisher._make_publish_request(reply_data)
        
        assert result.success is True
        assert result.post_id == 456
        
        # Verify request was made correctly
        mock_api_client._make_request.assert_called_once()
        call_args = mock_api_client._make_request.call_args
        assert call_args[0][0] == 'POST'  # method
        assert '/posts' in call_args[0][1]  # URL
        assert call_args[1]['data'] == reply_data
        assert 'X-CSRF-Token' in call_args[1]['headers']
    
    @pytest.mark.asyncio
    async def test_make_publish_request_exception(self, reply_publisher, mock_api_client):
        """Test publish request with exception."""
        reply_data = {'topic_id': 123, 'raw': 'Test reply'}
        mock_api_client._make_request.side_effect = Exception("Network error")
        
        with patch('asyncio.sleep'):  # Skip the delay
            result = await reply_publisher._make_publish_request(reply_data)
        
        assert result.success is False
        assert "Network error" in result.error_message
    
    @pytest.mark.asyncio
    async def test_publish_with_retry_success_first_attempt(self, reply_publisher):
        """Test successful publish on first attempt."""
        reply_data = {'topic_id': 123, 'raw': 'Test reply'}
        
        with patch.object(reply_publisher, '_make_publish_request') as mock_publish:
            mock_publish.return_value = PublishResult(success=True, post_id=456)
            
            result = await reply_publisher._publish_with_retry(reply_data)
        
        assert result.success is True
        assert result.post_id == 456
        mock_publish.assert_called_once_with(reply_data)
    
    @pytest.mark.asyncio
    async def test_publish_with_retry_success_after_retry(self, reply_publisher):
        """Test successful publish after retry."""
        reply_data = {'topic_id': 123, 'raw': 'Test reply'}
        
        with patch.object(reply_publisher, '_make_publish_request') as mock_publish:
            # First attempt fails, second succeeds
            mock_publish.side_effect = [
                PublishResult(success=False, error_message="Temporary error"),
                PublishResult(success=True, post_id=456)
            ]
            
            with patch('asyncio.sleep'):  # Skip delays
                result = await reply_publisher._publish_with_retry(reply_data)
        
        assert result.success is True
        assert result.post_id == 456
        assert mock_publish.call_count == 2
    
    @pytest.mark.asyncio
    async def test_publish_with_retry_rate_limit_with_retry_after(self, reply_publisher):
        """Test retry with rate limit and retry-after."""
        reply_data = {'topic_id': 123, 'raw': 'Test reply'}
        
        with patch.object(reply_publisher, '_make_publish_request') as mock_publish:
            # First attempt rate limited, second succeeds
            mock_publish.side_effect = [
                PublishResult(success=False, error_message="rate limit exceeded", retry_after=30),
                PublishResult(success=True, post_id=456)
            ]
            
            with patch('asyncio.sleep') as mock_sleep:
                result = await reply_publisher._publish_with_retry(reply_data)
        
        assert result.success is True
        assert result.post_id == 456
        # Should respect retry_after before the next retry, even if exponential backoff also runs.
        mock_sleep.assert_any_call(30)
    
    @pytest.mark.asyncio
    async def test_publish_with_retry_all_attempts_fail(self, reply_publisher):
        """Test when all retry attempts fail."""
        reply_data = {'topic_id': 123, 'raw': 'Test reply'}
        reply_publisher.max_retries = 2
        
        with patch.object(reply_publisher, '_make_publish_request') as mock_publish:
            mock_publish.return_value = PublishResult(success=False, error_message="Persistent error")
            
            with patch('asyncio.sleep'):  # Skip delays
                result = await reply_publisher._publish_with_retry(reply_data)
        
        assert result.success is False
        assert "Persistent error" in result.error_message
        assert mock_publish.call_count == reply_publisher.max_retries + 1
    
    @pytest.mark.asyncio
    async def test_publish_with_retry_authentication_error(self, reply_publisher):
        """Test retry stops on authentication error."""
        reply_data = {'topic_id': 123, 'raw': 'Test reply'}
        
        with patch.object(reply_publisher, '_make_publish_request') as mock_publish:
            mock_publish.return_value = PublishResult(success=False, error_message="authentication failed")
            
            with pytest.raises(AuthenticationError):
                await reply_publisher._publish_with_retry(reply_data)
        
        # Should not retry on authentication errors
        mock_publish.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_publish_reply_full_workflow_success(self, reply_publisher):
        """Test complete successful publish workflow."""
        topic_id = 123
        content = "This is a test reply"
        
        with patch.object(reply_publisher, '_ensure_authentication', return_value=True), \
             patch.object(reply_publisher, '_ensure_csrf_token', return_value=True), \
             patch.object(reply_publisher, '_publish_with_retry') as mock_publish:
            
            mock_publish.return_value = PublishResult(success=True, post_id=456)
            
            result = await reply_publisher.publish_reply(topic_id, content)
        
        assert result.success is True
        assert result.post_id == 456
        mock_publish.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_publish_reply_authentication_failure(self, reply_publisher):
        """Test publish workflow with authentication failure."""
        topic_id = 123
        content = "This is a test reply"
        
        with patch.object(reply_publisher, '_ensure_authentication', return_value=False):
            result = await reply_publisher.publish_reply(topic_id, content)
        
        assert result.success is False
        assert "Authentication failed" in result.error_message
    
    @pytest.mark.asyncio
    async def test_publish_reply_csrf_failure(self, reply_publisher):
        """Test publish workflow with CSRF token failure."""
        topic_id = 123
        content = "This is a test reply"
        
        with patch.object(reply_publisher, '_ensure_authentication', return_value=True), \
             patch.object(reply_publisher, '_ensure_csrf_token', return_value=False):
            
            result = await reply_publisher.publish_reply(topic_id, content)
        
        assert result.success is False
        assert "Failed to obtain CSRF token" in result.error_message
    
    @pytest.mark.asyncio
    async def test_publish_reply_validation_error(self, reply_publisher):
        """Test publish workflow with validation error."""
        topic_id = 0  # Invalid topic ID
        content = "This is a test reply"
        
        result = await reply_publisher.publish_reply(topic_id, content)
        
        assert result.success is False
        assert "Invalid topic_id" in result.error_message
    
    @pytest.mark.asyncio
    async def test_publish_reply_unexpected_error(self, reply_publisher):
        """Test publish workflow with unexpected error."""
        topic_id = 123
        content = "This is a test reply"
        
        with patch.object(reply_publisher, '_ensure_authentication', side_effect=Exception("Unexpected error")):
            result = await reply_publisher.publish_reply(topic_id, content)
        
        assert result.success is False
        assert "Unexpected error" in result.error_message
    
    def test_close(self, reply_publisher):
        """Test closing the publisher."""
        # Should not raise any exception
        reply_publisher.close()


if __name__ == '__main__':
    pytest.main([__file__])
