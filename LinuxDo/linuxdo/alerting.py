"""Advanced alerting and monitoring system."""

import time
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum

from .config import cfg
from .notifier import send_wechat_alert


log = logging.getLogger(__name__)


class AlertLevel(Enum):
    """Alert severity levels."""
    INFO = "info"
    WARNING = "warning" 
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class Alert:
    """Alert definition."""
    level: AlertLevel
    title: str
    message: str
    timestamp: float = field(default_factory=time.time)
    component: str = "system"
    metadata: Dict[str, Any] = field(default_factory=dict)


class AlertManager:
    """Manages alerts with rate limiting and escalation."""

    def __init__(self):
        self.alert_history: List[Alert] = []
        self.rate_limits: Dict[str, float] = {}
        self.escalation_rules = {
            AlertLevel.CRITICAL: 0,      # Immediate
            AlertLevel.ERROR: 300,       # 5 minutes
            AlertLevel.WARNING: 1800,    # 30 minutes  
            AlertLevel.INFO: 3600        # 1 hour
        }

    def send_alert(self, alert: Alert) -> bool:
        """Send alert with rate limiting."""
        # Create rate limit key
        rate_key = f"{alert.level.value}:{alert.component}:{alert.title}"
        
        # Check rate limit
        now = time.time()
        if rate_key in self.rate_limits:
            time_since_last = now - self.rate_limits[rate_key]
            min_interval = self.escalation_rules[alert.level]
            
            if time_since_last < min_interval:
                log.debug(f"Alert rate limited: {alert.title}")
                return False

        # Update rate limit
        self.rate_limits[rate_key] = now
        
        # Add to history
        self.alert_history.append(alert)
        
        # Keep only recent alerts
        cutoff = now - 86400  # 24 hours
        self.alert_history = [a for a in self.alert_history if a.timestamp > cutoff]
        
        # Send notification
        return self._send_notification(alert)

    def _send_notification(self, alert: Alert) -> bool:
        """Send the actual notification."""
        try:
            # Format alert message
            emoji_map = {
                AlertLevel.INFO: "ℹ️",
                AlertLevel.WARNING: "⚠️", 
                AlertLevel.ERROR: "❌",
                AlertLevel.CRITICAL: "🚨"
            }
            
            emoji = emoji_map.get(alert.level, "📢")
            timestamp_str = time.strftime("%H:%M:%S", time.localtime(alert.timestamp))
            
            message = f"{emoji} [{alert.level.value.upper()}] {alert.title}\n"
            message += f"组件: {alert.component}\n"
            message += f"时间: {timestamp_str}\n"
            message += f"详情: {alert.message}"
            
            if alert.metadata:
                message += f"\n元数据: {alert.metadata}"
            
            send_wechat_alert(message)
            log.info(f"Alert sent: {alert.title}")
            return True
            
        except Exception as e:
            log.error(f"Failed to send alert: {e}")
            return False

    def get_recent_alerts(self, hours: int = 24) -> List[Alert]:
        """Get recent alerts."""
        cutoff = time.time() - (hours * 3600)
        return [a for a in self.alert_history if a.timestamp > cutoff]

    def get_alert_stats(self) -> Dict[str, Any]:
        """Get alert statistics."""
        recent_alerts = self.get_recent_alerts()
        
        stats = {
            "total_alerts_24h": len(recent_alerts),
            "by_level": {},
            "by_component": {},
            "rate_limited_keys": len(self.rate_limits)
        }
        
        for alert in recent_alerts:
            # Count by level
            level_key = alert.level.value
            stats["by_level"][level_key] = stats["by_level"].get(level_key, 0) + 1
            
            # Count by component
            comp_key = alert.component
            stats["by_component"][comp_key] = stats["by_component"].get(comp_key, 0) + 1
        
        return stats


# Global alert manager
_alert_manager: Optional[AlertManager] = None


def get_alert_manager() -> AlertManager:
    """Get or create global alert manager."""
    global _alert_manager
    if _alert_manager is None:
        _alert_manager = AlertManager()
    return _alert_manager


def send_alert(level: AlertLevel, title: str, message: str, 
               component: str = "system", **metadata) -> bool:
    """Send an alert."""
    alert = Alert(
        level=level,
        title=title,
        message=message,
        component=component,
        metadata=metadata
    )
    
    manager = get_alert_manager()
    return manager.send_alert(alert)


# Convenience functions
def alert_info(title: str, message: str, component: str = "system", **metadata) -> bool:
    """Send info alert."""
    return send_alert(AlertLevel.INFO, title, message, component, **metadata)


def alert_warning(title: str, message: str, component: str = "system", **metadata) -> bool:
    """Send warning alert."""
    return send_alert(AlertLevel.WARNING, title, message, component, **metadata)


def alert_error(title: str, message: str, component: str = "system", **metadata) -> bool:
    """Send error alert."""
    return send_alert(AlertLevel.ERROR, title, message, component, **metadata)


def alert_critical(title: str, message: str, component: str = "system", **metadata) -> bool:
    """Send critical alert."""
    return send_alert(AlertLevel.CRITICAL, title, message, component, **metadata)


class HealthMonitor:
    """Advanced health monitoring with thresholds."""
    
    def __init__(self):
        self.thresholds = {
            "consecutive_failures": 3,
            "memory_mb": 512,
            "processing_time_seconds": 120,
            "error_rate": 0.1,
            "api_success_rate": 0.9
        }
    
    def check_health_and_alert(self, health_data: Dict[str, Any]) -> None:
        """Check health data and send alerts if needed."""
        # Check consecutive failures
        failures = health_data.get("statistics", {}).get("consecutive_failures", 0)
        if failures >= self.thresholds["consecutive_failures"]:
            alert_error(
                "High Failure Rate",
                f"System has {failures} consecutive failures",
                component="health_monitor",
                consecutive_failures=failures
            )
        
        # Check memory usage
        memory_mb = health_data.get("performance", {}).get("memory_mb", 0)
        if memory_mb > self.thresholds["memory_mb"]:
            alert_warning(
                "High Memory Usage", 
                f"Memory usage is {memory_mb:.1f}MB (threshold: {self.thresholds['memory_mb']}MB)",
                component="health_monitor",
                memory_mb=memory_mb
            )
        
        # Check processing time
        total_time = health_data.get("performance", {}).get("total_time", 0)
        if total_time > self.thresholds["processing_time_seconds"]:
            alert_warning(
                "Slow Processing",
                f"Processing took {total_time:.1f}s (threshold: {self.thresholds['processing_time_seconds']}s)",
                component="health_monitor", 
                processing_time=total_time
            )
        
        # Check component health
        components = health_data.get("components", {})
        for component, healthy in components.items():
            if not healthy:
                alert_error(
                    f"Component Unhealthy",
                    f"Component '{component}' is reporting unhealthy status",
                    component=component
                )


# Global health monitor
_health_monitor: Optional[HealthMonitor] = None


def get_health_monitor() -> HealthMonitor:
    """Get or create global health monitor."""
    global _health_monitor
    if _health_monitor is None:
        _health_monitor = HealthMonitor()
    return _health_monitor