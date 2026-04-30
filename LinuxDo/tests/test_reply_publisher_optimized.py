"""
Tests for the optimized ReplyPublisher class.

Tests the improvements made based on reverse engineering of reply.js:
- Dynamic typing duration calculation
- Proper request data structure
- Realistic composer duration
- Correct header configuration
"""

import asyncio
import json
import pytest
from unittest.mock import Mock, AsyncMock, patch, MagicMock

from linuxdo.reply_publisher_optimized import (
    ReplyPublisherOptimized, 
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
    client.csrf_token = "test-csrf-token-from-meta-tag"
    client.check_login_status.return_value = True
    client.get_csrf_token.return_value = "test-csrf-token-from-meta-tag"
    return client


@pytest.fixture
def reply_publisher(mock_api_client):
    """Create an optimized ReplyPublisher instance with mock client."""
    return ReplyPublisherOptimized(api_client=mock_api_client)


class TestReplyDataPreparation:
    """Test reply data preparation with optimizations."""
    
    def test_typing_duration_short_content(self, reply_publisher):
        """Test typing duration calculation for short content (50 chars)."""
        content = "x" * 50
        data = reply_publisher._prepare_reply_data(123, content)

        # Randomized formula: 50 * uniform(15,28) + uniform(800,1500), then
        # * uniform(1.0,1.3), floor 1000, cap 60000. Expected range ≈ 1500-3800ms.
        assert 'typing_duration_msecs' in data
        assert 1000 <= data['typing_duration_msecs'] <= 4000

    def test_typing_duration_medium_content(self, reply_publisher):
        """Test typing duration calculation for medium content (200 chars)."""
        content = "x" * 200
        data = reply_publisher._prepare_reply_data(123, content)

        # Expected range ≈ 3800-9300ms with randomized formula.
        assert 3500 <= data['typing_duration_msecs'] <= 9500

    def test_typing_duration_long_content(self, reply_publisher):
        """Test typing duration calculation for long content (1000 chars)."""
        content = "x" * 1000
        data = reply_publisher._prepare_reply_data(123, content)

        # Expected range ≈ 15800-38400ms with randomized formula.
        assert 15000 <= data['typing_duration_msecs'] <= 40000

    def test_typing_duration_max_cap(self, reply_publisher):
        """Test typing duration is capped at 60 seconds."""
        content = "x" * 5000  # Would easily exceed 60s without cap
        data = reply_publisher._prepare_reply_data(123, content)

        # Should be capped at 60000ms
        assert data['typing_duration_msecs'] <= 60000

    def test_composer_duration_longer_than_typing(self, reply_publisher):
        """Test composer duration is always longer than typing duration."""
        content = "Test content for duration calculation"
        data = reply_publisher._prepare_reply_data(123, content)

        typing = data['typing_duration_msecs']
        composer = data['composer_open_duration_msecs']

        assert composer > typing
        # composer = typing + randint(1500, 3500)
        assert 1500 <= (composer - typing) <= 3500
        
    def test_required_fields_present(self, reply_publisher):
        """Test all required fields from serializedFieldsForCreate are present."""
        data = reply_publisher._prepare_reply_data(123, "test content")
        
        required_fields = [
            'raw',
            'topic_id',
            'archetype',
            'typing_duration_msecs',
            'composer_open_duration_msecs',
            'image_sizes',
            'meta_data'
        ]
        
        for field in required_fields:
            assert field in data, f"Missing required field: {field}"
            
    def test_no_unnecessary_fields(self, reply_publisher):
        """Test that unnecessary fields from old version are removed."""
        data = reply_publisher._prepare_reply_data(123, "test content")
        
        # Fields that should NOT be present (from old implementation)
        unnecessary_fields = [
            'category',
            'composer_version',
            'draft_key',
            'unlist_topic',
            'is_warning',
            'whisper'
        ]
        
        for field in unnecessary_fields:
            assert field not in data, f"Unnecessary field should not be present: {field}"
            
    def test_image_sizes_empty_dict(self, reply_publisher):
        """Test image_sizes is an empty dict when no images."""
        data = reply_publisher._prepare_reply_data(123, "test content")
        
        assert 'image_sizes' in data
        assert isinstance(data['image_sizes'], dict)
        assert len(data['image_sizes']) == 0
        
    def test_meta_data_empty_dict(self, reply_publisher):
        """Test meta_data is an empty dict by default."""
        data = reply_publisher._prepare_reply_data(123, "test content")
        
        assert 'meta_data' in data
        assert isinstance(data['meta_data'], dict)
        assert len(data['meta_data']) == 0
        
    def test_reply_to_post_number_none_when_not_provided(self, reply_publisher):
        """Test reply_to_post_number is None when not replying to specific post."""
        data = reply_publisher._prepare_reply_data(123, "test content")
        
        assert data['reply_to_post_number'] is None
        
    def test_reply_to_post_number_set_when_provided(self, reply_publisher):
        """Test reply_to_post_number is set correctly when provided."""
        data = reply_publisher._prepare_reply_data(123, "test content", reply_to_post_number=456)
        
        assert data['reply_to_post_number'] == 456
        
    def test_nested_post_flag(self, reply_publisher):
        """Test nested_post flag is set correctly."""
        # Not set
        data1 = reply_publisher._prepare_reply_data(123, "test content")
        assert 'nested_post' not in data1
        
        # Set to True
        data2 = reply_publisher._prepare_reply_data(123, "test content", nested_post=True)
        assert data2['nested_post'] is True
        
        # Set to False
        data3 = reply_publisher._prepare_reply_data(123, "test content", nested_post=False)
        assert data3['nested_post'] is False
        
    def test_archetype_is_regular(self, reply_publisher):
        """Test archetype is set to 'regular' for normal posts."""
        data = reply_publisher._prepare_reply_data(123, "test content")
        
        assert data['archetype'] == 'regular'
        
    def test_content_is_stripped(self, reply_publisher):
        """Test content whitespace is stripped."""
        content_with_whitespace = "  \n  test content  \n  "
        data = reply_publisher._prepare_reply_data(123, content_with_whitespace)
        
        assert data['raw'] == "test content"


class TestRequestHeaders:
    """Test request header configuration."""
    
    @pytest.mark.asyncio
    async def test_headers_match_browser_behavior(self, reply_publisher, mock_api_client):
        """Test that request headers match browser behavior from reply.js."""
        reply_data = {
            'raw': 'test content',
            'topic_id': 123,
            'archetype': 'regular',
            'typing_duration_msecs': 2000,
            'composer_open_duration_msecs': 4000,
            'image_sizes': {},
            'meta_data': {},
        }
        
        # Mock the _make_request method to inspect headers
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'id': 789}
        mock_api_client._make_request = Mock(return_value=mock_response)
        
        result = await reply_publisher._make_publish_request(reply_data)
        
        # Verify _make_request was called
        assert mock_api_client._make_request.called
        
        # Get the headers that were used
        call_args = mock_api_client._make_request.call_args
        headers = call_args[1]['headers']
        
        # Verify critical headers
        assert headers['Content-Type'] == 'application/x-www-form-urlencoded; charset=UTF-8'
        assert headers['X-Requested-With'] == 'XMLHttpRequest'
        assert headers['X-CSRF-Token'] == 'test-csrf-token-from-meta-tag'
        assert 'application/json' in headers['Accept']
        assert headers['Discourse-Logged-In'] == 'true'
        assert headers['Discourse-Present'] == 'true'
        
    @pytest.mark.asyncio
    async def test_origin_and_referer_headers_set(self, reply_publisher, mock_api_client):
        """Test that Origin and Referer headers are set for CSRF validation."""
        reply_data = {
            'raw': 'test content',
            'topic_id': 123,
            'archetype': 'regular',
            'typing_duration_msecs': 2000,
            'composer_open_duration_msecs': 4000,
            'image_sizes': {},
            'meta_data': {},
        }
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'id': 789}
        mock_api_client._make_request = Mock(return_value=mock_response)
        
        result = await reply_publisher._make_publish_request(reply_data)
        
        call_args = mock_api_client._make_request.call_args
        headers = call_args[1]['headers']
        
        # Verify Origin and Referer for CSRF validation
        assert headers['Origin'] == 'https://linux.do'
        assert headers['Referer'] == 'https://linux.do/t/123'


class TestCSRFTokenHandling:
    """Test CSRF token extraction and usage."""
    
    @pytest.mark.asyncio
    async def test_csrf_token_from_meta_tag(self, reply_publisher, mock_api_client):
        """Test CSRF token is obtained from <meta name='csrf-token'> tag."""
        # Clear existing token
        mock_api_client.csrf_token = None
        
        # Mock get_csrf_token to simulate extracting from meta tag
        mock_api_client.get_csrf_token.return_value = "new-csrf-token-from-meta"
        
        result = await reply_publisher._ensure_csrf_token()
        
        assert result is True
        assert mock_api_client.get_csrf_token.called
        
    @pytest.mark.asyncio
    async def test_csrf_token_prefer_topic_page(self, reply_publisher, mock_api_client):
        """Test CSRF token is preferably extracted from topic page."""
        mock_api_client.csrf_token = None
        topic_id = 123
        
        # Mock get_csrf_token to track which URL was used
        def mock_get_token(url=None):
            if url and f'/t/{topic_id}' in url:
                return "token-from-topic-page"
            return "token-from-homepage"
        
        mock_api_client.get_csrf_token.side_effect = mock_get_token
        
        result = await reply_publisher._ensure_csrf_token(prefer_topic_id=topic_id)
        
        assert result is True
        # Should have tried to get token from topic page first
        assert mock_api_client.get_csrf_token.called


class TestValidationImprovements:
    """Test validation improvements."""
    
    def test_validate_reply_data_valid(self, reply_publisher):
        """Test validation with valid data."""
        # Should not raise any exception
        reply_publisher._validate_reply_data(123, "This is a valid forum reply.")
        
    def test_validate_reply_data_invalid_topic_id(self, reply_publisher):
        """Test validation with invalid topic ID."""
        with pytest.raises(ValidationError, match="Invalid topic_id"):
            reply_publisher._validate_reply_data(0, "Valid content")
        
        with pytest.raises(ValidationError, match="Invalid topic_id"):
            reply_publisher._validate_reply_data(-1, "Valid content")
            
    def test_validate_reply_data_empty_content(self, reply_publisher):
        """Test validation with empty content."""
        with pytest.raises(ValidationError, match="Reply content cannot be empty"):
            reply_publisher._validate_reply_data(123, "")
        
        with pytest.raises(ValidationError, match="Reply content cannot be empty"):
            reply_publisher._validate_reply_data(123, None)
            
    def test_validate_reply_data_whitespace_only(self, reply_publisher):
        """Test validation with whitespace-only content."""
        with pytest.raises(ValidationError, match="Reply content cannot be empty"):
            reply_publisher._validate_reply_data(123, "   \n\t  ")

    def test_validate_reply_data_too_short(self, reply_publisher):
        """Test validation enforces forum minimum reply length."""
        with patch('linuxdo.reply_publisher_optimized.cfg') as mock_cfg:
            mock_cfg.ai_reply_min_reply_length = 20
            mock_cfg.ai_reply_max_reply_length = 200

            with pytest.raises(ValidationError, match="Reply content too short"):
                reply_publisher._validate_reply_data(123, "感谢分享！")


class TestPublishWorkflow:
    """Test the complete publish workflow."""

    @pytest.mark.asyncio
    async def test_authentication_requires_cf_clearance_for_write(self, reply_publisher, mock_api_client):
        """Test optimized publisher requires cf_clearance-capable auth for writes."""
        result = await reply_publisher._ensure_authentication()

        assert result is True
        mock_api_client.check_login_status.assert_called_once_with(require_cf_clearance=True)
    
    @pytest.mark.asyncio
    async def test_successful_publish(self, reply_publisher, mock_api_client):
        """Test successful reply publishing."""
        # Mock successful response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'id': 789, 'topic_id': 123}
        mock_api_client._make_request = Mock(return_value=mock_response)
        
        result = await reply_publisher.publish_reply(123, "Test reply content here.")
        
        assert result.success is True
        assert result.post_id == 789
        assert result.error_message is None
        
    @pytest.mark.asyncio
    async def test_publish_with_authentication_failure(self, reply_publisher, mock_api_client):
        """Test publish fails when user is not authenticated."""
        mock_api_client.check_login_status.return_value = False
        
        result = await reply_publisher.publish_reply(123, "Test reply content here.")
        
        assert result.success is False
        assert "Authentication failed" in result.error_message
        
    @pytest.mark.asyncio
    async def test_publish_with_csrf_token_failure(self, reply_publisher, mock_api_client):
        """Test publish fails when CSRF token cannot be obtained."""
        mock_api_client.csrf_token = None
        mock_api_client.get_csrf_token.return_value = None
        
        result = await reply_publisher.publish_reply(123, "Test reply content here.")
        
        assert result.success is False
        assert "CSRF token" in result.error_message
        
    @pytest.mark.asyncio
    async def test_publish_with_validation_error(self, reply_publisher, mock_api_client):
        """Test publish fails with validation error for invalid data."""
        # Invalid topic ID
        result = await reply_publisher.publish_reply(0, "Test reply content here.")
        
        assert result.success is False
        assert "Invalid topic_id" in result.error_message


class TestErrorHandling:
    """Test error handling and retry logic."""
    
    @pytest.mark.asyncio
    async def test_retry_on_403_error(self, reply_publisher, mock_api_client):
        """Test that 403 errors trigger CSRF token refresh and retry."""
        # Clear existing CSRF token to force refresh
        mock_api_client.csrf_token = None
        
        # First attempt returns 403, second succeeds
        mock_response_403 = Mock()
        mock_response_403.status_code = 403
        mock_response_403.text = "CSRF verification failed"
        
        mock_response_200 = Mock()
        mock_response_200.status_code = 200
        mock_response_200.json.return_value = {'id': 789}
        
        mock_api_client._make_request = Mock(side_effect=[mock_response_403, mock_response_200])
        mock_api_client.get_csrf_token.return_value = "refreshed-csrf-token"
        
        reply_data = {
            'raw': 'test content',
            'topic_id': 123,
            'archetype': 'regular',
            'typing_duration_msecs': 2000,
            'composer_open_duration_msecs': 4000,
            'image_sizes': {},
            'meta_data': {},
        }
        
        # Should retry and succeed
        result = await reply_publisher._publish_with_retry(reply_data)
        
        # Should succeed on second attempt
        assert result.success is True
        assert result.post_id == 789
        
        # CSRF token refresh should have been called (token was None, so get_csrf_token must be called)
        assert mock_api_client.get_csrf_token.called
        
    @pytest.mark.asyncio
    async def test_rate_limit_handling(self, reply_publisher, mock_api_client):
        """Test rate limit error handling."""
        mock_response = Mock()
        mock_response.status_code = 429
        mock_response.headers = {'Retry-After': '60'}
        mock_response.text = "Rate limited"
        mock_api_client._make_request = Mock(return_value=mock_response)
        
        reply_data = {
            'raw': 'test content',
            'topic_id': 123,
            'archetype': 'regular',
            'typing_duration_msecs': 2000,
            'composer_open_duration_msecs': 4000,
            'image_sizes': {},
            'meta_data': {},
        }
        
        result = await reply_publisher._make_publish_request(reply_data)
        
        assert result.success is False
        assert result.retry_after == 60


class TestTypingDurationRealism:
    """Test that typing duration calculations are realistic."""
    
    def test_typing_speed_is_realistic(self, reply_publisher):
        """Test that calculated typing speed falls within human range."""
        # Randomized cadence: 15-28 ms/char + 800-1500 ms base + 1.0-1.3x
        # edit factor. For 100 chars that maps to effective speeds roughly
        # 18-44 chars/sec once the composer-warmup + edit tail bake in —
        # slower than raw typing but consistent with humans who pause and
        # revise. The 30-70 cap in the old assertion was for the fixed
        # formula (20 ms/char, no edit tail) and doesn't apply anymore.

        content_100_chars = "x" * 100
        data = reply_publisher._prepare_reply_data(123, content_100_chars)

        typing_duration = data['typing_duration_msecs']
        chars_per_second = (100 / (typing_duration / 1000))

        assert 15 <= chars_per_second <= 70
        
    def test_short_messages_have_minimum_duration(self, reply_publisher):
        """Test that even short messages have realistic minimum duration."""
        short_content = "Hi"
        data = reply_publisher._prepare_reply_data(123, short_content)
        
        # Even 2 characters should take at least 1 second (base delay)
        assert data['typing_duration_msecs'] >= 1000
        
    def test_long_messages_respect_maximum_duration(self, reply_publisher):
        """Test that very long messages are capped at reasonable maximum."""
        long_content = "x" * 10000  # Extremely long
        data = reply_publisher._prepare_reply_data(123, long_content)

        # Should be capped at 60 seconds
        assert data['typing_duration_msecs'] <= 60000

    def test_typing_duration_is_randomized_across_calls(self, reply_publisher):
        """Same content across many calls must produce a wide distribution.

        A deterministic formula hands Discourse a bot signal for free: every
        reply of the same length reports the same typingTime. After the CF-6
        change we pull per_char_ms, base_ms, and edit_factor from independent
        uniform distributions on each call, so 100 runs at a fixed length
        should land on many distinct values.
        """
        content = "x" * 100
        durations = [
            reply_publisher._prepare_reply_data(123, content)['typing_duration_msecs']
            for _ in range(100)
        ]
        # Well over half should be distinct — random.uniform draws floats
        # that int() rounds to integer ms, so collisions are possible but rare.
        assert len(set(durations)) > 50
        # All values respect the [1000, 60000] contract
        assert all(1000 <= d <= 60000 for d in durations)

    def test_composer_duration_is_randomized_across_calls(self, reply_publisher):
        """Composer tail (thinking/reviewing window) must also jitter."""
        content = "y" * 50
        gaps = [
            (lambda d: d['composer_open_duration_msecs'] - d['typing_duration_msecs'])(
                reply_publisher._prepare_reply_data(123, content)
            )
            for _ in range(50)
        ]
        assert len(set(gaps)) > 20
        assert all(1500 <= g <= 3500 for g in gaps)

    def test_retry_tunables_sourced_from_config(self, reply_publisher):
        """CF-8: max_retries / base_backoff / max_backoff come from cfg so
        the hardcoded 30s cap is gone and operators can tune via env."""
        from linuxdo.config import cfg as live_cfg
        assert reply_publisher.max_retries == live_cfg.reply_retry_max_attempts
        assert reply_publisher.base_backoff == live_cfg.reply_retry_base_backoff_seconds
        assert reply_publisher.max_backoff == live_cfg.reply_retry_max_backoff_seconds


class TestBackwardCompatibility:
    """Test backward compatibility with old ReplyPublisher."""
    
    def test_optimized_version_has_same_interface(self, reply_publisher):
        """Test that optimized version has same public interface."""
        # Should have all the same public methods
        assert hasattr(reply_publisher, 'publish_reply')
        assert hasattr(reply_publisher, 'close')
        
        # publish_reply should have same signature
        import inspect
        sig = inspect.signature(reply_publisher.publish_reply)
        params = list(sig.parameters.keys())
        
        assert 'topic_id' in params
        assert 'content' in params
        assert 'reply_to_post_number' in params
        assert 'nested_post' in params


class TestDocumentation:
    """Test that optimizations are well-documented."""
    
    def test_prepare_reply_data_has_documentation(self, reply_publisher):
        """Test that _prepare_reply_data method has detailed documentation."""
        docstring = reply_publisher._prepare_reply_data.__doc__
        
        assert docstring is not None
        assert 'OPTIMIZED' in docstring or 'reply.js' in docstring
        assert 'serializedFieldsForCreate' in docstring


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
