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
import shlex
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import quote


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_DB_PATH = Path(os.getenv("WEB_ADMIN_DB_PATH", "user_data/web_admin.db"))
DEFAULT_PROFILE_FILENAME = "web_admin_watch_profile.json"
DEFAULT_SOURCES_FILENAME = "web_admin_watch_sources.json"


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


def _resolve_profile_path(db_path: Path, profile_path: str | Path | None) -> Path:
    if profile_path is not None:
        return Path(profile_path)
    env_path = os.getenv("WEB_ADMIN_WATCH_PROFILE_PATH") or os.getenv("WATCH_PROFILE_PATH")
    if env_path:
        return Path(env_path)
    return db_path.parent / DEFAULT_PROFILE_FILENAME


def _resolve_sources_path(db_path: Path, sources_path: str | Path | None) -> Path:
    if sources_path is not None:
        return Path(sources_path)
    env_path = os.getenv("WEB_ADMIN_WATCH_SOURCES_PATH") or os.getenv("WATCH_SOURCES_PATH")
    if env_path:
        return Path(env_path)
    return db_path.parent / DEFAULT_SOURCES_FILENAME


def _watch_schedule(profile_path: Path) -> dict[str, int]:
    from content_watch.watch_profile import load_watch_profile

    profile = load_watch_profile(profile_path)
    return {
        "global_scan_interval_minutes": int(profile.schedule.scan_interval_minutes),
        "batch_push_interval_minutes": int(profile.schedule.batch_push_interval_minutes),
    }


def _source_intervals(sources_path: Path) -> dict[str, int]:
    from watch_runtime.sources_store import load_sources_profile

    profile = load_sources_profile(sources_path)
    return profile.interval_map() if profile is not None else {}


def _iter_process_rows() -> list[dict[str, Any]]:
    proc = Path("/proc")
    if not proc.exists():
        return []
    rows: list[dict[str, Any]] = []
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if not raw:
            continue
        cmd = raw.replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
        if not cmd:
            continue
        rows.append({"pid": int(entry.name), "cmd": cmd})
    return rows


def _runtime_process_health(process_rows: Sequence[dict[str, Any]] | None) -> dict[str, Any]:
    rows = list(process_rows) if process_rows is not None else _iter_process_rows()
    matches: list[dict[str, Any]] = []
    for row in rows:
        cmd = str(row.get("cmd") or "")
        if not _is_runtime_process(cmd):
            continue
        matches.append({"pid": int(row.get("pid") or 0), "cmd": cmd})
    return {
        "checked": True,
        "likely_running": bool(matches),
        "matches": matches,
    }


def _browser_fallback_health(latest_watch_run: dict[str, Any] | None) -> dict[str, Any]:
    error = str(latest_watch_run.get("error") or "") if latest_watch_run else ""
    lowered = error.casefold()
    if not error or "browser fallback" not in lowered:
        return {
            "available": None,
            "reason": None,
            "detail": None,
        }
    if "no module named" in lowered:
        return {
            "available": False,
            "reason": "missing_dependency",
            "detail": error,
        }
    return {
        "available": False,
        "reason": "unavailable",
        "detail": error,
    }


def _extract_error_category(error: str | None) -> str | None:
    if not error:
        return None
    start = error.find("[")
    end = error.find("]", start + 1)
    if start == -1 or end == -1:
        return None
    token = error[start + 1 : end].split()[0].strip()
    return token or None


def _is_runtime_process(cmd: str) -> bool:
    if not cmd:
        return False
    try:
        tokens = shlex.split(cmd)
    except ValueError:
        tokens = cmd.split()
    if not tokens:
        return False
    if "scripts/watch_monitor_status.py" in cmd:
        return False
    if any(Path(token).name in {"pytest", "rg"} for token in tokens):
        return False

    module_names = [
        tokens[index + 1]
        for index, token in enumerate(tokens[:-1])
        if token == "-m"
    ]
    if "web_admin.main" in module_names:
        return True
    has_web_admin_target = any(token.startswith("web_admin.") for token in tokens)
    if "uvicorn" in module_names and has_web_admin_target:
        return True

    executable = Path(tokens[0]).name
    if executable in {"uvicorn", "gunicorn"} and has_web_admin_target:
        return True
    return "content_watch.service" in cmd


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        text = str(value)
        if text.endswith("Z"):
            text = f"{text[:-1]}+00:00"
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _run_health(
    *,
    latest_run: dict[str, Any] | None,
    observed_at: datetime,
    expected_interval_minutes: int,
    stale_warning: str,
    basis: str | None = None,
    expected_interval_source: str = "global",
) -> dict[str, Any]:
    warnings: list[str] = []
    latest_time = _parse_datetime(latest_run.get("run_at") if latest_run else None)
    age_minutes: int | None = None
    stale = False
    if latest_time is None:
        stale = True
        warnings.append(stale_warning)
        warnings.append("latest_run_missing")
    else:
        age_seconds = max(0.0, (observed_at - latest_time).total_seconds())
        age_minutes = int(age_seconds // 60)
        stale = age_minutes > int(expected_interval_minutes) * 2
        if stale:
            warnings.append(stale_warning)
    if latest_run and latest_run.get("error"):
        warnings.append("latest_run_error")
    severity = "ok"
    if latest_run and latest_run.get("error"):
        severity = "error"
    elif stale:
        severity = "warning"
    return {
        "stale": stale,
        "age_minutes": age_minutes,
        "expected_interval_minutes": int(expected_interval_minutes),
        "expected_interval_source": expected_interval_source,
        "basis": basis,
        "severity": severity,
        "warnings": warnings,
    }


def _cdkey_health(
    *,
    latest_run: dict[str, Any] | None,
    observed_at: datetime,
    expected_interval_minutes: int,
    repeated_candidate_misses: int = 0,
    basis: str | None = None,
    expected_interval_source: str = "global",
) -> dict[str, Any]:
    health = _run_health(
        latest_run=latest_run,
        observed_at=observed_at,
        expected_interval_minutes=expected_interval_minutes,
        stale_warning="cdkey_latest_run_stale",
        basis=basis,
        expected_interval_source=expected_interval_source,
    )
    if latest_run:
        candidate_count = int(latest_run.get("candidate_count") or 0)
        detected_count = int(latest_run.get("detected_count") or 0)
        if candidate_count > 0 and detected_count == 0:
            health["warnings"].append("cdkey_candidates_without_detection")
            if health["severity"] == "ok":
                health["severity"] = "info"
    if repeated_candidate_misses >= 3:
        health["warnings"].append("cdkey_repeated_candidates_without_detection")
        if health["severity"] in {"ok", "info"}:
            health["severity"] = "warning"
    return health


def _recent_cdkey_candidate_miss_count(
    conn: sqlite3.Connection,
    *,
    limit: int = 10,
) -> int:
    if not _table_exists(conn, "cdkey_runs"):
        return 0
    rows = conn.execute(
        """
        SELECT candidate_count, detected_count
          FROM cdkey_runs
      ORDER BY run_at DESC, id DESC
         LIMIT ?
        """,
        (int(limit),),
    ).fetchall()
    return sum(
        1
        for row in rows
        if int(row["candidate_count"] or 0) > 0
        and int(row["detected_count"] or 0) == 0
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


def collect_status(
    db_path: str | Path = DEFAULT_DB_PATH,
    *,
    profile_path: str | Path | None = None,
    sources_path: str | Path | None = None,
    observed_at: datetime | None = None,
    process_rows: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    path = Path(db_path)
    observed = (observed_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    schedule = _watch_schedule(_resolve_profile_path(path, profile_path))
    source_intervals = _source_intervals(_resolve_sources_path(path, sources_path))
    runtime_process = _runtime_process_health(process_rows)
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
        cdkey_settings = _cdkey_settings(conn)
        from watch_runtime.cdkey_schedule import describe_cdkey_cadence

        cadence = describe_cdkey_cadence(
            cdkey_scan_interval_minutes=cdkey_settings.get("scan_interval_minutes", 2),
            global_scan_interval_minutes=schedule["global_scan_interval_minutes"],
        )
        latest_source = (
            str(latest_watch_run.get("source_key"))
            if latest_watch_run and latest_watch_run.get("source_key")
            else None
        )
        source_interval = source_intervals.get(latest_source) if latest_source else None
        keyword_expected_interval = max(
            schedule["global_scan_interval_minutes"],
            int(source_interval or 0),
        )
        keyword_interval_source = "source" if source_interval else "global"
        keyword_health = _run_health(
            latest_run=latest_watch_run,
            observed_at=observed,
            expected_interval_minutes=keyword_expected_interval,
            stale_warning="keyword_latest_run_stale",
            basis=latest_source,
            expected_interval_source=keyword_interval_source,
        )
        keyword_health["latest_error_category"] = _extract_error_category(
            latest_watch_run.get("error") if latest_watch_run else None
        )
        browser_fallback = _browser_fallback_health(latest_watch_run)
        if browser_fallback["available"] is False:
            keyword_health["warnings"].append("browser_fallback_unavailable")
            if keyword_health["severity"] == "ok":
                keyword_health["severity"] = "warning"
        cdkey_health = _cdkey_health(
            latest_run=latest_cdkey_run,
            observed_at=observed,
            expected_interval_minutes=int(cadence["effective_min_interval_minutes"]),
            repeated_candidate_misses=_recent_cdkey_candidate_miss_count(conn),
            basis=latest_cdkey_run.get("source_key") if latest_cdkey_run else None,
            expected_interval_source="cdkey_cadence",
        )
        runtime_warnings: list[str] = []
        if (
            not runtime_process["likely_running"]
            and (keyword_health["stale"] or cdkey_health["stale"])
        ):
            runtime_warnings.append("runtime_process_not_detected")
            if keyword_health["stale"]:
                keyword_health["warnings"].append("runtime_process_not_detected")
            if cdkey_health["stale"]:
                cdkey_health["warnings"].append("runtime_process_not_detected")

        return {
            "observed_at": observed.isoformat(),
            "database": {
                "path": str(path),
                "read_only": True,
            },
            "schedule": schedule,
            "sources": {
                "intervals": source_intervals,
            },
            "runtime": {
                "process": runtime_process,
                "browser_fallback": browser_fallback,
                "warnings": runtime_warnings,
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
                "health": keyword_health,
            },
            "cdkey": {
                "settings": cdkey_settings,
                "cadence": cadence,
                "detections_total": _count(conn, "cdkey_detections"),
                "manual_claim_queue_count": _count(conn, "cdkey_manual_claim_queue"),
                "claim_events_total": _count(conn, "cdkey_claim_events"),
                "runs_total": _count(conn, "cdkey_runs"),
                "latest_run": latest_cdkey_run,
                "latest_detection": latest_detection,
                "latest_claim_event": latest_claim_event,
                "latest_error": latest_cdkey_run.get("error") if latest_cdkey_run else None,
                "health": cdkey_health,
            },
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB_PATH),
        help="Web Admin/watch SQLite DB path",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Web Admin watch profile path; defaults to the database directory",
    )
    parser.add_argument(
        "--sources",
        default=None,
        help="Web Admin watch sources path; defaults to the database directory",
    )
    args = parser.parse_args(argv)
    payload = collect_status(args.db, profile_path=args.profile, sources_path=args.sources)
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
