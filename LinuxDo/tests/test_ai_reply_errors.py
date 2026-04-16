"""
Tests for AI reply error handling and logging functionality.
"""

import pytest
import time
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

from linuxdo.ai_reply_errors import (
    AIReplyError, AIReplyErrorType, ErrorContext, ErrorStats, ErrorTracker,
    ContentFetchError, ReplyGenerationError, ReplyPublishError,
    ValidationError, ConfigurationError,
    handle_ai_reply_error, log_skip_reason, log_ai_reply_stats,
    get_error_recovery_strategy, error_tracker
)


class TestAIReplyError:
    """Test the base AIReplyError class."""
    
    def test_basic_error_creation(self):
        """Test creating a basic AI reply error."""
        error = AIReplyError(
            message="Test error",
            error_type=AIReplyErrorType.REPLY_GENERATION_FAILED
        )
        
        assert error.message == "Test error"
        assert error.error_type == AIReplyErrorType.REPLY_GENERATION_FAILED
        assert error.recoverable is True
        assert error.retry_after is None
        assert error.original_error is None
        assert isinstance(error.timestamp, datetime)
    
    def test_error_with_context(self):
        """Test creating error with context information."""
        context = ErrorContext(
            topic_id=123,
            operation="test_operation",
            component="test_component"
        )
        
        error = AIReplyError(
            message="Test error with context",
            error_type=AIReplyErrorType.CONTENT_FETCH_FAILED,
            context=context,
            recoverable=False,
            retry_after=60
        )
        
        assert error.context.topic_id == 123
        assert error.context.operation == "test_operation"
        assert error.context.component == "test_component"
        assert error.recoverable is False
        assert error.retry_after == 60
    
    def test_error_to_dict(self):
        """Test converting error to dictionary."""
        context = ErrorContext(topic_id=123, operation="test")
        error = AIReplyError(
            message="Test error",
            error_type=AIReplyErrorType.REPLY_GENERATION_FAILED,
            context=context,
            recoverable=True,
            retry_after=30
        )
        
        error_dict = error.to_dict()
        
        assert error_dict['error_type'] == 'reply_generation_failed'
        assert error_dict['message'] == 'Test error'
        assert error_dict['recoverable'] is True
        assert error_dict['retry_after'] == 30
        assert 'timestamp' in error_dict
        assert error_dict['context']['topic_id'] == 123
    
    def test_error_string_representation(self):
        """Test string representation of error."""
        context = ErrorContext(topic_id=123, operation="test_op")
        error = AIReplyError(
            message="Test error",
            error_type=AIReplyErrorType.REPLY_GENERATION_FAILED,
            context=context
        )
        
        error_str = str(error)
        assert "reply_generation_failed" in error_str
        assert "Test error" in error_str
        assert "topic_id: 123" in error_str
        assert "operation: test_op" in error_str


class TestSpecificErrors:
    """Test specific error types."""
    
    def test_content_fetch_error(self):
        """Test ContentFetchError creation and classification."""
        # Test basic content fetch error
        error = ContentFetchError("Failed to fetch", topic_id=123)
        assert error.error_type == AIReplyErrorType.CONTENT_FETCH_FAILED
        assert error.recoverable is True
        
        # Test 401 unauthorized
        error = ContentFetchError("Unauthorized", topic_id=123, status_code=401)
        assert error.error_type == AIReplyErrorType.CONTENT_FETCH_UNAUTHORIZED
        assert error.recoverable is False
        
        # Test 404 not found
        error = ContentFetchError("Not found", topic_id=123, status_code=404)
        assert error.error_type == AIReplyErrorType.CONTENT_FETCH_NOT_FOUND
        assert error.recoverable is False
        
        # Test timeout
        error = ContentFetchError("Request timeout", topic_id=123)
        assert error.error_type == AIReplyErrorType.CONTENT_FETCH_TIMEOUT
    
    def test_reply_generation_error(self):
        """Test ReplyGenerationError creation and classification."""
        # Test basic generation error
        error = ReplyGenerationError("Generation failed", topic_id=123)
        assert error.error_type == AIReplyErrorType.REPLY_GENERATION_FAILED
        assert error.recoverable is True
        
        # Test quota exceeded
        error = ReplyGenerationError(
            "Quota exceeded", 
            topic_id=123, 
            quota_exceeded=True
        )
        assert error.error_type == AIReplyErrorType.REPLY_GENERATION_QUOTA_EXCEEDED
        assert error.recoverable is False
        
        # Test content filtered
        error = ReplyGenerationError(
            "Content filtered", 
            topic_id=123, 
            content_filtered=True
        )
        assert error.error_type == AIReplyErrorType.REPLY_GENERATION_CONTENT_FILTERED
        assert error.recoverable is False
    
    def test_reply_publish_error(self):
        """Test ReplyPublishError creation and classification."""
        # Test basic publish error
        error = ReplyPublishError("Publish failed", topic_id=123)
        assert error.error_type == AIReplyErrorType.REPLY_PUBLISH_FAILED
        assert error.recoverable is True
        
        # Test rate limited
        error = ReplyPublishError(
            "Rate limited", 
            topic_id=123, 
            status_code=429,
            retry_after=300
        )
        assert error.error_type == AIReplyErrorType.REPLY_PUBLISH_RATE_LIMITED
        assert error.recoverable is True
        assert error.retry_after == 300
        
        # Test validation failed
        error = ReplyPublishError("Validation failed", topic_id=123, status_code=422)
        assert error.error_type == AIReplyErrorType.REPLY_PUBLISH_VALIDATION_FAILED
        assert error.recoverable is False
    
    def test_validation_error(self):
        """Test ValidationError creation."""
        error = ValidationError(
            "Invalid field", 
            field_name="content", 
            field_value="test"
        )
        assert error.error_type == AIReplyErrorType.VALIDATION_FAILED
        assert error.recoverable is False
        assert error.context.additional_data['field_name'] == 'content'
    
    def test_configuration_error(self):
        """Test ConfigurationError creation."""
        error = ConfigurationError(
            "Missing API key", 
            config_key="GOOGLE_API_KEY"
        )
        assert error.error_type == AIReplyErrorType.CONFIG_INVALID
        assert error.recoverable is False
        assert error.context.additional_data['config_key'] == 'GOOGLE_API_KEY'


class TestErrorTracker:
    """Test the ErrorTracker class."""
    
    def setup_method(self):
        """Set up test environment."""
        self.tracker = ErrorTracker()
    
    def test_record_error(self):
        """Test recording errors."""
        error = AIReplyError(
            "Test error",
            AIReplyErrorType.REPLY_GENERATION_FAILED
        )
        
        self.tracker.record_error(error)
        
        assert self.tracker.stats.total_errors == 1
        assert self.tracker.stats.recoverable_errors == 1
        assert self.tracker.stats.non_recoverable_errors == 0
        assert len(self.tracker.recent_errors) == 1
        assert self.tracker.stats.last_error_time == error.timestamp
    
    def test_error_categorization(self):
        """Test error categorization by type and component."""
        error1 = AIReplyError(
            "Error 1",
            AIReplyErrorType.REPLY_GENERATION_FAILED,
            context=ErrorContext(component="ai_reply_generator")
        )
        error2 = AIReplyError(
            "Error 2",
            AIReplyErrorType.CONTENT_FETCH_FAILED,
            context=ErrorContext(component="api_scraper"),
            recoverable=False
        )
        
        self.tracker.record_error(error1)
        self.tracker.record_error(error2)
        
        assert self.tracker.stats.total_errors == 2
        assert self.tracker.stats.recoverable_errors == 1
        assert self.tracker.stats.non_recoverable_errors == 1
        
        assert self.tracker.stats.errors_by_type['reply_generation_failed'] == 1
        assert self.tracker.stats.errors_by_type['content_fetch_failed'] == 1
        
        assert self.tracker.stats.errors_by_component['ai_reply_generator'] == 1
        assert self.tracker.stats.errors_by_component['api_scraper'] == 1
    
    def test_error_rate_calculation(self):
        """Test error rate calculation."""
        # No errors initially
        assert self.tracker.get_error_rate(60) == 0.0
        
        # Add some errors
        for i in range(5):
            error = AIReplyError(f"Error {i}", AIReplyErrorType.REPLY_GENERATION_FAILED)
            self.tracker.record_error(error)
        
        # Should have 5 errors in the last 60 minutes
        rate = self.tracker.get_error_rate(60)
        assert rate == 5.0 / 60  # 5 errors per 60 minutes
    
    def test_circuit_breaker_logic(self):
        """Test circuit breaker logic."""
        # Should not trigger with few errors
        assert not self.tracker.should_circuit_break(10, 30)
        
        # Add many errors
        for i in range(15):
            error = AIReplyError(f"Error {i}", AIReplyErrorType.REPLY_GENERATION_FAILED)
            self.tracker.record_error(error)
        
        # Should trigger circuit breaker
        assert self.tracker.should_circuit_break(10, 30)
    
    def test_stats_summary(self):
        """Test getting stats summary."""
        error = AIReplyError(
            "Test error",
            AIReplyErrorType.REPLY_GENERATION_FAILED,
            context=ErrorContext(component="test_component")
        )
        self.tracker.record_error(error)
        
        summary = self.tracker.get_stats_summary()
        
        assert summary['total_errors'] == 1
        assert summary['recoverable_errors'] == 1
        assert summary['non_recoverable_errors'] == 0
        assert 'error_rate_per_hour' in summary
        assert 'errors_by_type' in summary
        assert 'errors_by_component' in summary
        assert 'last_error_time' in summary


class TestErrorHandling:
    """Test error handling utilities."""
    
    def test_handle_ai_reply_error(self):
        """Test generic error handling."""
        original_error = ValueError("Test error")
        
        ai_error = handle_ai_reply_error(
            original_error,
            "test_operation",
            topic_id=123,
            component="test_component"
        )
        
        assert isinstance(ai_error, AIReplyError)
        assert ai_error.original_error == original_error
        assert ai_error.context.topic_id == 123
        assert ai_error.context.operation == "test_operation"
        assert ai_error.context.component == "test_component"
    
    def test_handle_timeout_error(self):
        """Test handling timeout errors."""
        timeout_error = Exception("Connection timeout occurred")
        
        ai_error = handle_ai_reply_error(timeout_error, "test_operation")
        
        assert ai_error.error_type == AIReplyErrorType.TIMEOUT_ERROR
        assert ai_error.recoverable is True
    
    def test_handle_network_error(self):
        """Test handling network errors."""
        network_error = Exception("Network connection failed")
        
        ai_error = handle_ai_reply_error(network_error, "test_operation")
        
        assert ai_error.error_type == AIReplyErrorType.NETWORK_ERROR
        assert ai_error.recoverable is True
    
    @patch('linuxdo.ai_reply_errors.log')
    def test_log_skip_reason(self, mock_log):
        """Test logging skip reasons."""
        log_skip_reason(
            "Test skip reason",
            topic_id=123,
            post_id=456,
            additional_data={'key': 'value'}
        )
        
        mock_log.info.assert_called_once()
        call_args = mock_log.info.call_args
        assert "Skipping AI reply: Test skip reason" in call_args[0][0]
        assert call_args[1]['topic_id'] == 123
        assert call_args[1]['post_id'] == 456
        assert call_args[1]['key'] == 'value'
    
    @patch('linuxdo.ai_reply_errors.log')
    def test_log_ai_reply_stats(self, mock_log):
        """Test logging AI reply statistics."""
        log_ai_reply_stats(
            processed_posts=10,
            successful_replies=7,
            skipped_posts=2,
            failed_posts=1,
            duration=30.5,
            additional_stats={'custom_stat': 'value'}
        )
        
        mock_log.info.assert_called_once()
        call_args = mock_log.info.call_args
        assert "AI reply processing completed" in call_args[0][0]
        assert call_args[1]['processed_posts'] == 10
        assert call_args[1]['successful_replies'] == 7
        assert call_args[1]['success_rate_percent'] == 70.0
        assert call_args[1]['duration_seconds'] == 30.5
        assert call_args[1]['custom_stat'] == 'value'


class TestErrorRecoveryStrategy:
    """Test error recovery strategy logic."""
    
    def test_recoverable_error_strategy(self):
        """Test strategy for recoverable errors."""
        error = AIReplyError(
            "Recoverable error",
            AIReplyErrorType.NETWORK_ERROR,
            recoverable=True
        )
        
        strategy = get_error_recovery_strategy(error)
        
        assert strategy['should_retry'] is True
        assert strategy['retry_delay'] == 30  # Network errors get 30s delay
        assert strategy['max_retries'] == 5   # Network errors get more retries
        assert strategy['escalate'] is False
        assert strategy['circuit_break'] is False
    
    def test_non_recoverable_error_strategy(self):
        """Test strategy for non-recoverable errors."""
        error = ReplyGenerationError(
            "Quota exceeded",
            quota_exceeded=True,
            recoverable=False
        )
        
        strategy = get_error_recovery_strategy(error)
        
        assert strategy['should_retry'] is False
        assert strategy['escalate'] is True
        assert strategy['circuit_break'] is False
    
    def test_rate_limit_error_strategy(self):
        """Test strategy for rate limit errors."""
        error = ReplyPublishError(
            "Rate limited",
            status_code=429,
            retry_after=300
        )
        
        strategy = get_error_recovery_strategy(error)
        
        assert strategy['should_retry'] is True
        assert strategy['retry_delay'] == 300  # Use the retry_after value
        assert strategy['max_retries'] == 1    # Only retry once for rate limits
    
    def test_circuit_breaker_strategy(self):
        """Test strategy when circuit breaker should trigger."""
        # Add many errors to trigger circuit breaker
        for i in range(15):
            error = AIReplyError(f"Error {i}", AIReplyErrorType.REPLY_GENERATION_FAILED)
            error_tracker.record_error(error)
        
        error = AIReplyError(
            "Another error",
            AIReplyErrorType.REPLY_GENERATION_FAILED
        )
        
        strategy = get_error_recovery_strategy(error)
        
        assert strategy['circuit_break'] is True
        assert strategy['should_retry'] is False


class TestErrorContext:
    """Test ErrorContext functionality."""
    
    def test_error_context_creation(self):
        """Test creating error context."""
        context = ErrorContext(
            topic_id=123,
            post_id=456,
            operation="test_operation",
            component="test_component",
            user_id=789,
            attempt_number=2,
            additional_data={'key': 'value'}
        )
        
        assert context.topic_id == 123
        assert context.post_id == 456
        assert context.operation == "test_operation"
        assert context.component == "test_component"
        assert context.user_id == 789
        assert context.attempt_number == 2
        assert context.additional_data == {'key': 'value'}
    
    def test_error_context_to_dict(self):
        """Test converting context to dictionary."""
        context = ErrorContext(
            topic_id=123,
            operation="test_operation",
            additional_data={'key': 'value'}
        )
        
        context_dict = context.to_dict()
        
        assert context_dict['topic_id'] == 123
        assert context_dict['operation'] == "test_operation"
        assert context_dict['additional_data'] == {'key': 'value'}
        # None values should not be included
        assert 'post_id' not in context_dict
        assert 'component' not in context_dict


if __name__ == "__main__":
    pytest.main([__file__])