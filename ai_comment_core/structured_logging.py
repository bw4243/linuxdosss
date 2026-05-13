"""Structured logging configuration with request tracing."""

import logging
import logging.config
import os
import sys
import uuid
from contextvars import ContextVar
from typing import Any, Dict, Optional

try:
    import structlog
    STRUCTLOG_AVAILABLE = True
except ImportError:
    STRUCTLOG_AVAILABLE = False


# Context variable for request/operation tracing
request_id_context: ContextVar[Optional[str]] = ContextVar('request_id', default=None)


def get_request_id() -> str:
    """Get or generate a request ID for tracing."""
    request_id = request_id_context.get()
    if request_id is None:
        request_id = str(uuid.uuid4())[:8]  # Short UUID for readability
        request_id_context.set(request_id)
    return request_id


def set_request_id(request_id: str) -> None:
    """Set request ID for current context."""
    request_id_context.set(request_id)


def clear_request_id() -> None:
    """Clear request ID from current context."""
    request_id_context.set(None)


class RequestIdProcessor:
    """Structlog processor to add request ID to log records."""

    def __call__(self, logger, method_name, event_dict):
        request_id = request_id_context.get()
        if request_id:
            event_dict['request_id'] = request_id
        return event_dict


class ComponentProcessor:
    """Add component information to log records."""

    def __call__(self, logger, method_name, event_dict):
        # Extract component from logger name
        logger_name = getattr(logger, 'name', '') or ''
        if logger_name.startswith('linuxdo.'):
            component = logger_name.split('.', 1)[1]
            event_dict['component'] = component
        return event_dict


class LoggerNameProcessor:
    """Safely add logger name if available (compatible with WriteLogger/stdlib)."""

    def __call__(self, logger, method_name, event_dict):
        name = getattr(logger, 'name', None)
        if name:
            event_dict['logger'] = name
        return event_dict


class KeywordSafeStdlibLogger:
    """Small stdlib fallback that accepts structlog-style keyword fields.

    Many modules call ``log.info("event", topic_id=..., component=...)``.
    The standard ``logging.Logger`` rejects unknown keyword arguments, which
    makes optional ``structlog`` absence a runtime hazard.  This adapter keeps
    those call sites working by rendering unknown kwargs as compact key/value
    suffixes while preserving stdlib kwargs such as ``exc_info``.
    """

    _STDLIB_KWARGS = {"exc_info", "stack_info", "stacklevel", "extra"}

    def __init__(self, logger: logging.Logger):
        self._logger = logger

    def _render(self, event: Any, fields: Dict[str, Any]) -> str:
        message = str(event)
        if not fields:
            return message
        suffix = " ".join(f"{key}={value!r}" for key, value in fields.items())
        return f"{message} {suffix}"

    def _log(self, level: int, event: Any, *args: Any, **kwargs: Any) -> None:
        if not self._logger.isEnabledFor(level):
            return
        stdlib_kwargs = {
            key: value for key, value in kwargs.items() if key in self._STDLIB_KWARGS
        }
        fields = {
            key: value for key, value in kwargs.items() if key not in self._STDLIB_KWARGS
        }
        self._logger.log(level, self._render(event, fields), *args, **stdlib_kwargs)

    def debug(self, event: Any, *args: Any, **kwargs: Any) -> None:
        self._log(logging.DEBUG, event, *args, **kwargs)

    def info(self, event: Any, *args: Any, **kwargs: Any) -> None:
        self._log(logging.INFO, event, *args, **kwargs)

    def warning(self, event: Any, *args: Any, **kwargs: Any) -> None:
        self._log(logging.WARNING, event, *args, **kwargs)

    def warn(self, event: Any, *args: Any, **kwargs: Any) -> None:
        self.warning(event, *args, **kwargs)

    def error(self, event: Any, *args: Any, **kwargs: Any) -> None:
        self._log(logging.ERROR, event, *args, **kwargs)

    def exception(self, event: Any, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("exc_info", True)
        self._log(logging.ERROR, event, *args, **kwargs)

    def critical(self, event: Any, *args: Any, **kwargs: Any) -> None:
        self._log(logging.CRITICAL, event, *args, **kwargs)

    def bind(self, **_: Any) -> "KeywordSafeStdlibLogger":
        return self


def setup_structured_logging() -> None:
    """Setup structured logging with JSON output and console fallback."""
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    if STRUCTLOG_AVAILABLE:
        # Build processors list with compatibility fallbacks across structlog versions
        processors = [
            # Add request ID and component info
            RequestIdProcessor(),
            ComponentProcessor(),
            LoggerNameProcessor(),
            # Standard processors
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
        ]

        processors.extend([
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
        ])

        # Exception info processor differs by version
        exc_info_proc = getattr(structlog.dev, "set_exc_info", None)
        if exc_info_proc is None:
            exc_info_proc = getattr(structlog.processors, "format_exc_info", None)
        if exc_info_proc:
            processors.append(exc_info_proc)

        # Final renderer (JSON or console)
        processors.append(_get_output_processor())

        structlog.configure(
            processors=processors,
            wrapper_class=structlog.make_filtering_bound_logger(
                getattr(logging, log_level, logging.INFO)
            ),
            context_class=dict,
            logger_factory=structlog.WriteLoggerFactory(),
            cache_logger_on_first_use=True,
        )

        # Configure standard logging to work with structlog
        logging.basicConfig(
            format="%(message)s",
            level=getattr(logging, log_level, logging.INFO),
            stream=sys.stdout,
        )
    else:
        # Fallback to standard logging with enhanced format
        _setup_fallback_logging(log_level)


def _get_output_processor():
    """Get appropriate output processor based on environment."""
    if os.getenv("STRUCTURED_LOGS", "false").lower() in ("true", "1"):
        # JSON output for production/automation
        return structlog.processors.JSONRenderer()
    else:
        # Console output for development
        return structlog.dev.ConsoleRenderer(colors=True)


def _setup_fallback_logging(log_level: str) -> None:
    """Setup fallback logging when structlog is not available."""
    # Enhanced format with request ID support
    class RequestIdFormatter(logging.Formatter):
        def format(self, record):
            request_id = request_id_context.get()
            if request_id:
                record.request_id = request_id
            else:
                record.request_id = '-'

            # Add component from logger name
            if hasattr(record, 'name') and record.name.startswith('linuxdo.'):
                record.component = record.name.split('.', 1)[1]
            else:
                record.component = 'main'

            return super().format(record)

    formatter = RequestIdFormatter(
        '%(asctime)s | %(levelname)s | %(component)s | %(request_id)s | %(message)s'
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        handlers=[handler],
        format='%(message)s'  # Will be overridden by our formatter
    )


def get_logger(name: str) -> Any:
    """Get a logger instance (structlog or standard logging)."""
    if STRUCTLOG_AVAILABLE:
        return structlog.get_logger(name)
    else:
        return KeywordSafeStdlibLogger(logging.getLogger(name))


def log_operation_start(operation: str, **kwargs) -> str:
    """Log operation start and return request ID for tracing."""
    request_id = str(uuid.uuid4())[:8]
    set_request_id(request_id)

    logger = get_logger("linuxdo.operations")
    logger.info(f"Starting {operation}", operation=operation, **kwargs)
    return request_id


def log_operation_end(operation: str, success: bool = True, duration: Optional[float] = None, **kwargs) -> None:
    """Log operation completion."""
    logger = get_logger("linuxdo.operations")

    log_data = {
        "operation": operation,
        "success": success,
        **kwargs
    }

    if duration is not None:
        log_data["duration_seconds"] = round(duration, 3)

    if success:
        logger.info(f"Completed {operation}", **log_data)
    else:
        logger.error(f"Failed {operation}", **log_data)

    clear_request_id()


def log_metrics(metrics_data: Dict[str, Any]) -> None:
    """Log metrics data in structured format."""
    logger = get_logger("linuxdo.metrics")
    logger.info("Performance metrics", **metrics_data)


def log_health_check(health_data: Dict[str, Any]) -> None:
    """Log health check results."""
    logger = get_logger("linuxdo.health")

    if health_data.get('healthy', False):
        logger.info("Health check passed", **health_data)
    else:
        logger.warning("Health check failed", **health_data)


def log_database_operation(operation: str, affected_rows: int = 0, **kwargs) -> None:
    """Log database operations."""
    logger = get_logger("linuxdo.database")
    logger.debug(f"Database {operation}",
                operation=operation,
                affected_rows=affected_rows,
                **kwargs)


def log_api_call(service: str, endpoint: str, status_code: Optional[int] = None,
                duration: Optional[float] = None, **kwargs) -> None:
    """Log external API calls."""
    logger = get_logger("linuxdo.api")

    log_data = {
        "service": service,
        "endpoint": endpoint,
        **kwargs
    }

    if status_code is not None:
        log_data["status_code"] = status_code

    if duration is not None:
        log_data["duration_seconds"] = round(duration, 3)

    if status_code and 200 <= status_code < 400:
        logger.info(f"API call to {service}", **log_data)
    else:
        logger.warning(f"API call to {service} failed", **log_data)


def log_scraping_result(url: str, items_found: int, duration: Optional[float] = None, **kwargs) -> None:
    """Log web scraping results."""
    logger = get_logger("linuxdo.scraper")

    log_data = {
        "url": url,
        "items_found": items_found,
        **kwargs
    }

    if duration is not None:
        log_data["duration_seconds"] = round(duration, 3)

    logger.info("Scraping completed", **log_data)


def log_source_fetch_result(source_key: str, method: str, items_count: int, 
                            skip_reason: Optional[str] = None, **kwargs) -> None:
    """
    Log results of fetching from a single monitoring source.
    
    Args:
        source_key: Source identifier (e.g., "latest", "tag:deals")
        method: Fetch method used ("json", "html", "failed")
        items_count: Number of items fetched
        skip_reason: Reason for skipping if applicable
        **kwargs: Additional context
    """
    logger = get_logger("linuxdo.multi_source")
    
    log_data = {
        "source": source_key,
        "fetch_method": method,
        "items_fetched": items_count,
        **kwargs
    }
    
    if skip_reason:
        log_data["skip_reason"] = skip_reason
    
    if items_count > 0:
        logger.info(f"Source fetch completed: {source_key}", **log_data)
    elif skip_reason:
        logger.info(f"Source skipped: {source_key}", **log_data)
    else:
        logger.warning(f"Source fetch failed: {source_key}", **log_data)


def log_aggregation_result(total_sources: int, total_fetched: int, 
                           deduplicated_count: int, final_count: int,
                           truncated_count: int = 0, **kwargs) -> None:
    """
    Log results of multi-source aggregation.
    
    Args:
        total_sources: Total number of sources processed
        total_fetched: Total items fetched before deduplication
        deduplicated_count: Items remaining after deduplication
        final_count: Final item count after truncation
        truncated_count: Number of items truncated
        **kwargs: Additional context (e.g., source_stats dict)
    """
    logger = get_logger("linuxdo.multi_source")
    
    duplicates_removed = total_fetched - deduplicated_count
    
    log_data = {
        "total_sources": total_sources,
        "total_fetched": total_fetched,
        "duplicates_removed": duplicates_removed,
        "after_deduplication": deduplicated_count,
        "truncated": truncated_count,
        "final_count": final_count,
        **kwargs
    }
    
    logger.info("Multi-source aggregation completed", **log_data)


def log_analysis_result(titles_count: int, relevant_count: int, duration: Optional[float] = None, **kwargs) -> None:
    """Log AI analysis results."""
    logger = get_logger("linuxdo.analyzer")

    log_data = {
        "titles_analyzed": titles_count,
        "relevant_found": relevant_count,
        "relevance_rate": round(relevant_count / titles_count, 3) if titles_count > 0 else 0,
        **kwargs
    }

    if duration is not None:
        log_data["duration_seconds"] = round(duration, 3)

    logger.info("Analysis completed", **log_data)


def log_notification_result(success: bool, recipient: str = "webhook", **kwargs) -> None:
    """Log notification results."""
    logger = get_logger("linuxdo.notifier")

    log_data = {
        "success": success,
        "recipient": recipient,
        **kwargs
    }

    if success:
        logger.info("Notification sent", **log_data)
    else:
        logger.error("Notification failed", **log_data)


# Context manager for operation tracing
class OperationContext:
    """Context manager for operation tracing with structured logging."""

    def __init__(self, operation: str, **kwargs):
        self.operation = operation
        self.kwargs = kwargs
        self.request_id = None
        self.start_time = None

    def __enter__(self):
        import time
        self.start_time = time.time()
        self.request_id = log_operation_start(self.operation, **self.kwargs)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        import time
        duration = time.time() - self.start_time if self.start_time else None
        success = exc_type is None

        end_kwargs = self.kwargs.copy()
        if exc_type:
            end_kwargs['error_type'] = exc_type.__name__
            end_kwargs['error_message'] = str(exc_val) if exc_val else ''

        log_operation_end(self.operation, success=success, duration=duration, **end_kwargs)
