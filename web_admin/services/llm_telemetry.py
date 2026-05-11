"""LLM telemetry recorder + reader.

Stores one row per :class:`ContentSemanticJudge.batch_judge` call into
``web_admin_llm_telemetry``. The judge writes here on success / failure
both — fail-open contract means the judge keeps approving items, but
the telemetry row captures why (timeout / parse / api_error).

Writes are synchronous + best-effort: a failed insert is logged and
swallowed so business logic is never blocked by telemetry.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TelemetryRecord:
    backend: str
    model: str
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    total_tokens: Optional[int]
    latency_ms: Optional[int]
    success: bool
    error_kind: Optional[str]
    judge_count: int
    batch_size: int


@dataclass(frozen=True)
class MetricsBucket:
    bucket: str  # ISO-format truncated to granularity
    calls: int
    success_count: int
    fail_count: int
    total_tokens: int
    avg_latency_ms: float
    judge_count: int


@dataclass(frozen=True)
class RecentEntry:
    id: int
    timestamp: str
    backend: str
    model: str
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    total_tokens: Optional[int]
    latency_ms: Optional[int]
    success: bool
    error_kind: Optional[str]
    judge_count: int
    batch_size: int


class LLMTelemetry:
    """Process-singleton recorder + reader."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    def record(self, entry: TelemetryRecord) -> None:
        now = datetime.now(tz=timezone.utc).isoformat()
        try:
            conn = sqlite3.connect(self._db_path, isolation_level=None)
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO web_admin_llm_telemetry (
                        timestamp, backend, model,
                        prompt_tokens, completion_tokens, total_tokens,
                        latency_ms, success, error_kind,
                        judge_count, batch_size
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        now,
                        entry.backend,
                        entry.model,
                        entry.prompt_tokens,
                        entry.completion_tokens,
                        entry.total_tokens,
                        entry.latency_ms,
                        1 if entry.success else 0,
                        entry.error_kind,
                        entry.judge_count,
                        entry.batch_size,
                    ),
                )
                conn.execute("COMMIT")
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("LLMTelemetry: insert failed (%s)", exc)

    def list_recent(self, *, limit: int = 50) -> List[RecentEntry]:
        limit = max(1, min(int(limit), 500))
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                rows = conn.execute(
                    """
                    SELECT id, timestamp, backend, model,
                           prompt_tokens, completion_tokens, total_tokens,
                           latency_ms, success, error_kind,
                           judge_count, batch_size
                      FROM web_admin_llm_telemetry
                  ORDER BY id DESC
                     LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("LLMTelemetry: list_recent failed (%s)", exc)
            return []
        return [
            RecentEntry(
                id=int(r[0]),
                timestamp=str(r[1]),
                backend=str(r[2]),
                model=str(r[3]),
                prompt_tokens=_int_or_none(r[4]),
                completion_tokens=_int_or_none(r[5]),
                total_tokens=_int_or_none(r[6]),
                latency_ms=_int_or_none(r[7]),
                success=bool(r[8]),
                error_kind=None if r[9] is None else str(r[9]),
                judge_count=int(r[10] or 0),
                batch_size=int(r[11] or 0),
            )
            for r in rows
        ]

    def daily_token_usage(self) -> int:
        """Return total tokens used today (UTC)."""
        today = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                row = conn.execute(
                    "SELECT COALESCE(SUM(total_tokens), 0) FROM web_admin_llm_telemetry WHERE timestamp >= ?",
                    (today,),
                ).fetchone()
            finally:
                conn.close()
            return int(row[0]) if row else 0
        except sqlite3.Error as exc:
            logger.warning("LLMTelemetry: daily_token_usage failed (%s)", exc)
            return 0

    def budget_remaining(self, daily_budget: int) -> Optional[int]:
        """Return remaining tokens for today, or None if unlimited (budget=0)."""
        if daily_budget <= 0:
            return None
        used = self.daily_token_usage()
        return max(0, daily_budget - used)

    def aggregate(
        self,
        *,
        granularity: str = "hour",
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> List[MetricsBucket]:
        """Aggregate by time bucket. ``granularity`` ∈ {hour, day}."""
        if granularity not in ("hour", "day"):
            raise ValueError("granularity must be 'hour' or 'day'")
        fmt = "%Y-%m-%dT%H:00:00" if granularity == "hour" else "%Y-%m-%d"
        params: list = [fmt]
        where: list[str] = []
        if since:
            where.append("timestamp >= ?")
            params.append(since)
        if until:
            where.append("timestamp <= ?")
            params.append(until)
        where_clause = ("WHERE " + " AND ".join(where)) if where else ""
        query = f"""
            SELECT strftime(?, timestamp) AS bucket,
                   COUNT(*) AS calls,
                   SUM(CASE WHEN success=1 THEN 1 ELSE 0 END) AS success_count,
                   SUM(CASE WHEN success=0 THEN 1 ELSE 0 END) AS fail_count,
                   COALESCE(SUM(total_tokens), 0) AS total_tokens,
                   COALESCE(AVG(latency_ms), 0) AS avg_latency_ms,
                   COALESCE(SUM(judge_count), 0) AS judge_count
              FROM web_admin_llm_telemetry
              {where_clause}
          GROUP BY bucket
          ORDER BY bucket DESC
             LIMIT 500
        """
        try:
            conn = sqlite3.connect(self._db_path)
            try:
                rows = conn.execute(query, params).fetchall()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("LLMTelemetry: aggregate failed (%s)", exc)
            return []
        return [
            MetricsBucket(
                bucket=str(r[0]),
                calls=int(r[1]),
                success_count=int(r[2] or 0),
                fail_count=int(r[3] or 0),
                total_tokens=int(r[4] or 0),
                avg_latency_ms=float(r[5] or 0.0),
                judge_count=int(r[6] or 0),
            )
            for r in rows
        ]


def _int_or_none(value) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


__all__ = ["LLMTelemetry", "MetricsBucket", "RecentEntry", "TelemetryRecord"]
