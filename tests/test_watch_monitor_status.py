from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts.watch_monitor_status import collect_status, main


def _iso() -> str:
    return datetime(2026, 6, 9, 1, 2, 3, tzinfo=timezone.utc).isoformat()


def _seed_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE watch_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_at TEXT NOT NULL,
              source_key TEXT NOT NULL,
              collector TEXT NOT NULL,
              fetched_count INTEGER NOT NULL,
              hit_count INTEGER NOT NULL,
              notify_count INTEGER NOT NULL,
              error TEXT
            );
            CREATE TABLE watch_hits (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              item_id INTEGER NOT NULL,
              rule_id TEXT NOT NULL,
              dedup_key TEXT NOT NULL,
              first_seen_at TEXT NOT NULL,
              last_seen_at TEXT NOT NULL,
              status TEXT NOT NULL,
              notified_at TEXT,
              score REAL NOT NULL DEFAULT 0.0,
              reasons TEXT NOT NULL DEFAULT '[]'
            );
            CREATE TABLE cdkey_settings (
              id INTEGER PRIMARY KEY CHECK (id = 1),
              enabled INTEGER NOT NULL,
              sources TEXT NOT NULL,
              scan_interval_minutes INTEGER NOT NULL,
              mode TEXT NOT NULL,
              claim_delay_seconds_min INTEGER NOT NULL,
              claim_delay_seconds_max INTEGER NOT NULL,
              daily_claim_limit INTEGER NOT NULL,
              claim_failure_cooldown_minutes INTEGER NOT NULL,
              dedup_cooldown_hours INTEGER NOT NULL,
              risk_acknowledged INTEGER NOT NULL,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE TABLE cdkey_detections (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              receive_uuid TEXT NOT NULL UNIQUE,
              receive_url TEXT NOT NULL,
              topic_id INTEGER NOT NULL,
              topic_url TEXT NOT NULL,
              topic_title TEXT NOT NULL,
              source_key TEXT NOT NULL,
              found_in TEXT NOT NULL,
              first_seen_at TEXT NOT NULL,
              last_seen_at TEXT NOT NULL,
              push_status TEXT NOT NULL,
              pushed_at TEXT,
              claim_status TEXT NOT NULL,
              claim_attempted_at TEXT,
              claim_result_summary TEXT,
              error TEXT,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE TABLE cdkey_manual_claim_queue (
              detection_id INTEGER PRIMARY KEY,
              queued_at TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE TABLE cdkey_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_at TEXT NOT NULL,
              task_key TEXT NOT NULL,
              source_key TEXT NOT NULL,
              collector TEXT NOT NULL,
              fetched_count INTEGER NOT NULL,
              candidate_count INTEGER NOT NULL,
              detected_count INTEGER NOT NULL,
              pushed_count INTEGER NOT NULL,
              claimed_count INTEGER NOT NULL,
              error TEXT
            );
            CREATE TABLE cdkey_claim_events (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              event_at TEXT NOT NULL,
              detection_id INTEGER,
              event_type TEXT NOT NULL,
              source TEXT NOT NULL,
              status TEXT,
              summary TEXT,
              created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "INSERT INTO watch_runs (run_at, source_key, collector, fetched_count, hit_count, notify_count, error) VALUES (?, 'latest', 'api', 30, 5, 2, NULL)",
            (_iso(),),
        )
        conn.execute(
            "INSERT INTO watch_hits (item_id, rule_id, dedup_key, first_seen_at, last_seen_at, status, notified_at) VALUES (1, 'rule', 'd1', ?, ?, 'pending', NULL)",
            (_iso(), _iso()),
        )
        conn.execute(
            "INSERT INTO watch_hits (item_id, rule_id, dedup_key, first_seen_at, last_seen_at, status, notified_at) VALUES (1, 'rule', 'd2', ?, ?, 'notified', ?)",
            (_iso(), _iso(), _iso()),
        )
        conn.execute(
            """
            INSERT INTO cdkey_settings
              (id, enabled, sources, scan_interval_minutes, mode,
               claim_delay_seconds_min, claim_delay_seconds_max,
               daily_claim_limit, claim_failure_cooldown_minutes,
               dedup_cooldown_hours, risk_acknowledged, created_at, updated_at)
            VALUES (1, 1, 'latest', 2, 'push_only', 3, 9, 5, 60, 24, 0, ?, ?)
            """,
            (_iso(), _iso()),
        )
        conn.execute(
            """
            INSERT INTO cdkey_detections
              (receive_uuid, receive_url, topic_id, topic_url, topic_title,
               source_key, found_in, first_seen_at, last_seen_at, push_status,
               claim_status, created_at, updated_at)
            VALUES
              ('11111111-2222-3333-4444-555555555555',
               'https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555',
               1, 'https://linux.do/t/1', '分享 CDKey', 'latest', 'body',
               ?, ?, 'pushed', 'not_attempted', ?, ?)
            """,
            (_iso(), _iso(), _iso(), _iso()),
        )
        conn.execute(
            "INSERT INTO cdkey_manual_claim_queue (detection_id, queued_at, created_at) VALUES (1, ?, ?)",
            (_iso(), _iso()),
        )
        conn.execute(
            "INSERT INTO cdkey_runs (run_at, task_key, source_key, collector, fetched_count, candidate_count, detected_count, pushed_count, claimed_count, error) VALUES (?, 'cdkey::latest', 'latest', 'api', 30, 1, 1, 1, 0, NULL)",
            (_iso(),),
        )
        conn.execute(
            "INSERT INTO cdkey_claim_events (event_at, detection_id, event_type, source, status, summary, created_at) VALUES (?, 1, 'claimed', 'auto', 'claimed', '领取成功', ?)",
            (_iso(), _iso()),
        )
        conn.commit()
    finally:
        conn.close()


def test_collect_status_reads_existing_db_without_writing(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    _seed_db(db_path)
    before = db_path.stat().st_mtime_ns

    result = collect_status(db_path)

    after = db_path.stat().st_mtime_ns
    assert after == before
    assert result["database"]["read_only"] is True
    assert result["keyword"]["runs_total"] == 1
    assert result["keyword"]["hits_total"] == 2
    assert result["keyword"]["pending_count"] == 1
    assert result["keyword"]["latest_run"]["source_key"] == "latest"
    assert result["cdkey"]["settings"]["enabled"] is True
    assert result["cdkey"]["detections_total"] == 1
    assert result["cdkey"]["manual_claim_queue_count"] == 1
    assert result["cdkey"]["latest_run"]["detected_count"] == 1
    assert result["cdkey"]["claim_events_total"] == 1
    assert result["cdkey"]["latest_claim_event"]["event_type"] == "claimed"


def test_collect_status_extracts_keyword_error_category(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    _seed_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE watch_runs SET error = ? WHERE source_key = 'latest'",
            (
                "source fetch failed for 'latest' "
                "[cloudflare_challenge status=403] Cloudflare challenge response",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    result = collect_status(db_path)

    assert result["keyword"]["health"]["latest_error_category"] == "cloudflare_challenge"


def test_collect_status_handles_missing_cdkey_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "CREATE TABLE watch_runs (id INTEGER PRIMARY KEY, run_at TEXT, source_key TEXT, collector TEXT, fetched_count INTEGER, hit_count INTEGER, notify_count INTEGER, error TEXT)"
        )
        conn.commit()
    finally:
        conn.close()

    result = collect_status(db_path)

    assert result["keyword"]["runs_total"] == 0
    assert result["keyword"]["hits_total"] == 0
    assert result["cdkey"]["settings"]["enabled"] is False
    assert result["cdkey"]["detections_total"] == 0
    assert result["cdkey"]["manual_claim_queue_count"] == 0


def test_collect_status_reports_cadence_and_stale_health(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    profile_path = tmp_path / "web_admin_watch_profile.json"
    _seed_db(db_path)
    profile_path.write_text(
        json.dumps({
            "schema_version": 1,
            "schedule": {
                "scan_interval_minutes": 9,
                "batch_push_interval_minutes": 30,
            },
        }),
        encoding="utf-8",
    )

    result = collect_status(
        db_path,
        profile_path=profile_path,
        observed_at=datetime(2026, 6, 9, 1, 40, 3, tzinfo=timezone.utc),
    )

    assert result["observed_at"] == "2026-06-09T01:40:03+00:00"
    assert result["schedule"]["global_scan_interval_minutes"] == 9
    assert result["keyword"]["health"]["stale"] is True
    assert result["keyword"]["health"]["age_minutes"] == 38
    assert result["keyword"]["health"]["expected_interval_minutes"] == 9
    assert result["keyword"]["health"]["severity"] == "warning"
    assert "keyword_latest_run_stale" in result["keyword"]["health"]["warnings"]
    assert result["cdkey"]["cadence"]["global_scan_interval_minutes"] == 9
    assert result["cdkey"]["cadence"]["effective_min_interval_minutes"] == 9
    assert result["cdkey"]["cadence"]["bounded_by_global_scan"] is True
    assert result["cdkey"]["health"]["stale"] is True
    assert result["cdkey"]["health"]["age_minutes"] == 38
    assert "cdkey_latest_run_stale" in result["cdkey"]["health"]["warnings"]


def test_collect_status_reports_latest_cdkey_candidate_miss_as_info(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "watch.db"
    profile_path = tmp_path / "web_admin_watch_profile.json"
    _seed_db(db_path)
    profile_path.write_text(
        json.dumps({
            "schema_version": 1,
            "schedule": {
                "scan_interval_minutes": 9,
                "batch_push_interval_minutes": 30,
            },
        }),
        encoding="utf-8",
    )
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO cdkey_runs
              (run_at, task_key, source_key, collector, fetched_count,
               candidate_count, detected_count, pushed_count, claimed_count, error)
            VALUES
              (?, 'cdkey::latest', 'latest', 'api', 30, 1, 0, 0, 0, NULL)
            """,
            (datetime(2026, 6, 9, 1, 20, 3, tzinfo=timezone.utc).isoformat(),),
        )
        conn.commit()
    finally:
        conn.close()

    result = collect_status(
        db_path,
        profile_path=profile_path,
        observed_at=datetime(2026, 6, 9, 1, 24, 3, tzinfo=timezone.utc),
        process_rows=[{"pid": 200, "cmd": "python3 -m web_admin.main"}],
    )

    assert result["cdkey"]["health"]["severity"] == "info"
    assert (
        "cdkey_candidates_without_detection"
        in result["cdkey"]["health"]["warnings"]
    )
    assert (
        "cdkey_repeated_candidates_without_detection"
        not in result["cdkey"]["health"]["warnings"]
    )


def test_collect_status_warns_on_repeated_cdkey_candidates_without_detection(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "watch.db"
    profile_path = tmp_path / "web_admin_watch_profile.json"
    _seed_db(db_path)
    profile_path.write_text(
        json.dumps({
            "schema_version": 1,
            "schedule": {
                "scan_interval_minutes": 9,
                "batch_push_interval_minutes": 30,
            },
        }),
        encoding="utf-8",
    )
    base = datetime(2026, 6, 9, 1, 20, 3, tzinfo=timezone.utc)
    conn = sqlite3.connect(db_path)
    try:
        for minute in (0, 1, 2):
            conn.execute(
                """
                INSERT INTO cdkey_runs
                  (run_at, task_key, source_key, collector, fetched_count,
                   candidate_count, detected_count, pushed_count, claimed_count, error)
                VALUES
                  (?, 'cdkey::latest', 'latest', 'api', 30, 1, 0, 0, 0, NULL)
                """,
                ((base + timedelta(minutes=minute)).isoformat(),),
            )
        conn.commit()
    finally:
        conn.close()

    result = collect_status(
        db_path,
        profile_path=profile_path,
        observed_at=datetime(2026, 6, 9, 1, 24, 3, tzinfo=timezone.utc),
        process_rows=[{"pid": 200, "cmd": "python3 -m web_admin.main"}],
    )

    assert result["cdkey"]["health"]["severity"] == "warning"
    assert (
        "cdkey_repeated_candidates_without_detection"
        in result["cdkey"]["health"]["warnings"]
    )


def test_collect_status_uses_source_interval_for_keyword_stale_health(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    profile_path = tmp_path / "web_admin_watch_profile.json"
    sources_path = tmp_path / "web_admin_watch_sources.json"
    _seed_db(db_path)
    profile_path.write_text(
        json.dumps({
            "schema_version": 1,
            "schedule": {
                "scan_interval_minutes": 9,
                "batch_push_interval_minutes": 30,
            },
        }),
        encoding="utf-8",
    )
    sources_path.write_text(
        json.dumps({
            "schema_version": 2,
            "sources": [
                {"raw": "latest", "enabled": True, "interval_minutes": 60},
            ],
        }),
        encoding="utf-8",
    )

    result = collect_status(
        db_path,
        profile_path=profile_path,
        sources_path=sources_path,
        observed_at=datetime(2026, 6, 9, 1, 40, 3, tzinfo=timezone.utc),
    )

    assert result["sources"]["intervals"] == {"latest": 60}
    assert result["keyword"]["health"]["stale"] is False
    assert result["keyword"]["health"]["age_minutes"] == 38
    assert result["keyword"]["health"]["expected_interval_minutes"] == 60
    assert result["keyword"]["health"]["expected_interval_source"] == "source"
    assert result["keyword"]["health"]["basis"] == "latest"
    assert result["keyword"]["health"]["warnings"] == []


def test_collect_status_reports_missing_runtime_process_when_runs_are_stale(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    profile_path = tmp_path / "web_admin_watch_profile.json"
    _seed_db(db_path)
    profile_path.write_text(
        json.dumps({
            "schema_version": 1,
            "schedule": {
                "scan_interval_minutes": 9,
                "batch_push_interval_minutes": 30,
            },
        }),
        encoding="utf-8",
    )

    result = collect_status(
        db_path,
        profile_path=profile_path,
        observed_at=datetime(2026, 6, 9, 1, 40, 3, tzinfo=timezone.utc),
        process_rows=[
            {"pid": 100, "cmd": "python3 scripts/watch_monitor_status.py --db watch.db"},
            {"pid": 101, "cmd": "rg web_admin"},
        ],
    )

    assert result["runtime"]["process"]["checked"] is True
    assert result["runtime"]["process"]["likely_running"] is False
    assert result["runtime"]["process"]["matches"] == []
    assert "runtime_process_not_detected" in result["runtime"]["warnings"]
    assert "runtime_process_not_detected" in result["keyword"]["health"]["warnings"]
    assert "runtime_process_not_detected" in result["cdkey"]["health"]["warnings"]


def test_collect_status_detects_runtime_process_candidate(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    profile_path = tmp_path / "web_admin_watch_profile.json"
    _seed_db(db_path)
    profile_path.write_text(
        json.dumps({
            "schema_version": 1,
            "schedule": {
                "scan_interval_minutes": 9,
                "batch_push_interval_minutes": 30,
            },
        }),
        encoding="utf-8",
    )

    result = collect_status(
        db_path,
        profile_path=profile_path,
        observed_at=datetime(2026, 6, 9, 1, 40, 3, tzinfo=timezone.utc),
        process_rows=[
            {"pid": 200, "cmd": "python3 -m web_admin.main"},
        ],
    )

    assert result["runtime"]["process"]["likely_running"] is True
    assert result["runtime"]["process"]["matches"][0]["pid"] == 200
    assert result["runtime"]["warnings"] == []


def test_collect_status_reports_browser_fallback_missing_dependency(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    profile_path = tmp_path / "web_admin_watch_profile.json"
    _seed_db(db_path)
    profile_path.write_text(
        json.dumps({
            "schema_version": 1,
            "schedule": {
                "scan_interval_minutes": 9,
                "batch_push_interval_minutes": 30,
            },
        }),
        encoding="utf-8",
    )
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO watch_runs
              (run_at, source_key, collector, fetched_count, hit_count, notify_count, error)
            VALUES
              (?, 'latest', 'api', 30, 0, 0, ?)
            """,
            (
                datetime(2026, 6, 9, 1, 10, 3, tzinfo=timezone.utc).isoformat(),
                "Failed to create browser fallback page: No module named 'cloakbrowser'",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    result = collect_status(
        db_path,
        profile_path=profile_path,
        observed_at=datetime(2026, 6, 9, 1, 12, 3, tzinfo=timezone.utc),
        process_rows=[
            {"pid": 200, "cmd": "python3 -m web_admin.main"},
        ],
    )

    assert result["runtime"]["browser_fallback"]["available"] is False
    assert result["runtime"]["browser_fallback"]["reason"] == "missing_dependency"
    assert "cloakbrowser" in result["runtime"]["browser_fallback"]["detail"]
    assert "browser_fallback_unavailable" in result["keyword"]["health"]["warnings"]


def test_collect_status_detects_uvicorn_and_gunicorn_runtime_candidates(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    profile_path = tmp_path / "web_admin_watch_profile.json"
    _seed_db(db_path)
    profile_path.write_text(
        json.dumps({
            "schema_version": 1,
            "schedule": {
                "scan_interval_minutes": 9,
                "batch_push_interval_minutes": 30,
            },
        }),
        encoding="utf-8",
    )

    result = collect_status(
        db_path,
        profile_path=profile_path,
        observed_at=datetime(2026, 6, 9, 1, 40, 3, tzinfo=timezone.utc),
        process_rows=[
            {"pid": 201, "cmd": "python -m uvicorn --factory web_admin.app:create_app"},
            {"pid": 202, "cmd": "uvicorn --factory web_admin.app:create_app"},
            {
                "pid": 203,
                "cmd": "gunicorn -k uvicorn.workers.UvicornWorker web_admin.app:create_app",
            },
        ],
    )

    assert result["runtime"]["process"]["likely_running"] is True
    assert [row["pid"] for row in result["runtime"]["process"]["matches"]] == [
        201,
        202,
        203,
    ]
    assert result["runtime"]["warnings"] == []


def test_collect_status_rejects_missing_db(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        collect_status(tmp_path / "missing.db")


def test_main_prints_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db_path = tmp_path / "watch.db"
    _seed_db(db_path)

    assert main(["--db", str(db_path)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["keyword"]["latest_run"]["fetched_count"] == 30
    assert payload["cdkey"]["settings"]["mode"] == "push_only"


def test_script_entrypoint_prints_json_with_local_imports(tmp_path: Path) -> None:
    db_path = tmp_path / "watch.db"
    profile_path = tmp_path / "web_admin_watch_profile.json"
    _seed_db(db_path)
    profile_path.write_text(
        json.dumps({
            "schema_version": 1,
            "schedule": {
                "scan_interval_minutes": 9,
                "batch_push_interval_minutes": 30,
            },
        }),
        encoding="utf-8",
    )
    repo_root = Path(__file__).resolve().parents[1]

    result = subprocess.run(
        [
            sys.executable,
            "scripts/watch_monitor_status.py",
            "--db",
            str(db_path),
            "--profile",
            str(profile_path),
        ],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )

    payload = json.loads(result.stdout)
    assert payload["schedule"]["global_scan_interval_minutes"] == 9
