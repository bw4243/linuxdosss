"""Metrics collection and monitoring utilities."""

import time
import logging
from dataclasses import dataclass
from typing import Dict, Optional, List
from threading import Lock
from contextlib import contextmanager


log = logging.getLogger(__name__)


@dataclass
class PerformanceMetrics:
    """Performance metrics container."""
    scrape_duration: float = 0.0
    scrape_items_count: int = 0
    analysis_duration: float = 0.0
    analysis_success_rate: float = 0.0
    notification_duration: float = 0.0
    notification_success_rate: float = 0.0
    total_processing_time: float = 0.0
    db_operations_count: int = 0
    error_count: int = 0
    matched_posts_count: int = 0
    filtered_posts_count: int = 0
    
    # Cookie management metrics
    cookie_refresh_attempts: int = 0
    cookie_refresh_successes: int = 0
    cookie_refresh_success_rate: float = 0.0
    last_cookie_refresh_timestamp: Optional[float] = None
    last_cookie_source: Optional[str] = None  # browser_cookie3, sqlite, cdp
    
    # AI model metrics
    ai_model_call_count: int = 0
    ai_model_call_total_duration: float = 0.0
    ai_model_call_avg_latency: float = 0.0
    ai_model_429_count: int = 0
    ai_model_fallback_count: int = 0
    active_ai_model: Optional[str] = None


@dataclass
class SystemHealth:
    """System health status."""
    database_healthy: bool = True
    api_healthy: bool = True
    webhook_healthy: bool = True
    last_successful_run: Optional[float] = None
    consecutive_failures: int = 0
    memory_usage_mb: float = 0.0
    disk_usage_mb: float = 0.0


class MetricsCollector:
    """Centralized metrics collection."""

    def __init__(self):
        self._metrics = PerformanceMetrics()
        self._health = SystemHealth()
        self._lock = Lock()
        self._operation_times: Dict[str, List[float]] = {}
        self._success_counts: Dict[str, int] = {'analysis': 0, 'notification': 0, 'ai_reply': 0}
        self._total_counts: Dict[str, int] = {'analysis': 0, 'notification': 0, 'ai_reply': 0}

    @contextmanager
    def time_operation(self, operation_name: str):
        """Context manager to time operations."""
        start_time = time.time()
        try:
            yield
            success = True
        except Exception:
            success = False
            raise
        finally:
            duration = time.time() - start_time
            self._record_operation(operation_name, duration, success)

    def _record_operation(self, operation_name: str, duration: float, success: bool):
        """Record operation metrics."""
        with self._lock:
            if operation_name not in self._operation_times:
                self._operation_times[operation_name] = []

            self._operation_times[operation_name].append(duration)

            # Keep only last 100 measurements for moving averages
            if len(self._operation_times[operation_name]) > 100:
                self._operation_times[operation_name] = self._operation_times[operation_name][-100:]

            # Update metrics based on operation type
            if operation_name == 'scraping':
                self._metrics.scrape_duration = duration
            elif operation_name == 'analysis':
                self._metrics.analysis_duration = duration
                self._total_counts['analysis'] += 1
                if success:
                    self._success_counts['analysis'] += 1
                self._update_success_rate('analysis')
            elif operation_name == 'notification':
                self._metrics.notification_duration = duration
                self._total_counts['notification'] += 1
                if success:
                    self._success_counts['notification'] += 1
                self._update_success_rate('notification')
            elif operation_name == 'ai_reply':
                # AI reply duration is tracked but doesn't update main metrics
                # since it's an optional feature
                self._total_counts['ai_reply'] += 1
                if success:
                    self._success_counts['ai_reply'] += 1

    def _update_success_rate(self, operation: str):
        """Update success rate for an operation."""
        if self._total_counts[operation] > 0:
            rate = self._success_counts[operation] / self._total_counts[operation]
            if operation == 'analysis':
                self._metrics.analysis_success_rate = rate
            elif operation == 'notification':
                self._metrics.notification_success_rate = rate

    def record_scrape_results(self, items_count: int):
        """Record scraping results."""
        with self._lock:
            self._metrics.scrape_items_count = items_count

    def record_processing_results(self, matched: int, filtered: int, errors: int):
        """Record processing results."""
        with self._lock:
            self._metrics.matched_posts_count = matched
            self._metrics.filtered_posts_count = filtered
            self._metrics.error_count = errors

    def record_db_operation(self):
        """Record database operation."""
        with self._lock:
            self._metrics.db_operations_count += 1

    def record_ai_reply_results(self, replies_published: int):
        """Record AI reply processing results."""
        with self._lock:
            # Store AI reply count in a custom attribute if needed
            if not hasattr(self._metrics, 'ai_replies_published'):
                self._metrics.ai_replies_published = 0
            self._metrics.ai_replies_published = replies_published
    
    def record_cookie_refresh(self, success: bool, source: Optional[str] = None):
        """Record cookie refresh attempt and result.
        
        Args:
            success: Whether the refresh was successful
            source: Source of cookies (browser_cookie3, sqlite, cdp)
        """
        with self._lock:
            self._metrics.cookie_refresh_attempts += 1
            if success:
                self._metrics.cookie_refresh_successes += 1
                self._metrics.last_cookie_refresh_timestamp = time.time()
                if source:
                    self._metrics.last_cookie_source = source
            
            # Calculate success rate
            if self._metrics.cookie_refresh_attempts > 0:
                self._metrics.cookie_refresh_success_rate = (
                    self._metrics.cookie_refresh_successes / self._metrics.cookie_refresh_attempts
                )
    
    def record_ai_model_call(self, duration: float, model_name: Optional[str] = None, 
                            rate_limited: bool = False, fallback_used: bool = False):
        """Record AI model API call metrics.
        
        Args:
            duration: Duration of the call in seconds
            model_name: Name of the model used
            rate_limited: Whether the call was rate limited (429)
            fallback_used: Whether a fallback model was used
        """
        with self._lock:
            self._metrics.ai_model_call_count += 1
            self._metrics.ai_model_call_total_duration += duration
            
            # Calculate average latency
            self._metrics.ai_model_call_avg_latency = (
                self._metrics.ai_model_call_total_duration / self._metrics.ai_model_call_count
            )
            
            if rate_limited:
                self._metrics.ai_model_429_count += 1
            
            if fallback_used:
                self._metrics.ai_model_fallback_count += 1
            
            if model_name:
                self._metrics.active_ai_model = model_name

    def update_health_status(self, component: str, healthy: bool):
        """Update health status for a component."""
        with self._lock:
            if component == 'database':
                self._health.database_healthy = healthy
            elif component == 'api':
                self._health.api_healthy = healthy
            elif component == 'webhook':
                self._health.webhook_healthy = healthy
            elif component == 'ai_reply':
                # AI reply health status can be tracked but doesn't affect overall health
                # since it's an optional feature
                pass

    def record_successful_run(self):
        """Record a successful run."""
        with self._lock:
            self._health.last_successful_run = time.time()
            self._health.consecutive_failures = 0

    def record_failed_run(self):
        """Record a failed run."""
        with self._lock:
            self._health.consecutive_failures += 1

    def update_system_resources(self):
        """Update system resource usage."""
        try:
            import psutil
            process = psutil.Process()
            memory_info = process.memory_info()

            with self._lock:
                self._health.memory_usage_mb = memory_info.rss / 1024 / 1024

                # Get disk usage for data directory
                import os
                from .config import cfg
                if os.path.exists(os.path.dirname(cfg.db_path)):
                    disk_usage = psutil.disk_usage(os.path.dirname(cfg.db_path))
                    self._health.disk_usage_mb = disk_usage.used / 1024 / 1024

        except ImportError:
            log.debug("psutil not available, skipping system resource monitoring")
        except Exception as e:
            log.warning(f"Failed to update system resources: {e}")

    def get_metrics(self) -> PerformanceMetrics:
        """Get current performance metrics."""
        with self._lock:
            # Calculate total processing time as sum of main operations
            self._metrics.total_processing_time = (
                self._metrics.scrape_duration +
                self._metrics.analysis_duration +
                self._metrics.notification_duration
            )
            return self._metrics

    def get_health(self) -> SystemHealth:
        """Get current health status."""
        with self._lock:
            return self._health

    def get_average_duration(self, operation_name: str) -> float:
        """Get average duration for an operation."""
        with self._lock:
            times = self._operation_times.get(operation_name, [])
            return sum(times) / len(times) if times else 0.0

    def reset_metrics(self):
        """Reset all metrics (useful for testing)."""
        with self._lock:
            self._metrics = PerformanceMetrics()
            self._health = SystemHealth()
            self._operation_times.clear()
            self._success_counts = {'analysis': 0, 'notification': 0, 'ai_reply': 0}
            self._total_counts = {'analysis': 0, 'notification': 0, 'ai_reply': 0}

    def log_metrics_summary(self):
        """Log a summary of current metrics."""
        metrics = self.get_metrics()
        health = self.get_health()

        log.info(
            "Metrics Summary",
            extra={
                "scrape_duration": f"{metrics.scrape_duration:.2f}s",
                "scrape_items": metrics.scrape_items_count,
                "analysis_duration": f"{metrics.analysis_duration:.2f}s",
                "analysis_success_rate": f"{metrics.analysis_success_rate:.2%}",
                "notification_duration": f"{metrics.notification_duration:.2f}s",
                "notification_success_rate": f"{metrics.notification_success_rate:.2%}",
                "total_time": f"{metrics.total_processing_time:.2f}s",
                "db_operations": metrics.db_operations_count,
                "matched_posts": metrics.matched_posts_count,
                "filtered_posts": metrics.filtered_posts_count,
                "errors": metrics.error_count,
                "memory_mb": f"{health.memory_usage_mb:.1f}",
                "consecutive_failures": health.consecutive_failures
            }
        )


# Global metrics collector instance
_metrics_collector: Optional[MetricsCollector] = None


def get_metrics_collector() -> MetricsCollector:
    """Get or create the global metrics collector."""
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector


def health_check() -> Dict[str, any]:
    """Perform comprehensive health check."""
    collector = get_metrics_collector()
    health = collector.get_health()
    metrics = collector.get_metrics()

    # Overall health calculation
    component_health = [
        health.database_healthy,
        health.api_healthy,
        health.webhook_healthy
    ]
    overall_healthy = all(component_health)

    # Check for concerning patterns
    warnings = []
    if health.consecutive_failures > 3:
        warnings.append(f"High failure rate: {health.consecutive_failures} consecutive failures")

    if health.memory_usage_mb > 500:  # 500MB threshold
        warnings.append(f"High memory usage: {health.memory_usage_mb:.1f}MB")

    if metrics.analysis_success_rate < 0.8 and metrics.analysis_success_rate > 0:
        warnings.append(f"Low analysis success rate: {metrics.analysis_success_rate:.1%}")

    if metrics.notification_success_rate < 0.9 and metrics.notification_success_rate > 0:
        warnings.append(f"Low notification success rate: {metrics.notification_success_rate:.1%}")

    # Performance indicators
    performance_status = "good"
    if metrics.total_processing_time > 60:  # 1 minute threshold
        performance_status = "slow"
    elif metrics.total_processing_time > 30:  # 30 second threshold
        performance_status = "moderate"

    return {
        "healthy": overall_healthy,
        "status": "healthy" if overall_healthy and not warnings else "degraded",
        "components": {
            "database": health.database_healthy,
            "api": health.api_healthy,
            "webhook": health.webhook_healthy
        },
        "performance": {
            "status": performance_status,
            "total_time": metrics.total_processing_time,
            "memory_mb": health.memory_usage_mb
        },
        "statistics": {
            "matched_posts": metrics.matched_posts_count,
            "filtered_posts": metrics.filtered_posts_count,
            "errors": metrics.error_count,
            "consecutive_failures": health.consecutive_failures,
            "ai_replies_published": getattr(metrics, 'ai_replies_published', 0)
        },
        "warnings": warnings,
        "last_successful_run": health.last_successful_run,
        "timestamp": time.time()
    }
