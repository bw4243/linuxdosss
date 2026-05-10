"""In-memory ring buffer for recent watch log entries."""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timezone
from threading import Lock

_MAX_ENTRIES = 500
_buffer: deque = deque(maxlen=_MAX_ENTRIES)
_lock = Lock()

_WATCH_LOGGERS = ("watch_runtime", "content_watch")


class WatchLogHandler(logging.Handler):
    """Captures log records from watch-related loggers into a ring buffer."""

    # Used to detect prior installs so install_log_handler is idempotent
    # across multiple lifespan entries (tests / reload).
    _MARKER = "_web_admin_watch_log_handler"

    def __init__(self) -> None:
        super().__init__()
        setattr(self, self._MARKER, True)

    def emit(self, record: logging.LogRecord) -> None:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "message": self.format(record),
        }
        with _lock:
            _buffer.append(entry)


def _has_watch_handler(target: logging.Logger) -> bool:
    return any(getattr(h, WatchLogHandler._MARKER, False) for h in target.handlers)


def install_log_handler() -> None:
    """Attach the buffer handler to watch-related loggers (idempotent).

    Without ``setLevel(INFO)`` on each target logger, default root level
    of WARNING would silently drop watch info logs before they reach
    the handler — leaving ``GET /watch/logs`` empty in production.
    Repeated calls (e.g. multi-fixture tests) do not duplicate handlers.
    """
    for name in _WATCH_LOGGERS:
        target = logging.getLogger(name)
        if target.level == logging.NOTSET or target.level > logging.INFO:
            target.setLevel(logging.INFO)
        if _has_watch_handler(target):
            continue
        handler = WatchLogHandler()
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
        target.addHandler(handler)


def get_recent_logs(limit: int = 100) -> list[dict]:
    """Return the most recent log entries (newest first)."""
    with _lock:
        entries = list(_buffer)
    entries.reverse()
    return entries[:limit]


def reset_for_tests() -> None:
    """Clear the buffer and detach handlers — test-only seam."""
    with _lock:
        _buffer.clear()
    for name in _WATCH_LOGGERS:
        target = logging.getLogger(name)
        target.handlers = [
            h for h in target.handlers if not getattr(h, WatchLogHandler._MARKER, False)
        ]
