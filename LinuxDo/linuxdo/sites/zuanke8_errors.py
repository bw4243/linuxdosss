"""
Zuanke8 Error Handling and Exception Classes

This module defines custom exception classes and error handling utilities
for the Zuanke8 monitoring functionality, providing structured error information
and recovery mechanisms.
"""

import logging
import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Dict, Any, List
from datetime import datetime

try:
    from ..structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class Zuanke8ErrorType(Enum):
    """Enumeration of Zuanke8 error types for categorization."""
    
    # Network and connection errors
    NETWORK_ERROR = "network_error"
    TIMEOUT_ERROR = "timeout_error"
    CONNECTION_FAILED = "connection_failed"
    
    # Login and authentication errors
    LOGIN_FAILED = "login_failed"
    LOGIN_EXPIRED = "login_expired"
    COOKIE_INVALID = "cookie_invalid"
    COOKIE_EXPIRED = "cookie_expired"
    AUTHENTICATION_REQUIRED = "authentication_required"
    
    # Content parsing errors
    PARSE_ERROR = "parse_error"
    SELECTOR_NOT_FOUND = "selector_not_found"
    INVALID_HTML_STRUCTURE = "invalid_html_structure"
    POST_ID_EXTRACTION_FAILED = "post_id_extraction_failed"
    
    # Site access errors
    SITE_UNAVAILABLE = "site_unavailable"
    FORUM_NOT_FOUND = "forum_not_found"
    ACCESS_DENIED = "access_denied"
    RATE_LIMITED = "rate_limited"
    
    # Configuration errors
    CONFIG_INVALID = "config_invalid"
    MISSING_REQUIRED_CONFIG = "missing_required_config"
    INVALID_URL_FORMAT = "invalid_url_format"
    
    # Data processing errors
    DATABASE_ERROR = "database_error"
    DUPLICATE_POST = "duplicate_post"
    INVALID_POST_DATA = "invalid_post_data"
    
    # AI analysis errors
    AI_ANALYSIS_FAILED = "ai_analysis_failed"
    AI_SERVICE_UNAVAILABLE = "ai_service_unavailable"
    
    # Notification errors
    NOTIFICATION_FAILED = "notification_failed"
    WEBHOOK_ERROR = "webhook_error"


@dataclass
class Zuanke8ErrorContext:
    """Context information for Zuanke8 error reporting and debugging."""
    
    post_id: Optional[str] = None
    forum_id: Optional[str] = None
    url: Optional[str] = None
    operation: Optional[str] = None
    component: Optional[str] = None
    attempt_number: Optional[int] = None
    forum_name: Optional[str] = None
    post_title: Optional[str] = None
    additional_data: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging."""
        return {
            k: v for k, v in {
                'post_id': self.post_id,
                'forum_id': self.forum_id,
                'url': self.url,
                'operation': self.operation,
                'component': self.component,
                'attempt_number': self.attempt_number,
                'forum_name': self.forum_name,
                'post_title': self.post_title[:100] if self.post_title else None,
                'additional_data': self.additional_data
            }.items() if v is not None
        }


class Zuanke8Error(Exception):
    """Base exception class for Zuanke8 related errors."""
    
    def __init__(
        self,
        message: str,
        error_type: Zuanke8ErrorType,
        context: Optional[Zuanke8ErrorContext] = None,
        recoverable: bool = True,
        retry_after: Optional[int] = None,
        original_error: Optional[Exception] = None
    ):
        """
        Initialize Zuanke8 error.
        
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
        self.context = context or Zuanke8ErrorContext()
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
        if self.context.post_id:
            context_str += f" (post_id: {self.context.post_id})"
        if self.context.forum_id:
            context_str += f" (forum_id: {self.context.forum_id})"
        if self.context.operation:
            context_str += f" (operation: {self.context.operation})"
        
        return f"Zuanke8 {self.error_type.value}: {self.message}{context_str}"


class Zuanke8LoginError(Zuanke8Error):
    """Error occurred during login or authentication."""
    
    def __init__(
        self,
        message: str,
        cookie_expired: bool = False,
        authentication_required: bool = False,
        original_error: Optional[Exception] = None
    ):
        error_type = Zuanke8ErrorType.LOGIN_FAILED
        
        if cookie_expired:
            error_type = Zuanke8ErrorType.COOKIE_EXPIRED
        elif authentication_required:
            error_type = Zuanke8ErrorType.AUTHENTICATION_REQUIRED
        
        context = Zuanke8ErrorContext(
            operation="login_validation",
            component="zuanke8_cookie_manager",
            additional_data={
                'cookie_expired': cookie_expired,
                'authentication_required': authentication_required
            }
        )
        
        super().__init__(
            message=message,
            error_type=error_type,
            context=context,
            recoverable=not authentication_required,
            original_error=original_error
        )


class Zuanke8ParseError(Zuanke8Error):
    """Error occurred during page parsing."""
    
    def __init__(
        self,
        message: str,
        post_id: Optional[str] = None,
        url: Optional[str] = None,
        selector: Optional[str] = None,
        original_error: Optional[Exception] = None
    ):
        error_type = Zuanke8ErrorType.PARSE_ERROR
        
        if selector and "not found" in message.lower():
            error_type = Zuanke8ErrorType.SELECTOR_NOT_FOUND
        elif "post id" in message.lower():
            error_type = Zuanke8ErrorType.POST_ID_EXTRACTION_FAILED
        elif "html" in message.lower() or "structure" in message.lower():
            error_type = Zuanke8ErrorType.INVALID_HTML_STRUCTURE
        
        context = Zuanke8ErrorContext(
            post_id=post_id,
            url=url,
            operation="content_parsing",
            component="zuanke8_site",
            additional_data={'selector': selector} if selector else None
        )
        
        super().__init__(
            message=message,
            error_type=error_type,
            context=context,
            recoverable=True,
            original_error=original_error
        )


class Zuanke8NetworkError(Zuanke8Error):
    """Error occurred during network operations."""
    
    def __init__(
        self,
        message: str,
        url: Optional[str] = None,
        status_code: Optional[int] = None,
        timeout: bool = False,
        original_error: Optional[Exception] = None
    ):
        error_type = Zuanke8ErrorType.NETWORK_ERROR
        
        if timeout or "timeout" in message.lower():
            error_type = Zuanke8ErrorType.TIMEOUT_ERROR
        elif status_code == 403:
            error_type = Zuanke8ErrorType.ACCESS_DENIED
        elif status_code == 404:
            error_type = Zuanke8ErrorType.FORUM_NOT_FOUND
        elif status_code == 429:
            error_type = Zuanke8ErrorType.RATE_LIMITED
        elif status_code and status_code >= 500:
            error_type = Zuanke8ErrorType.SITE_UNAVAILABLE
        
        context = Zuanke8ErrorContext(
            url=url,
            operation="network_request",
            component="zuanke8_site",
            additional_data={'status_code': status_code} if status_code else None
        )
        
        # Set retry delay based on error type
        retry_after = None
        if error_type == Zuanke8ErrorType.RATE_LIMITED:
            retry_after = 300  # 5 minutes for rate limiting
        elif error_type == Zuanke8ErrorType.TIMEOUT_ERROR:
            retry_after = 60   # 1 minute for timeout
        
        super().__init__(
            message=message,
            error_type=error_type,
            context=context,
            recoverable=error_type not in [Zuanke8ErrorType.ACCESS_DENIED],
            retry_after=retry_after,
            original_error=original_error
        )


class Zuanke8ConfigError(Zuanke8Error):
    """Error occurred due to invalid configuration."""
    
    def __init__(
        self,
        message: str,
        config_key: Optional[str] = None,
        config_value: Optional[Any] = None,
        original_error: Optional[Exception] = None
    ):
        error_type = Zuanke8ErrorType.CONFIG_INVALID
        
        if "missing" in message.lower() or "required" in message.lower():
            error_type = Zuanke8ErrorType.MISSING_REQUIRED_CONFIG
        elif "url" in message.lower() and "format" in message.lower():
            error_type = Zuanke8ErrorType.INVALID_URL_FORMAT
        
        context = Zuanke8ErrorContext(
            operation="configuration",
            component="zuanke8_site",
            additional_data={
                'config_key': config_key,
                'config_value': str(config_value) if config_value is not None else None
            }
        )
        
        super().__init__(
            message=message,
            error_type=error_type,
            context=context,
            recoverable=False,
            original_error=original_error
        )


@dataclass
class Zuanke8Stats:
    """Statistics for Zuanke8 monitoring operations."""
    
    # Monitoring statistics
    total_runs: int = 0
    successful_runs: int = 0
    failed_runs: int = 0
    
    # Post processing statistics
    posts_fetched: int = 0
    posts_parsed: int = 0
    posts_analyzed: int = 0
    posts_notified: int = 0
    posts_skipped: int = 0
    
    # Error statistics
    total_errors: int = 0
    errors_by_type: Dict[str, int] = None
    errors_by_component: Dict[str, int] = None
    recoverable_errors: int = 0
    non_recoverable_errors: int = 0
    
    # Performance statistics
    average_run_duration: float = 0.0
    last_run_duration: float = 0.0
    posts_per_minute: float = 0.0
    
    # Timing information
    last_successful_run: Optional[datetime] = None
    last_error_time: Optional[datetime] = None
    
    def __post_init__(self):
        if self.errors_by_type is None:
            self.errors_by_type = {}
        if self.errors_by_component is None:
            self.errors_by_component = {}


class Zuanke8ErrorTracker:
    """Tracks and manages Zuanke8 errors for monitoring and recovery."""
    
    def __init__(self):
        self.stats = Zuanke8Stats()
        self.recent_errors: List[Zuanke8Error] = []
        self.max_recent_errors = 100
        self.run_start_time: Optional[float] = None
    
    def start_monitoring_run(self) -> None:
        """Mark the start of a monitoring run."""
        self.run_start_time = time.time()
        self.stats.total_runs += 1
        
        log.info("Starting Zuanke8 monitoring run", 
                run_number=self.stats.total_runs,
                component="zuanke8_monitor")
    
    def end_monitoring_run(self, success: bool, posts_processed: int = 0) -> None:
        """Mark the end of a monitoring run."""
        if self.run_start_time is None:
            return
        
        duration = time.time() - self.run_start_time
        self.stats.last_run_duration = duration
        
        if success:
            self.stats.successful_runs += 1
            self.stats.last_successful_run = datetime.now()
        else:
            self.stats.failed_runs += 1
        
        # Update performance metrics
        if duration > 0:
            self.stats.posts_per_minute = (posts_processed / duration) * 60
        
        # Update average duration
        if self.stats.total_runs > 0:
            self.stats.average_run_duration = (
                (self.stats.average_run_duration * (self.stats.total_runs - 1) + duration) 
                / self.stats.total_runs
            )
        
        log.info("Completed Zuanke8 monitoring run",
                success=success,
                duration_seconds=round(duration, 2),
                posts_processed=posts_processed,
                posts_per_minute=round(self.stats.posts_per_minute, 2),
                component="zuanke8_monitor")
        
        self.run_start_time = None
    
    def record_error(self, error: Zuanke8Error) -> None:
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
    
    def record_posts_fetched(self, count: int) -> None:
        """Record number of posts fetched."""
        self.stats.posts_fetched += count
        log.debug(f"Posts fetched: {count}, total: {self.stats.posts_fetched}",
                 component="zuanke8_monitor")
    
    def record_posts_parsed(self, count: int) -> None:
        """Record number of posts successfully parsed."""
        self.stats.posts_parsed += count
        log.debug(f"Posts parsed: {count}, total: {self.stats.posts_parsed}",
                 component="zuanke8_monitor")
    
    def record_posts_analyzed(self, count: int) -> None:
        """Record number of posts analyzed by AI."""
        self.stats.posts_analyzed += count
        log.debug(f"Posts analyzed: {count}, total: {self.stats.posts_analyzed}",
                 component="zuanke8_monitor")
    
    def record_posts_notified(self, count: int) -> None:
        """Record number of posts that triggered notifications."""
        self.stats.posts_notified += count
        log.debug(f"Posts notified: {count}, total: {self.stats.posts_notified}",
                 component="zuanke8_monitor")
    
    def record_posts_skipped(self, count: int) -> None:
        """Record number of posts skipped (duplicates, etc.)."""
        self.stats.posts_skipped += count
        log.debug(f"Posts skipped: {count}, total: {self.stats.posts_skipped}",
                 component="zuanke8_monitor")
    
    def _log_error(self, error: Zuanke8Error) -> None:
        """Log error with structured information."""
        log_data = error.to_dict()
        
        if error.recoverable:
            log.warning(f"Recoverable Zuanke8 error: {error.message}", **log_data)
        else:
            log.error(f"Non-recoverable Zuanke8 error: {error.message}", **log_data)
    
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
        """Get comprehensive summary of monitoring statistics."""
        success_rate = (
            (self.stats.successful_runs / self.stats.total_runs * 100) 
            if self.stats.total_runs > 0 else 0
        )
        
        return {
            # Run statistics
            'total_runs': self.stats.total_runs,
            'successful_runs': self.stats.successful_runs,
            'failed_runs': self.stats.failed_runs,
            'success_rate_percent': round(success_rate, 2),
            
            # Post processing statistics
            'posts_fetched': self.stats.posts_fetched,
            'posts_parsed': self.stats.posts_parsed,
            'posts_analyzed': self.stats.posts_analyzed,
            'posts_notified': self.stats.posts_notified,
            'posts_skipped': self.stats.posts_skipped,
            
            # Error statistics
            'total_errors': self.stats.total_errors,
            'recoverable_errors': self.stats.recoverable_errors,
            'non_recoverable_errors': self.stats.non_recoverable_errors,
            'error_rate_per_hour': self.get_error_rate(60),
            'errors_by_type': dict(self.stats.errors_by_type),
            'errors_by_component': dict(self.stats.errors_by_component),
            
            # Performance statistics
            'average_run_duration_seconds': round(self.stats.average_run_duration, 2),
            'last_run_duration_seconds': round(self.stats.last_run_duration, 2),
            'posts_per_minute': round(self.stats.posts_per_minute, 2),
            
            # Timing information
            'last_successful_run': (
                self.stats.last_successful_run.isoformat()
                if self.stats.last_successful_run else None
            ),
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
    
    def log_monitoring_summary(self) -> None:
        """Log a comprehensive monitoring summary."""
        summary = self.get_stats_summary()
        
        log.info("Zuanke8 monitoring statistics summary",
                **summary,
                component="zuanke8_monitor")


# Global error tracker instance
zuanke8_error_tracker = Zuanke8ErrorTracker()


def handle_zuanke8_error(
    error: Exception,
    operation: str,
    post_id: Optional[str] = None,
    url: Optional[str] = None,
    component: Optional[str] = None,
    recoverable: bool = True
) -> Zuanke8Error:
    """
    Handle and convert generic exceptions to Zuanke8 errors.
    
    Args:
        error: The original exception
        operation: The operation that failed
        post_id: Post ID if applicable
        url: URL if applicable
        component: Component name where error occurred
        recoverable: Whether the error is recoverable
        
    Returns:
        Converted Zuanke8Error
    """
    # Convert known exception types
    if isinstance(error, Zuanke8Error):
        zuanke8_error = error
    elif "timeout" in str(error).lower():
        zuanke8_error = Zuanke8NetworkError(
            message=str(error),
            url=url,
            timeout=True,
            original_error=error
        )
    elif "network" in str(error).lower() or "connection" in str(error).lower():
        zuanke8_error = Zuanke8NetworkError(
            message=str(error),
            url=url,
            original_error=error
        )
    elif "login" in str(error).lower() or "auth" in str(error).lower():
        zuanke8_error = Zuanke8LoginError(
            message=str(error),
            original_error=error
        )
    elif "parse" in str(error).lower() or "selector" in str(error).lower():
        zuanke8_error = Zuanke8ParseError(
            message=str(error),
            post_id=post_id,
            url=url,
            original_error=error
        )
    else:
        # Generic error
        zuanke8_error = Zuanke8Error(
            message=str(error),
            error_type=Zuanke8ErrorType.NETWORK_ERROR,  # Default type
            context=Zuanke8ErrorContext(
                post_id=post_id,
                url=url,
                operation=operation,
                component=component
            ),
            recoverable=recoverable,
            original_error=error
        )
    
    # Record the error
    zuanke8_error_tracker.record_error(zuanke8_error)
    
    return zuanke8_error


def log_zuanke8_operation(
    operation: str,
    success: bool,
    duration: Optional[float] = None,
    post_id: Optional[str] = None,
    forum_id: Optional[str] = None,
    additional_data: Optional[Dict[str, Any]] = None
) -> None:
    """
    Log Zuanke8 operation results.
    
    Args:
        operation: Operation name
        success: Whether operation was successful
        duration: Operation duration in seconds
        post_id: Post ID if applicable
        forum_id: Forum ID if applicable
        additional_data: Additional context data
    """
    log_data = {
        'operation': operation,
        'success': success,
        'post_id': post_id,
        'forum_id': forum_id,
        'component': 'zuanke8_site'
    }
    
    if duration is not None:
        log_data['duration_seconds'] = round(duration, 3)
    
    if additional_data:
        log_data.update(additional_data)
    
    if success:
        log.info(f"Zuanke8 operation completed: {operation}", **log_data)
    else:
        log.warning(f"Zuanke8 operation failed: {operation}", **log_data)


def get_zuanke8_recovery_strategy(error: Zuanke8Error) -> Dict[str, Any]:
    """
    Get recovery strategy for a specific Zuanke8 error.
    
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
        'circuit_break': False,
        'skip_operation': False
    }
    
    # Adjust strategy based on error type
    if error.error_type in [
        Zuanke8ErrorType.AUTHENTICATION_REQUIRED,
        Zuanke8ErrorType.ACCESS_DENIED,
        Zuanke8ErrorType.CONFIG_INVALID
    ]:
        strategy.update({
            'should_retry': False,
            'escalate': True
        })
    
    elif error.error_type == Zuanke8ErrorType.RATE_LIMITED:
        strategy.update({
            'retry_delay': error.retry_after or 300,  # 5 minutes default
            'max_retries': 1
        })
    
    elif error.error_type in [
        Zuanke8ErrorType.NETWORK_ERROR,
        Zuanke8ErrorType.TIMEOUT_ERROR,
        Zuanke8ErrorType.CONNECTION_FAILED
    ]:
        strategy.update({
            'retry_delay': 30,
            'max_retries': 5
        })
    
    elif error.error_type in [
        Zuanke8ErrorType.PARSE_ERROR,
        Zuanke8ErrorType.SELECTOR_NOT_FOUND
    ]:
        strategy.update({
            'should_retry': True,
            'retry_delay': 10,
            'max_retries': 2,
            'skip_operation': True  # Skip this specific post/operation
        })
    
    elif error.error_type in [
        Zuanke8ErrorType.COOKIE_EXPIRED,
        Zuanke8ErrorType.LOGIN_EXPIRED
    ]:
        strategy.update({
            'should_retry': False,
            'escalate': True,
            'skip_operation': False
        })
    
    # Check if circuit breaker should be triggered
    if zuanke8_error_tracker.should_circuit_break():
        strategy['circuit_break'] = True
        strategy['should_retry'] = False
    
    return strategy