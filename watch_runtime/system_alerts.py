"""Rate-limited system alerts for watch runtime degradation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional


@dataclass(frozen=True)
class SystemAlertEvent:
    component: str
    key: str
    status: str
    category: Optional[str]
    detail: str
    consecutive_failures: int = 0
    notify_external: bool = False
    """When True the deliver hook should also fan out to configured
    external notify channels (webhook / wecom / email / ...). Reserved
    for stall- and session-level alerts; per-source failures stay
    in-app only so external channels are not turned into a log stream."""

    @property
    def dedup_key(self) -> str:
        return f"{self.component}:{self.key}:{self.status}:{self.category or 'none'}"

    @property
    def title(self) -> str:
        if self.status == "ok":
            return f"Watch recovered: {self.key}"
        return f"Watch degraded: {self.key}"

    @property
    def body(self) -> str:
        category = self.category or "none"
        return (
            f"component={self.component}\n"
            f"key={self.key}\n"
            f"status={self.status}\n"
            f"category={category}\n"
            f"consecutive_failures={self.consecutive_failures}\n"
            f"detail={self.detail}"
        )


class SystemAlertDispatcher:
    def __init__(
        self,
        *,
        threshold: int = 3,
        cooldown_seconds: int = 3600,
        deliver: Callable[[SystemAlertEvent], None],
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._threshold = max(1, int(threshold))
        self._cooldown_seconds = max(60, int(cooldown_seconds))
        self._deliver = deliver
        self._clock = clock or (lambda: datetime.now(tz=timezone.utc))
        self._last_alert_at: dict[str, datetime] = {}
        self._open_degraded_keys: set[str] = set()

    def maybe_alert(self, event: SystemAlertEvent) -> bool:
        open_key = f"{event.component}:{event.key}"
        if event.status == "ok":
            if open_key not in self._open_degraded_keys:
                return False
            self._open_degraded_keys.remove(open_key)
            self._deliver(event)
            return True
        if event.consecutive_failures < self._threshold:
            return False
        if open_key in self._open_degraded_keys:
            return False
        now = self._clock()
        last = self._last_alert_at.get(event.dedup_key)
        if last is not None and (now - last).total_seconds() < self._cooldown_seconds:
            return False
        self._last_alert_at[event.dedup_key] = now
        self._open_degraded_keys.add(open_key)
        self._deliver(event)
        return True
