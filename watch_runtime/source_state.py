"""Persistent source failure state and bounded retry scheduling."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


@dataclass(frozen=True)
class SourceState:
    source_key: str
    status: str
    failure_count: int
    category: str | None
    detail: str | None
    retry_after: datetime | None


class SourceStateStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = str(db_path)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS watch_source_state ("
                "source_key TEXT PRIMARY KEY, status TEXT NOT NULL, failure_count INTEGER NOT NULL, "
                "category TEXT, detail TEXT, retry_after TEXT)"
            )

    def state_for(self, source_key: str) -> SourceState | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT source_key, status, failure_count, category, detail, retry_after "
                "FROM watch_source_state WHERE source_key = ?", (source_key,)
            ).fetchone()
        if row is None:
            return None
        retry_after = datetime.fromisoformat(row[5]) if row[5] else None
        if retry_after and retry_after.tzinfo is None:
            retry_after = retry_after.replace(tzinfo=timezone.utc)
        return SourceState(*row[:5], retry_after)

    def may_attempt(self, source_key: str, *, now: datetime | None = None) -> bool:
        state = self.state_for(source_key)
        now = now or datetime.now(timezone.utc)
        return state is None or state.retry_after is None or now >= state.retry_after

    def record_failure(self, source_key: str, category: str, detail: str, *, now: datetime | None = None) -> SourceState:
        now = now or datetime.now(timezone.utc)
        previous = self.state_for(source_key)
        failure_count = (previous.failure_count if previous else 0) + 1
        delay = min(3600, 30 * 2 ** min(failure_count - 1, 6))
        retry_after = now + timedelta(seconds=delay)
        status = "challenge_required" if category in {"challenge_required", "auth_expired"} else "cooldown"
        state = SourceState(source_key, status, failure_count, category, detail, retry_after)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO watch_source_state(source_key,status,failure_count,category,detail,retry_after) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(source_key) DO UPDATE SET status=excluded.status,failure_count=excluded.failure_count,"
                "category=excluded.category,detail=excluded.detail,retry_after=excluded.retry_after",
                (source_key, status, failure_count, category, detail, retry_after.isoformat()),
            )
        return state

    def record_success(self, source_key: str, *, now: datetime | None = None) -> SourceState:
        state = SourceState(source_key, "healthy", 0, None, None, None)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO watch_source_state(source_key,status,failure_count,category,detail,retry_after) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(source_key) DO UPDATE SET status=excluded.status,failure_count=0,category=NULL,detail=NULL,retry_after=NULL",
                (source_key, state.status, 0, None, None, None),
            )
        return state
