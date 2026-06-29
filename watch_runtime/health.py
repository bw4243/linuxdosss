"""Watch runtime health state and aggregation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Optional

HealthStatus = Literal[
    "ok",
    "warning",
    "degraded",
    "blocked",
    "unknown",
    "disabled",
    "never_run",
]


@dataclass(frozen=True)
class SourceHealthState:
    source_key: str
    enabled: bool
    status: HealthStatus
    last_success_at: Optional[datetime]
    last_failure_at: Optional[datetime]
    consecutive_failures: int
    last_error_category: Optional[str]
    last_error_detail: Optional[str]
    last_fetched_count: int = 0
    last_hit_count: int = 0
    collector: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_key": self.source_key,
            "enabled": self.enabled,
            "status": self.status,
            "last_success_at": self.last_success_at.isoformat() if self.last_success_at else None,
            "last_failure_at": self.last_failure_at.isoformat() if self.last_failure_at else None,
            "consecutive_failures": self.consecutive_failures,
            "last_error_category": self.last_error_category,
            "last_error_detail": self.last_error_detail,
            "last_fetched_count": self.last_fetched_count,
            "last_hit_count": self.last_hit_count,
            "collector": self.collector,
        }


@dataclass(frozen=True)
class WatchHealthSnapshot:
    sources: dict[str, SourceHealthState] = field(default_factory=dict)
    cookie: dict[str, Any] = field(default_factory=dict)
    notifiers: dict[str, Any] = field(default_factory=dict)
    scheduler: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_status": overall_health_status(self),
            "sources": {key: value.to_dict() for key, value in self.sources.items()},
            "cookie": self.cookie,
            "notifiers": self.notifiers,
            "scheduler": self.scheduler,
        }


def overall_health_status(snapshot: WatchHealthSnapshot) -> str:
    enabled_sources = [s for s in snapshot.sources.values() if s.enabled]
    if any(s.status == "blocked" for s in enabled_sources):
        return "blocked"
    if any(s.status == "degraded" for s in enabled_sources):
        return "degraded"
    if any(s.status == "warning" for s in enabled_sources):
        return "warning"
    probe = snapshot.cookie.get("last_probe") if isinstance(snapshot.cookie, dict) else None
    if isinstance(probe, dict) and probe.get("ok") is False:
        return "degraded"
    if enabled_sources:
        return "ok"
    return "unknown"
