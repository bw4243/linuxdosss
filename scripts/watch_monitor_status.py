#!/usr/bin/env python3
"""Read-only Web monitor status snapshot.

This command inspects persisted watch tables. It does not start the
watch runtime, run migrations, scan Linux.do, push notifications, or
claim CDKeys.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import quote


DEFAULT_DB_PATH = Path(os.getenv("WEB_ADMIN_DB_PATH", "user_data/web_admin.db"))


def _connect_read_only(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise FileNotFoundError(f"watch database not found: {path}")
    uri = f"file:{quote(str(path.resolve()))}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


def _count(
    conn: sqlite3.Connection,
    table: str,
    where: str = "",
    params: tuple[Any, ...] = (),
) -> int:
    if not _table_exists(conn, table):
        return 0
    suffix = f" WHERE {where}" if where else ""
    row = conn.execute(
        f"SELECT COUNT(*) AS count FROM {table}{suffix}",
        params,
    ).fetchone()
    return int(row["count"] or 0) if row else 0


def _row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _latest_row(
    conn: sqlite3.Connection,
    table: str,
    order_by: str,
) -> dict[str, Any] | None:
    if not _table_exists(conn, table):
        return None
    return _row_dict(
        conn.execute(f"SELECT * FROM {table} ORDER BY {order_by} LIMIT 1").fetchone()
    )


def _cdkey_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    default = {
        "enabled": False,
        "sources": "latest",
        "scan_interval_minutes": 2,
        "mode": "push_only",
        "claim_delay_seconds_min": 3,
        "claim_delay_seconds_max": 9,
        "daily_claim_limit": 5,
        "claim_failure_cooldown_minutes": 60,
        "dedup_cooldown_hours": 24,
        "risk_acknowledged": False,
    }
    if not _table_exists(conn, "cdkey_settings"):
        return default
    row = conn.execute("SELECT * FROM cdkey_settings WHERE id = 1").fetchone()
    if row is None:
        return default
    return {
        "enabled": bool(row["enabled"]),
        "sources": row["sources"],
        "scan_interval_minutes": int(row["scan_interval_minutes"]),
        "mode": row["mode"],
        "claim_delay_seconds_min": int(row["claim_delay_seconds_min"]),
        "claim_delay_seconds_max": int(row["claim_delay_seconds_max"]),
        "daily_claim_limit": int(row["daily_claim_limit"]),
        "claim_failure_cooldown_minutes": int(row["claim_failure_cooldown_minutes"]),
        "dedup_cooldown_hours": int(row["dedup_cooldown_hours"]),
        "risk_acknowledged": bool(row["risk_acknowledged"]),
    }


def collect_status(db_path: str | Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    path = Path(db_path)
    with _connect_read_only(path) as conn:
        latest_watch_run = _latest_row(conn, "watch_runs", "run_at DESC, id DESC")
        latest_cdkey_run = _latest_row(conn, "cdkey_runs", "run_at DESC, id DESC")
        latest_detection = _latest_row(
            conn,
            "cdkey_detections",
            "last_seen_at DESC, id DESC",
        )
        latest_claim_event = _latest_row(
            conn,
            "cdkey_claim_events",
            "event_at DESC, id DESC",
        )
        return {
            "database": {
                "path": str(path),
                "read_only": True,
            },
            "keyword": {
                "runs_total": _count(conn, "watch_runs"),
                "hits_total": _count(conn, "watch_hits"),
                "pending_count": _count(conn, "watch_hits", "status = ?", ("pending",)),
                "notified_count": _count(
                    conn,
                    "watch_hits",
                    "status = ?",
                    ("notified",),
                ),
                "skipped_count": _count(
                    conn,
                    "watch_hits",
                    "status = ?",
                    ("skipped",),
                ),
                "latest_run": latest_watch_run,
                "latest_error": latest_watch_run.get("error") if latest_watch_run else None,
            },
            "cdkey": {
                "settings": _cdkey_settings(conn),
                "detections_total": _count(conn, "cdkey_detections"),
                "manual_claim_queue_count": _count(conn, "cdkey_manual_claim_queue"),
                "claim_events_total": _count(conn, "cdkey_claim_events"),
                "runs_total": _count(conn, "cdkey_runs"),
                "latest_run": latest_cdkey_run,
                "latest_detection": latest_detection,
                "latest_claim_event": latest_claim_event,
                "latest_error": latest_cdkey_run.get("error") if latest_cdkey_run else None,
            },
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB_PATH),
        help="Web Admin/watch SQLite DB path",
    )
    args = parser.parse_args(argv)
    payload = collect_status(args.db)
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
