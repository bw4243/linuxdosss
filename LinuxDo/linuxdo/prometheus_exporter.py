"""Prometheus metrics exporter for LinuxDo monitor.

This module provides a Prometheus-compatible metrics endpoint for monitoring
the scraper's performance and health status.
"""

import logging
import time
import threading
from typing import Optional
from http.server import HTTPServer, BaseHTTPRequestHandler

try:
    from prometheus_client import (
        Counter, Gauge, Histogram, Summary,
        generate_latest, CollectorRegistry, CONTENT_TYPE_LATEST
    )
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    logging.warning("prometheus_client not installed, metrics endpoint disabled")


try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class PrometheusMetrics:
    """Prometheus metrics collector for LinuxDo monitor."""

    def __init__(self, registry: Optional['CollectorRegistry'] = None):
        if not PROMETHEUS_AVAILABLE:
            log.warning("Prometheus client not available, metrics will not be collected")
            self.enabled = False
            return

        self.enabled = True
        self.registry = registry or CollectorRegistry()

        # Scraping metrics
        self.scrape_requests_total = Counter(
            'linuxdo_scrape_requests_total',
            'Total number of scrape attempts',
            ['status'],  # success, failure
            registry=self.registry
        )

        self.scrape_posts_total = Counter(
            'linuxdo_scrape_posts_total',
            'Total number of posts scraped',
            ['site'],
            registry=self.registry
        )

        self.scrape_duration_seconds = Histogram(
            'linuxdo_scrape_duration_seconds',
            'Time spent scraping in seconds',
            ['site'],
            registry=self.registry
        )

        # Analysis metrics
        self.analysis_requests_total = Counter(
            'linuxdo_analysis_requests_total',
            'Total number of AI analysis requests',
            ['status'],  # success, failure
            registry=self.registry
        )

        self.analysis_duration_seconds = Histogram(
            'linuxdo_analysis_duration_seconds',
            'Time spent on AI analysis in seconds',
            buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
            registry=self.registry
        )

        self.analysis_relevance_score = Histogram(
            'linuxdo_analysis_relevance_score',
            'Distribution of relevance scores',
            buckets=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
            registry=self.registry
        )

        # Notification metrics
        self.notifications_sent_total = Counter(
            'linuxdo_notifications_sent_total',
            'Total number of notifications sent',
            ['channel', 'status'],  # webhook/wecom_app, success/failure
            registry=self.registry
        )

        self.notification_duration_seconds = Histogram(
            'linuxdo_notification_duration_seconds',
            'Time spent sending notifications in seconds',
            registry=self.registry
        )

        # Database metrics
        self.db_operations_total = Counter(
            'linuxdo_db_operations_total',
            'Total number of database operations',
            ['operation', 'status'],  # read/write/update, success/failure
            registry=self.registry
        )

        self.db_query_duration_seconds = Histogram(
            'linuxdo_db_query_duration_seconds',
            'Database query duration in seconds',
            ['operation'],
            registry=self.registry
        )

        self.db_posts_total = Gauge(
            'linuxdo_db_posts_total',
            'Total number of posts in database',
            ['site', 'status'],  # new/notified/filtered/error
            registry=self.registry
        )

        # AI Reply metrics
        self.ai_replies_total = Counter(
            'linuxdo_ai_replies_total',
            'Total number of AI replies',
            ['site', 'status'],  # replied/skipped/failed
            registry=self.registry
        )

        self.ai_reply_duration_seconds = Histogram(
            'linuxdo_ai_reply_duration_seconds',
            'Time spent generating and publishing AI replies',
            registry=self.registry
        )

        # System metrics
        self.last_run_timestamp = Gauge(
            'linuxdo_last_run_timestamp',
            'Timestamp of last successful run',
            registry=self.registry
        )

        self.consecutive_failures = Gauge(
            'linuxdo_consecutive_failures',
            'Number of consecutive failures',
            registry=self.registry
        )

        self.system_memory_bytes = Gauge(
            'linuxdo_system_memory_bytes',
            'System memory usage in bytes',
            ['type'],  # rss, vms
            registry=self.registry
        )

        self.run_duration_seconds = Summary(
            'linuxdo_run_duration_seconds',
            'Total duration of each monitoring cycle',
            registry=self.registry
        )

        # Health status
        self.health_status = Gauge(
            'linuxdo_health_status',
            'Overall health status (1=healthy, 0=unhealthy)',
            registry=self.registry
        )

        self.component_health = Gauge(
            'linuxdo_component_health',
            'Health status of individual components',
            ['component'],  # database, api, webhook, ai_reply
            registry=self.registry
        )

        # CF-7: surfaces age of the currently tracked cf_clearance cookie so
        # operators can tell when a Cloudflare-triggered outage is imminent
        # (age approaching TTL) vs. already-expired (age > TTL).
        self.cf_clearance_age_seconds = Gauge(
            'linuxdo_cf_clearance_age_seconds',
            'Age of the currently tracked cf_clearance cookie (seconds). '
            '-1 when unknown (no meta file / cookie rotated out of band).',
            registry=self.registry
        )

    def record_scrape_result(self, site: str, posts_count: int, duration: float, success: bool = True):
        """Record scraping operation result."""
        if not self.enabled:
            return

        status = 'success' if success else 'failure'
        self.scrape_requests_total.labels(status=status).inc()
        if success:
            self.scrape_posts_total.labels(site=site).inc(posts_count)
            self.scrape_duration_seconds.labels(site=site).observe(duration)

    def record_analysis_result(self, duration: float, score: Optional[float] = None, success: bool = True):
        """Record AI analysis result."""
        if not self.enabled:
            return

        status = 'success' if success else 'failure'
        self.analysis_requests_total.labels(status=status).inc()
        self.analysis_duration_seconds.observe(duration)

        if score is not None:
            self.analysis_relevance_score.observe(score)

    def record_notification(self, channel: str, duration: float, success: bool = True):
        """Record notification sending result."""
        if not self.enabled:
            return

        status = 'success' if success else 'failure'
        self.notifications_sent_total.labels(channel=channel, status=status).inc()
        self.notification_duration_seconds.observe(duration)

    def record_db_operation(self, operation: str, duration: float, success: bool = True):
        """Record database operation."""
        if not self.enabled:
            return

        status = 'success' if success else 'failure'
        self.db_operations_total.labels(operation=operation, status=status).inc()
        self.db_query_duration_seconds.labels(operation=operation).observe(duration)

    def update_db_stats(self, site: str, status_counts: dict):
        """Update database statistics."""
        if not self.enabled:
            return

        for status, count in status_counts.items():
            self.db_posts_total.labels(site=site, status=status).set(count)

    def record_ai_reply(self, site: str, status: str, duration: float):
        """Record AI reply operation."""
        if not self.enabled:
            return

        self.ai_replies_total.labels(site=site, status=status).inc()
        self.ai_reply_duration_seconds.observe(duration)

    def update_system_metrics(self, memory_rss: int, memory_vms: int):
        """Update system resource metrics."""
        if not self.enabled:
            return

        self.system_memory_bytes.labels(type='rss').set(memory_rss)
        self.system_memory_bytes.labels(type='vms').set(memory_vms)

    def record_run_completion(self, duration: float, success: bool = True):
        """Record monitoring cycle completion."""
        if not self.enabled:
            return

        self.run_duration_seconds.observe(duration)
        if success:
            self.last_run_timestamp.set(time.time())
            self.consecutive_failures.set(0)
        else:
            self.consecutive_failures.inc()

    def update_health(self, healthy: bool, component_statuses: dict):
        """Update health status metrics."""
        if not self.enabled:
            return

        self.health_status.set(1 if healthy else 0)
        for component, status in component_statuses.items():
            self.component_health.labels(component=component).set(1 if status else 0)

    def update_cf_clearance_age(self, age_seconds: Optional[int]) -> None:
        """CF-7: push the current cf_clearance age so alerting can fire on
        ``linuxdo_cf_clearance_age_seconds > threshold``.

        Pass ``None`` when the cookie_manager can't determine age (no meta
        file yet, cookie value drifted); the gauge is set to -1 to make the
        "unknown" case visually distinct from "age = 0 seconds".
        """
        if not self.enabled:
            return
        self.cf_clearance_age_seconds.set(-1 if age_seconds is None else int(age_seconds))


class MetricsHandler(BaseHTTPRequestHandler):
    """HTTP handler for Prometheus metrics endpoint."""

    def __init__(self, *args, registry=None, **kwargs):
        self.registry = registry
        super().__init__(*args, **kwargs)

    def do_GET(self):
        """Handle GET requests for /metrics endpoint."""
        if self.path == '/metrics':
            self.send_response(200)
            self.send_header('Content-Type', CONTENT_TYPE_LATEST)
            self.end_headers()

            try:
                metrics = generate_latest(self.registry)
                self.wfile.write(metrics)
            except Exception as e:
                log.error(f"Failed to generate metrics: {e}")
                self.send_error(500, f"Internal Server Error: {e}")
        elif self.path == '/health':
            # Simple health check endpoint
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'OK\n')
        else:
            self.send_error(404, "Not Found")

    def log_message(self, format, *args):
        """Suppress default logging."""
        pass


class MetricsServer:
    """HTTP server for exposing Prometheus metrics."""

    def __init__(self, port: int = 9090, host: str = '0.0.0.0', registry: Optional['CollectorRegistry'] = None):
        if not PROMETHEUS_AVAILABLE:
            log.warning("Prometheus client not available, metrics server disabled")
            self.enabled = False
            return

        self.enabled = True
        self.port = port
        self.host = host
        self.registry = registry or CollectorRegistry()
        self.server = None
        self.thread = None

    def start(self):
        """Start the metrics server in a background thread."""
        if not self.enabled:
            log.warning("Metrics server disabled")
            return

        if self.server is not None:
            log.warning("Metrics server already running")
            return

        try:
            def handler(*args, **kwargs):
                MetricsHandler(*args, registry=self.registry, **kwargs)

            self.server = HTTPServer((self.host, self.port), handler)
            self.thread = threading.Thread(target=self._run_server, daemon=True)
            self.thread.start()

            log.info(f"Prometheus metrics server started on {self.host}:{self.port}")
            log.info(f"Metrics available at http://{self.host}:{self.port}/metrics")
        except Exception as e:
            log.error(f"Failed to start metrics server: {e}")
            self.enabled = False

    def _run_server(self):
        """Run the HTTP server (internal method)."""
        try:
            self.server.serve_forever()
        except Exception as e:
            log.error(f"Metrics server error: {e}")

    def stop(self):
        """Stop the metrics server."""
        if self.server:
            self.server.shutdown()
            self.server = None
            log.info("Metrics server stopped")


# Global metrics instance
_metrics_instance: Optional[PrometheusMetrics] = None
_metrics_server: Optional[MetricsServer] = None


def get_metrics() -> PrometheusMetrics:
    """Get the global metrics instance."""
    global _metrics_instance
    if _metrics_instance is None:
        _metrics_instance = PrometheusMetrics()
    return _metrics_instance


def start_metrics_server(port: int = 9090, host: str = '0.0.0.0'):
    """Start the global metrics server."""
    global _metrics_server, _metrics_instance

    if not PROMETHEUS_AVAILABLE:
        log.warning("Prometheus client not installed, metrics server disabled")
        return

    if _metrics_server is not None:
        log.warning("Metrics server already started")
        return

    # Ensure metrics instance exists
    metrics = get_metrics()

    # Create and start server
    _metrics_server = MetricsServer(port=port, host=host, registry=metrics.registry)
    _metrics_server.start()


def stop_metrics_server():
    """Stop the global metrics server."""
    global _metrics_server
    if _metrics_server:
        _metrics_server.stop()
        _metrics_server = None
