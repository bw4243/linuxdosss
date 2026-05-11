"""Session metrics counters (in-process, no external deps)."""

from __future__ import annotations

import threading

_lock = threading.Lock()

# Counters
_sessions_created_total = 0
_sessions_revoked_total: dict[str, int] = {}
_refresh_attempts_total: dict[str, int] = {}


def inc_sessions_created() -> None:
    global _sessions_created_total
    with _lock:
        _sessions_created_total += 1


def inc_sessions_revoked(reason: str) -> None:
    with _lock:
        _sessions_revoked_total[reason] = _sessions_revoked_total.get(reason, 0) + 1


def inc_refresh_attempts(result: str) -> None:
    with _lock:
        _refresh_attempts_total[result] = _refresh_attempts_total.get(result, 0) + 1


def get_sessions_created_total() -> int:
    with _lock:
        return _sessions_created_total


def get_sessions_revoked_total() -> dict[str, int]:
    with _lock:
        return dict(_sessions_revoked_total)


def get_refresh_attempts_total() -> dict[str, int]:
    with _lock:
        return dict(_refresh_attempts_total)
