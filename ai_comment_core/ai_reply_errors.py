"""
AI Reply Error Handling and Exception Classes

This module defines custom exception classes and error handling utilities
for the AI reply functionality, providing structured error information
and recovery mechanisms.
"""

import logging
import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Dict, Any, List
from datetime import datetime

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class AIReplyErrorType(Enum):
    """Enumeration of AI reply error types for categorization."""
    
    # Content fetching errors
    CONTENT_FETCH_FAILED = "content_fetch_failed"
    CONTENT_FETCH_TIMEOUT = "content_fetch_timeout"
    CONTENT_FETCH_UNAUTHORIZED = "content_fetch_unauthorized"
    CONTENT_FETCH_NOT_FOUND = "content_fetch_not_found"
    
    # Reply generation errors
    REPLY_GENERATION_FAILED = "reply_generation_failed"
    REPLY_GENERATION_TIMEOUT = "reply_generation_timeout"
    REPLY_GENERATION_QUOTA_EXCEEDED = "reply_generation_quota_exceeded"
    REPLY_GENERATION_CONTENT_FILTERED = "reply_generation_content_filtered"
    REPLY_GENERATION_INVALID_RESPONSE = "reply_generation_invalid_response"
    
    # Reply publishing errors
    REPLY_PUBLISH_FAILED = "reply_publish_failed"
    REPLY_PUBLISH_UNAUTHORIZED = "reply_publish_unauthorized"
    REPLY_PUBLISH_RATE_LIMITED = "reply_publish_rate_limited"
    REPLY_PUBLISH_VALIDATION_FAILED = "reply_publish_validation_failed"
    REPLY_PUBLISH_FORBIDDEN = "reply_publish_forbidden"
    
    # Configuration and validation errors
    CONFIG_INVALID = "config_invalid"
    VALIDATION_FAILED = "validation_failed"
    
    # Network and infrastructure errors
    NETWORK_ERROR = "network_error"
    TIMEOUT_ERROR = "timeout_error"
    
    # Business logic errors
    INSUFFICIENT_REPLIES = "insufficient_replies"
    CONTENT_NOT_LOTTERY_RELATED = "content_not_lottery_related"
    USER_BLOCKED = "user_blocked"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"


@dataclass
class ErrorContext:
    """Context information for error reporting and debugging."""
    
    topic_id: Optional[int] = None
    post_id: Optional[int] = None
    operation: Optional[str] = None
    component: Optional[str] = None
    user_id: Optional[int] = None
    attempt_number: Optional[int] = None
    additional_data: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging."""
        return {
            k: v for k, v in {
                'topic_id': self.topic_id,
                'post_id': self.post_id,
                'operation': self.operation,
                'component': self.component,
                'user_id': self.user_id,
                'attempt_number': self.attempt_number,
                'additional_data': self.additional_data
            }.items() if v is not None
        }


class AIReplyError(Exception):
    """Base exception class for AI reply related errors."""
    
    def __init__(
        self,
        message: str,
        error_type: AIReplyErrorType,
        context: Optional[ErrorContext] = None,
        recoverable: bool = True,
        retry_after: Optional[int] = None,
        original_error: Optional[Exception] = None
    ):
        """
        Initialize AI reply error.
        
        Args:
            message: Human-readable error message
            error_type: Type of error for categorization
            context: Additional context information
            recoverable: Whether this error can be recovered from
            retry_after: Seconds to wait before retry (if applicable)
            original_error: Original exception that caused this error
        """
        super().__init__(message)
        self.message = message
        self.error_type = error_type
        self.context = context or ErrorContext()
        self.recoverable = recoverable
        self.retry_after = retry_after
        self.original_error = original_error
        self.timestamp = datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert error to dictionary for logging and serialization."""
        return {
            'error_type': self.error_type.value,
            'message': self.message,
            'recoverable': self.recoverable,
            'retry_after': self.retry_after,
            'timestamp': self.timestamp.isoformat(),
            'context': self.context.to_dict(),
            'original_error': str(self.original_error) if self.original_error else None
        }
    
    def __str__(self) -> str:
        """String representation of the error."""
        context_str = ""
        if self.context.topic_id:
            context_str += f" (topic_id: {self.context.topic_id})"
        if self.context.operation:
            context_str += f" (operation: {self.context.operation})"
        
        return f"{self.error_type.value}: {self.message}{context_str}"


class ContentFetchError(AIReplyError):
    """Error occurred during topic content fetching."""
    
    def __init__(
        self,
        message: str,
        topic_id: Optional[int] = None,
        status_code: Optional[int] = None,
        recoverable: bool = True,
        original_error: Optional[Exception] = None
    ):
        error_type = AIReplyErrorType.CONTENT_FETCH_FAILED
        
        # Determine specific error type based on status code
        if status_code == 401:
            error_type = AIReplyErrorType.CONTENT_FETCH_UNAUTHORIZED
            recoverable = False
        elif status_code == 404:
            error_type = AIReplyErrorType.CONTENT_FETCH_NOT_FOUND
            recoverable = False
        elif status_code == 408 or "timeout" in message.lower():
            error_type = AIReplyErrorType.CONTENT_FETCH_TIMEOUT
        
        context = ErrorContext(
            topic_id=topic_id,
            operation="content_fetch",
            component="api_scraper",
            additional_data={'status_code': status_code} if status_code else None
        )
        
        super().__init__(
            message=message,
            error_type=error_type,
            context=context,
            recoverable=recoverable,
            original_error=original_error
        )


class ReplyGenerationError(AIReplyError):
    """Error occurred during AI reply generation."""
    
    def __init__(
        self,
        message: str,
        topic_id: Optional[int] = None,
        model_name: Optional[str] = None,
        quota_exceeded: bool = False,
        content_filtered: bool = False,
        recoverable: bool = True,
        original_error: Optional[Exception] = None
    ):
        error_type = AIReplyErrorType.REPLY_GENERATION_FAILED
        
        # Determine specific error type
        if quota_exceeded:
            error_type = AIReplyErrorType.REPLY_GENERATION_QUOTA_EXCEEDED
            recoverable = False
        elif content_filtered:
            error_type = AIReplyErrorType.REPLY_GENERATION_CONTENT_FILTERED
            recoverable = False
        elif "timeout" in message.lower():
            error_type = AIReplyErrorType.REPLY_GENERATION_TIMEOUT
        elif "invalid" in message.lower() or "malformed" in message.lower():
            error_type = AIReplyErrorType.REPLY_GENERATION_INVALID_RESPONSE
        
        context = ErrorContext(
            topic_id=topic_id,
            operation="reply_generation",
            component="ai_reply_generator",
            additional_data={
                'model_name': model_name,
                'quota_exceeded': quota_exceeded,
                'content_filtered': content_filtered
            }
        )
        
        super().__init__(
            message=message,
            error_type=error_type,
            context=context,
            recoverable=recoverable,
            original_error=original_error
        )


class ReplyPublishError(AIReplyError):
    """Error occurred during reply publishing."""
    
    def __init__(
        self,
        message: str,
        topic_id: Optional[int] = None,
        status_code: Optional[int] = None,
        retry_after: Optional[int] = None,
        recoverable: bool = True,
        original_error: Optional[Exception] = None
    ):
        error_type = AIReplyErrorType.REPLY_PUBLISH_FAILED
        
        # Determine specific error type based on status code
        if status_code == 401:
            error_type = AIReplyErrorType.REPLY_PUBLISH_UNAUTHORIZED
            recoverable = False
        elif status_code == 403:
            error_type = AIReplyErrorType.REPLY_PUBLISH_FORBIDDEN
            recoverable = False
        elif status_code == 422:
            error_type = AIReplyErrorType.REPLY_PUBLISH_VALIDATION_FAILED
            recoverable = False
        elif status_code == 429:
            error_type = AIReplyErrorType.REPLY_PUBLISH_RATE_LIMITED
            recoverable = True
        
        context = ErrorContext(
            topic_id=topic_id,
            operation="reply_publish",
            component="reply_publisher",
            additional_data={'status_code': status_code} if status_code else None
        )
        
        super().__init__(
            message=message,
            error_type=error_type,
            context=context,
            recoverable=recoverable,
            retry_after=retry_after,
            original_error=original_error
        )


class CloudflareChallengeError(ReplyPublishError):
    """Raised when Cloudflare presents a challenge that needs manual clearance.

    Lives here (not in reply_publisher_optimized) so api_scraper can raise it
    directly without pulling in the higher-level reply module and creating a
    circular import. reply_publisher_optimized re-exports it for back-compat.
    """
    pass


class ValidationError(AIReplyError):
    """Error occurred during data validation."""
    
    def __init__(
        self,
        message: str,
        field_name: Optional[str] = None,
        field_value: Optional[Any] = None,
        original_error: Optional[Exception] = None
    ):
        context = ErrorContext(
            operation="validation",
            additional_data={
                'field_name': field_name,
                'field_value': str(field_value) if field_value is not None else None
            }
        )
        
        super().__init__(
            message=message,
            error_type=AIReplyErrorType.VALIDATION_FAILED,
            context=context,
            recoverable=False,
            original_error=original_error
        )


class ConfigurationError(AIReplyError):
    """Error occurred due to invalid configuration."""
    
    def __init__(
        self,
        message: str,
        config_key: Optional[str] = None,
        config_value: Optional[Any] = None,
        original_error: Optional[Exception] = None
    ):
        context = ErrorContext(
            operation="configuration",
            additional_data={
                'config_key': config_key,
                'config_value': str(config_value) if config_value is not None else None
            }
        )
        
        super().__init__(
            message=message,
            error_type=AIReplyErrorType.CONFIG_INVALID,
            context=context,
            recoverable=False,
            original_error=original_error
        )


@dataclass
class ErrorStats:
    """Statistics for error tracking and monitoring."""
    
    total_errors: int = 0
    errors_by_type: Dict[str, int] = None
    errors_by_component: Dict[str, int] = None
    recoverable_errors: int = 0
    non_recoverable_errors: int = 0
    last_error_time: Optional[datetime] = None
    
    def __post_init__(self):
        if self.errors_by_type is None:
            self.errors_by_type = {}
        if self.errors_by_component is None:
            self.errors_by_component = {}


class ErrorTracker:
    """Tracks and manages AI reply errors for monitoring and recovery."""
    
    def __init__(self):
        self.stats = ErrorStats()
        self.recent_errors: List[AIReplyError] = []
        self.max_recent_errors = 100
    
    def record_error(self, error: AIReplyError) -> None:
        """
        Record an error for tracking and statistics.
        
        Args:
            error: The error to record
        """
        # Update statistics
        self.stats.total_errors += 1
        self.stats.last_error_time = error.timestamp
        
        error_type_key = error.error_type.value
        self.stats.errors_by_type[error_type_key] = (
            self.stats.errors_by_type.get(error_type_key, 0) + 1
        )
        
        if error.context.component:
            component_key = error.context.component
            self.stats.errors_by_component[component_key] = (
                self.stats.errors_by_component.get(component_key, 0) + 1
            )
        
        if error.recoverable:
            self.stats.recoverable_errors += 1
        else:
            self.stats.non_recoverable_errors += 1
        
        # Add to recent errors list
        self.recent_errors.append(error)
        if len(self.recent_errors) > self.max_recent_errors:
            self.recent_errors.pop(0)
        
        # Log the error
        self._log_error(error)
    
    def _log_error(self, error: AIReplyError) -> None:
        """Log error with structured information."""
        log_data = error.to_dict()
        
        if error.recoverable:
            log.warning(f"Recoverable AI reply error: {error.message}", **log_data)
        else:
            log.error(f"Non-recoverable AI reply error: {error.message}", **log_data)
    
    def get_error_rate(self, time_window_minutes: int = 60) -> float:
        """
        Calculate error rate within a time window.
        
        Args:
            time_window_minutes: Time window in minutes
            
        Returns:
            Error rate (errors per minute)
        """
        if not self.recent_errors:
            return 0.0
        
        cutoff_time = datetime.now().timestamp() - (time_window_minutes * 60)
        recent_count = sum(
            1 for error in self.recent_errors
            if error.timestamp.timestamp() > cutoff_time
        )
        
        return recent_count / time_window_minutes
    
    def get_stats_summary(self) -> Dict[str, Any]:
        """Get summary of error statistics."""
        return {
            'total_errors': self.stats.total_errors,
            'recoverable_errors': self.stats.recoverable_errors,
            'non_recoverable_errors': self.stats.non_recoverable_errors,
            'error_rate_per_hour': self.get_error_rate(60),
            'errors_by_type': dict(self.stats.errors_by_type),
            'errors_by_component': dict(self.stats.errors_by_component),
            'last_error_time': (
                self.stats.last_error_time.isoformat()
                if self.stats.last_error_time else None
            )
        }
    
    def should_circuit_break(self, error_threshold: int = 10, time_window_minutes: int = 30) -> bool:
        """
        Determine if circuit breaker should be triggered.
        
        Args:
            error_threshold: Maximum errors allowed in time window
            time_window_minutes: Time window for error counting
            
        Returns:
            True if circuit breaker should be triggered
        """
        error_rate = self.get_error_rate(time_window_minutes)
        return error_rate * time_window_minutes >= error_threshold


# Global error tracker instance
error_tracker = ErrorTracker()


def handle_ai_reply_error(
    error: Exception,
    operation: str,
    topic_id: Optional[int] = None,
    component: Optional[str] = None,
    recoverable: bool = True
) -> AIReplyError:
    """
    Handle and convert generic exceptions to AI reply errors.
    
    Args:
        error: The original exception
        operation: The operation that failed
        topic_id: Topic ID if applicable
        component: Component name where error occurred
        recoverable: Whether the error is recoverable
        
    Returns:
        Converted AIReplyError
    """
    # Convert known exception types
    if isinstance(error, AIReplyError):
        ai_error = error
    elif "timeout" in str(error).lower():
        ai_error = AIReplyError(
            message=str(error),
            error_type=AIReplyErrorType.TIMEOUT_ERROR,
            context=ErrorContext(
                topic_id=topic_id,
                operation=operation,
                component=component
            ),
            recoverable=recoverable,
            original_error=error
        )
    elif "network" in str(error).lower() or "connection" in str(error).lower():
        ai_error = AIReplyError(
            message=str(error),
            error_type=AIReplyErrorType.NETWORK_ERROR,
            context=ErrorContext(
                topic_id=topic_id,
                operation=operation,
                component=component
            ),
            recoverable=True,
            original_error=error
        )
    else:
        # Generic error
        ai_error = AIReplyError(
            message=str(error),
            error_type=AIReplyErrorType.REPLY_GENERATION_FAILED,  # Default type
            context=ErrorContext(
                topic_id=topic_id,
                operation=operation,
                component=component
            ),
            recoverable=recoverable,
            original_error=error
        )
    
    # Record the error
    error_tracker.record_error(ai_error)
    
    return ai_error


def log_skip_reason(
    reason: str,
    topic_id: Optional[int] = None,
    post_id: Optional[int] = None,
    additional_data: Optional[Dict[str, Any]] = None
) -> None:
    """
    Log reasons for skipping AI reply processing.
    
    Args:
        reason: Reason for skipping
        topic_id: Topic ID if applicable
        post_id: Post ID if applicable
        additional_data: Additional context data
    """
    log_data = {
        'skip_reason': reason,
        'topic_id': topic_id,
        'post_id': post_id,
        'component': 'ai_reply_manager'
    }
    
    if additional_data:
        log_data.update(additional_data)
    
    log.info(f"Skipping AI reply: {reason}", **log_data)


def log_ai_reply_stats(
    processed_posts: int,
    successful_replies: int,
    skipped_posts: int,
    failed_posts: int,
    duration: Optional[float] = None,
    additional_stats: Optional[Dict[str, Any]] = None
) -> None:
    """
    Log AI reply processing statistics.
    
    Args:
        processed_posts: Total posts processed
        successful_replies: Number of successful replies
        skipped_posts: Number of skipped posts
        failed_posts: Number of failed posts
        duration: Processing duration in seconds
        additional_stats: Additional statistics
    """
    success_rate = (successful_replies / processed_posts * 100) if processed_posts > 0 else 0
    
    log_data = {
        'processed_posts': processed_posts,
        'successful_replies': successful_replies,
        'skipped_posts': skipped_posts,
        'failed_posts': failed_posts,
        'success_rate_percent': round(success_rate, 2),
        'component': 'ai_reply_manager'
    }
    
    if duration is not None:
        log_data['duration_seconds'] = round(duration, 3)
        log_data['posts_per_second'] = round(processed_posts / duration, 3) if duration > 0 else 0
    
    if additional_stats:
        log_data.update(additional_stats)
    
    log.info("AI reply processing completed", **log_data)


def get_error_recovery_strategy(error: AIReplyError) -> Dict[str, Any]:
    """
    Get recovery strategy for a specific error.
    
    Args:
        error: The error to get recovery strategy for
        
    Returns:
        Dictionary containing recovery strategy information
    """
    strategy = {
        'should_retry': error.recoverable,
        'retry_delay': error.retry_after or 60,
        'max_retries': 3,
        'escalate': False,
        'circuit_break': False
    }
    
    # Adjust strategy based on error type
    if error.error_type in [
        AIReplyErrorType.REPLY_GENERATION_QUOTA_EXCEEDED,
        AIReplyErrorType.CONTENT_FETCH_UNAUTHORIZED,
        AIReplyErrorType.REPLY_PUBLISH_UNAUTHORIZED
    ]:
        strategy.update({
            'should_retry': False,
            'escalate': True
        })
    
    elif error.error_type == AIReplyErrorType.REPLY_PUBLISH_RATE_LIMITED:
        strategy.update({
            'retry_delay': error.retry_after or 300,  # 5 minutes default
            'max_retries': 1
        })
    
    elif error.error_type in [
        AIReplyErrorType.NETWORK_ERROR,
        AIReplyErrorType.TIMEOUT_ERROR
    ]:
        strategy.update({
            'retry_delay': 30,
            'max_retries': 5
        })
    
    # Check if circuit breaker should be triggered
    if error_tracker.should_circuit_break():
        strategy['circuit_break'] = True
        strategy['should_retry'] = False
    
    return strategy