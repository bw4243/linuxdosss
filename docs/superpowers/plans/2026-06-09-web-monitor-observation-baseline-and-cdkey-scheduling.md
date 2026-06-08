# Web Monitor Observation Baseline and CDKey Scheduling Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the weeks 1-2 Web monitor foundation: a read-only status snapshot, explicit CDKey scheduling semantics, operator documentation, and regression coverage without changing scan behavior.

**Architecture:** Add a small read-only CLI that inspects the Web monitor SQLite database through read-only SQLite connections and never starts watch runtime callbacks. Add a pure scheduling helper that explains effective CDKey cadence from global watch scan interval and CDKey settings, then surface that explanation through the CDKey API/page and docs. Keep all behavior observational; do not introduce a separate scheduler in this slice.

**Tech Stack:** Python 3, argparse, sqlite3 read-only URI connections, pytest, FastAPI/Pydantic router tests, React/Vitest for CDKey UI copy, Trellis task artifacts.

---

## Scope Boundary

This plan covers only weeks 1-2 from `docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md`.

In scope:

- Read-only status snapshot command.
- CDKey scheduling semantics helper and UI/API visibility.
- Observation report template and runbook.
- Focused regression coverage.
- Trellis task setup and archive.

Out of scope:

- CDKey auto-claim enablement.
- Independent CDKey timer implementation.
- Keyword rule changes.
- Web Admin platform expansion.
- Live scan, live claim, or browser validation.

## File Structure

- Create `scripts/watch_monitor_status.py`
  - Read-only CLI and importable `collect_status()` function.
  - Uses SQLite URI `mode=ro`.
  - Emits JSON summary of keyword and CDKey monitor state.

- Create `tests/test_watch_monitor_status.py`
  - Unit tests for read-only behavior, missing tables, and JSON output.

- Create `watch_runtime/cdkey_schedule.py`
  - Pure helper for CDKey effective cadence explanation.
  - No store, network, runtime, or GUI dependencies.

- Create `watch_runtime/tests/test_cdkey_schedule.py`
  - Unit tests for scheduling semantics.

- Modify `web_admin/routers/watch.py`
  - Extend `CDKeySettingsResponse` with scheduling explanation fields.
  - Populate those fields from watch profile and CDKey settings.

- Modify `web_admin/tests/test_watch_api.py`
  - Cover new CDKey scheduling fields.

- Modify `web_admin/frontend/src/types/cdkey.ts`
  - Add scheduling explanation fields.

- Modify `web_admin/frontend/src/pages/CDKeyPage.tsx`
  - Display configured interval, effective minimum interval, and cadence note.

- Modify `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`
  - Cover the new scheduling note.

- Create `docs/web_monitor_observation_runbook.md`
  - Operator steps for read-only observation and CDKey scheduling interpretation.

- Create `docs/web_monitor_observation_report_template.md`
  - Weekly observation report template.

- Modify `scripts/check_web_monitor.py`
  - Add focused tests for the new CLI and schedule helper.

- Modify `tests/test_check_web_monitor.py`
  - Assert the regression command includes the new tests.

## Task 1: Trellis Execution Task

**Files:**
- Create: `.trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling/prd.md`
- Modify: `.trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling/implement.jsonl`
- Modify: `.trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling/check.jsonl`

- [x] **Step 1: Create and start the Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Web monitor observation baseline and CDKey scheduling" --slug web-monitor-observation-baseline-cdkey-scheduling
python3 ./.trellis/scripts/task.py start 06-09-web-monitor-observation-baseline-cdkey-scheduling
```

Expected:

```text
.trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling
```

- [x] **Step 2: Write the task PRD**

Create `.trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling/prd.md` with:

```markdown
# Web Monitor Observation Baseline and CDKey Scheduling

## Objective

Implement weeks 1-2 of the Web Monitor Long-Term Optimization Design:

- provide a read-only status snapshot for keyword and CDKey monitoring;
- make CDKey effective scheduling semantics visible to operators;
- document the weekly observation workflow;
- keep runtime scan behavior unchanged.

## Scope

In scope:

- `scripts/watch_monitor_status.py`
- `watch_runtime/cdkey_schedule.py`
- CDKey settings API response scheduling explanation
- CDKey page scheduling note
- observation runbook and report template
- focused regression command update

Out of scope:

- independent CDKey timer
- auto-claim behavior changes
- keyword rule behavior changes
- live scan or browser validation

## Acceptance Criteria

- The status CLI reads SQLite in read-only mode and does not create or migrate a database.
- The CLI reports keyword runs, hits, pending hits, CDKey settings, CDKey detections, CDKey runs, manual claim queue count, and latest errors.
- CDKey settings API includes configured interval, global scan interval, effective minimum interval, and a human-readable cadence note.
- CDKey page displays the cadence note.
- Operator docs explain how to run read-only observation without triggering a scan.
- Focused regression command includes the new backend tests.
- `python3 scripts/check_web_monitor.py` passes.
```

- [x] **Step 3: Add Trellis context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-observation-baseline-cdkey-scheduling implement docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md "Approved long-term Web monitor design"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-observation-baseline-cdkey-scheduling implement docs/superpowers/plans/2026-06-09-web-monitor-observation-baseline-and-cdkey-scheduling.md "Weeks 1-2 implementation plan"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-observation-baseline-cdkey-scheduling check docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md "Design acceptance criteria and scope boundaries"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-observation-baseline-cdkey-scheduling check docs/superpowers/plans/2026-06-09-web-monitor-observation-baseline-and-cdkey-scheduling.md "Plan checklist for verification"
```

Expected:

```text
Added file: docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md
Added file: docs/superpowers/plans/2026-06-09-web-monitor-observation-baseline-and-cdkey-scheduling.md
```

- [x] **Step 4: Validate the task**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-09-web-monitor-observation-baseline-cdkey-scheduling
```

Expected:

```text
✓ All validations passed
```

- [x] **Step 5: Commit task setup**

Run:

```bash
git add .trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling
git commit -m "chore(task): start web monitor observation baseline"
```

Expected: commit succeeds.

## Task 2: Read-Only Status Snapshot CLI

**Files:**
- Create: `scripts/watch_monitor_status.py`
- Create: `tests/test_watch_monitor_status.py`

- [x] **Step 1: Write the failing tests**

Create `tests/test_watch_monitor_status.py`:

```python
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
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
```

- [x] **Step 2: Run tests to verify RED**

Run:

```bash
pytest tests/test_watch_monitor_status.py -q
```

Expected:

```text
ModuleNotFoundError: No module named 'scripts.watch_monitor_status'
```

- [x] **Step 3: Implement the CLI**

Create `scripts/watch_monitor_status.py`:

```python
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


def _count(conn: sqlite3.Connection, table: str, where: str = "", params: tuple[Any, ...] = ()) -> int:
    if not _table_exists(conn, table):
        return 0
    suffix = f" WHERE {where}" if where else ""
    row = conn.execute(f"SELECT COUNT(*) AS count FROM {table}{suffix}", params).fetchone()
    return int(row["count"] or 0) if row else 0


def _row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _latest_row(conn: sqlite3.Connection, table: str, order_by: str) -> dict[str, Any] | None:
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
        latest_detection = _latest_row(conn, "cdkey_detections", "last_seen_at DESC, id DESC")
        return {
            "database": {
                "path": str(path),
                "read_only": True,
            },
            "keyword": {
                "runs_total": _count(conn, "watch_runs"),
                "hits_total": _count(conn, "watch_hits"),
                "pending_count": _count(conn, "watch_hits", "status = ?", ("pending",)),
                "notified_count": _count(conn, "watch_hits", "status = ?", ("notified",)),
                "skipped_count": _count(conn, "watch_hits", "status = ?", ("skipped",)),
                "latest_run": latest_watch_run,
                "latest_error": latest_watch_run.get("error") if latest_watch_run else None,
            },
            "cdkey": {
                "settings": _cdkey_settings(conn),
                "detections_total": _count(conn, "cdkey_detections"),
                "manual_claim_queue_count": _count(conn, "cdkey_manual_claim_queue"),
                "runs_total": _count(conn, "cdkey_runs"),
                "latest_run": latest_cdkey_run,
                "latest_detection": latest_detection,
                "latest_error": latest_cdkey_run.get("error") if latest_cdkey_run else None,
            },
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Web Admin/watch SQLite DB path")
    args = parser.parse_args(argv)
    payload = collect_status(args.db)
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [x] **Step 4: Run tests to verify GREEN**

Run:

```bash
pytest tests/test_watch_monitor_status.py -q
```

Expected:

```text
4 passed
```

- [x] **Step 5: Commit**

Run:

```bash
git add scripts/watch_monitor_status.py tests/test_watch_monitor_status.py
git commit -m "feat(watch): add read-only monitor status snapshot"
```

Expected: commit succeeds.

## Task 3: CDKey Scheduling Semantics Helper

**Files:**
- Create: `watch_runtime/cdkey_schedule.py`
- Create: `watch_runtime/tests/test_cdkey_schedule.py`

- [x] **Step 1: Write the failing tests**

Create `watch_runtime/tests/test_cdkey_schedule.py`:

```python
from watch_runtime.cdkey_schedule import describe_cdkey_cadence


def test_effective_interval_is_global_scan_when_global_is_slower() -> None:
    result = describe_cdkey_cadence(
        cdkey_scan_interval_minutes=2,
        global_scan_interval_minutes=10,
    )

    assert result["configured_interval_minutes"] == 2
    assert result["global_scan_interval_minutes"] == 10
    assert result["effective_min_interval_minutes"] == 10
    assert result["bounded_by_global_scan"] is True
    assert "全局 watch 扫描周期" in result["cadence_note"]


def test_effective_interval_is_cdkey_interval_when_global_is_faster() -> None:
    result = describe_cdkey_cadence(
        cdkey_scan_interval_minutes=5,
        global_scan_interval_minutes=1,
    )

    assert result["effective_min_interval_minutes"] == 5
    assert result["bounded_by_global_scan"] is False
    assert "CDKey 配置周期" in result["cadence_note"]


def test_invalid_values_are_clamped_to_one_minute() -> None:
    result = describe_cdkey_cadence(
        cdkey_scan_interval_minutes=0,
        global_scan_interval_minutes=-3,
    )

    assert result["configured_interval_minutes"] == 1
    assert result["global_scan_interval_minutes"] == 1
    assert result["effective_min_interval_minutes"] == 1
```

- [x] **Step 2: Run tests to verify RED**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_schedule.py -q
```

Expected:

```text
ModuleNotFoundError: No module named 'watch_runtime.cdkey_schedule'
```

- [x] **Step 3: Implement the helper**

Create `watch_runtime/cdkey_schedule.py`:

```python
"""CDKey scheduling explanation helpers.

The current watch service invokes CDKey scan checks from the global
watch scan tick. CDKey has its own due interval, but the scan cannot
run more frequently than the global tick that calls it.
"""

from __future__ import annotations

from typing import Any


def _minutes(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 1
    return max(1, parsed)


def describe_cdkey_cadence(
    *,
    cdkey_scan_interval_minutes: Any,
    global_scan_interval_minutes: Any,
) -> dict[str, Any]:
    cdkey_interval = _minutes(cdkey_scan_interval_minutes)
    global_interval = _minutes(global_scan_interval_minutes)
    effective = max(cdkey_interval, global_interval)
    bounded = global_interval > cdkey_interval
    if bounded:
        note = (
            f"CDKey 配置周期为 {cdkey_interval} 分钟，但当前由全局 watch 扫描周期 "
            f"{global_interval} 分钟触发，因此实际最短约 {effective} 分钟。"
        )
    else:
        note = (
            f"CDKey 配置周期为 {cdkey_interval} 分钟；全局 watch 扫描周期 "
            f"{global_interval} 分钟不会放慢 CDKey 到期检查，实际最短约 {effective} 分钟。"
        )
    return {
        "configured_interval_minutes": cdkey_interval,
        "global_scan_interval_minutes": global_interval,
        "effective_min_interval_minutes": effective,
        "bounded_by_global_scan": bounded,
        "cadence_note": note,
    }


__all__ = ["describe_cdkey_cadence"]
```

- [x] **Step 4: Run tests to verify GREEN**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_schedule.py -q
```

Expected:

```text
3 passed
```

- [x] **Step 5: Commit**

Run:

```bash
git add watch_runtime/cdkey_schedule.py watch_runtime/tests/test_cdkey_schedule.py
git commit -m "feat(cdkey): describe effective scan cadence"
```

Expected: commit succeeds.

## Task 4: CDKey API and Page Scheduling Visibility

**Files:**
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `web_admin/frontend/src/types/cdkey.ts`
- Modify: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`

- [x] **Step 1: Write the failing backend test**

Modify `web_admin/tests/test_watch_api.py` in `TestWatchAPI.test_get_cdkey_settings_as_viewer` so it asserts the scheduling fields:

```python
        assert resp.json()["configured_interval_minutes"] == 2
        assert resp.json()["global_scan_interval_minutes"] == 10
        assert resp.json()["effective_min_interval_minutes"] == 10
        assert resp.json()["bounded_by_global_scan"] is True
        assert "全局 watch 扫描周期" in resp.json()["cadence_note"]
```

- [x] **Step 2: Run backend test to verify RED**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestWatchAPI::test_get_cdkey_settings_as_viewer -q
```

Expected:

```text
KeyError: 'configured_interval_minutes'
```

- [x] **Step 3: Implement backend fields**

Modify `web_admin/routers/watch.py`:

```python
class CDKeySettingsResponse(BaseModel):
    enabled: bool
    sources: str
    scan_interval_minutes: int
    mode: str
    claim_delay_seconds_min: int
    claim_delay_seconds_max: int
    claim_failure_cooldown_minutes: int
    daily_claim_limit: int
    dedup_cooldown_hours: int
    risk_acknowledged: bool
    configured_interval_minutes: int
    global_scan_interval_minutes: int
    effective_min_interval_minutes: int
    bounded_by_global_scan: bool
    cadence_note: str
```

Replace `get_cdkey_settings()` with:

```python
@router.get("/cdkey/settings", response_model=CDKeySettingsResponse)
def get_cdkey_settings(request: Request, user: User = Depends(_read_dep)):
    assembly = _get_assembly(request)
    settings = dict(assembly.store().get_cdkey_settings())
    try:
        profile = assembly.schedule_load()
        global_scan = profile.schedule.scan_interval_minutes
    except Exception:  # noqa: BLE001 - settings response should remain available
        global_scan = 10
    from watch_runtime.cdkey_schedule import describe_cdkey_cadence

    return {
        **settings,
        **describe_cdkey_cadence(
            cdkey_scan_interval_minutes=settings.get("scan_interval_minutes", 2),
            global_scan_interval_minutes=global_scan,
        ),
    }
```

Also update `update_cdkey_settings()` to return the same enriched shape after save:

```python
        saved = store.save_cdkey_settings(payload)
        try:
            profile = assembly.schedule_load()
            global_scan = profile.schedule.scan_interval_minutes
        except Exception:  # noqa: BLE001
            global_scan = 10
        from watch_runtime.cdkey_schedule import describe_cdkey_cadence

        return {
            **saved,
            **describe_cdkey_cadence(
                cdkey_scan_interval_minutes=saved.get("scan_interval_minutes", 2),
                global_scan_interval_minutes=global_scan,
            ),
        }
```

- [x] **Step 4: Run backend tests to verify GREEN**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestWatchAPI::test_get_cdkey_settings_as_viewer web_admin/tests/test_watch_api.py::TestWatchAPI::test_update_cdkey_settings_as_operator -q
```

Expected:

```text
2 passed
```

- [x] **Step 5: Write failing frontend test**

Modify every mocked CDKey settings object in `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx` to include:

```typescript
          configured_interval_minutes: 2,
          global_scan_interval_minutes: 10,
          effective_min_interval_minutes: 10,
          bounded_by_global_scan: true,
          cadence_note: 'CDKey 配置周期为 2 分钟，但当前由全局 watch 扫描周期 10 分钟触发，因此实际最短约 10 分钟。',
```

Then add this assertion to `renders settings and history`:

```typescript
    expect(screen.getByText(/实际最短约 10 分钟/)).toBeInTheDocument();
```

- [x] **Step 6: Run frontend test to verify RED**

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

Expected:

```text
Unable to find an element with the text: /实际最短约 10 分钟/
```

- [x] **Step 7: Implement frontend display**

Modify `web_admin/frontend/src/types/cdkey.ts`:

```typescript
  configured_interval_minutes: number;
  global_scan_interval_minutes: number;
  effective_min_interval_minutes: number;
  bounded_by_global_scan: boolean;
  cadence_note: string;
```

Modify `web_admin/frontend/src/pages/CDKeyPage.tsx` near the scan interval stat:

```tsx
          <div className="metric-card">
            <small>实际扫描下限</small>
            <span>{settings.effective_min_interval_minutes} 分钟</span>
          </div>
```

Add a compact note near the CDKey scan interval input:

```tsx
              <p className="form-help">{settings.cadence_note}</p>
```

- [x] **Step 8: Run frontend test to verify GREEN**

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

Expected:

```text
5 passed
```

- [x] **Step 9: Commit**

Run:

```bash
git add web_admin/routers/watch.py web_admin/tests/test_watch_api.py web_admin/frontend/src/types/cdkey.ts web_admin/frontend/src/pages/CDKeyPage.tsx web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx
git commit -m "feat(cdkey): surface effective scan cadence"
```

Expected: commit succeeds.

## Task 5: Observation Runbook and Template

**Files:**
- Create: `docs/web_monitor_observation_runbook.md`
- Create: `docs/web_monitor_observation_report_template.md`

- [x] **Step 1: Write the runbook**

Create `docs/web_monitor_observation_runbook.md`:

```markdown
# Web Monitor Observation Runbook

## Purpose

Use this runbook to observe keyword and CDKey monitoring without triggering a Linux.do scan, notification push, browser action, or CDKey claim.

## Read-Only Status

Run:

```bash
python3 scripts/watch_monitor_status.py --db user_data/web_admin.db
```

The command opens SQLite in read-only mode and reports:

- keyword run count and latest run;
- keyword hit counts by state;
- CDKey settings;
- CDKey detection count;
- CDKey manual claim queue count;
- latest CDKey run and error.

## CDKey Scheduling Semantics

CDKey has its own `scan_interval_minutes`, but the current service checks CDKey from the global watch scan tick. The effective shortest interval is:

```text
max(cdkey.scan_interval_minutes, watch.scan_interval_minutes)
```

If CDKey is configured for 2 minutes and global watch scan is 10 minutes, the current effective lower bound is about 10 minutes.

## Weekly Observation Steps

1. Run the read-only status command.
2. Record keyword latest run and hit counts.
3. Record CDKey settings, detections, latest run, queue count, and errors.
4. Do not run live scan unless explicitly approved.
5. Do not enable auto-claim unless the CDKey evidence gate is satisfied.

## Evidence Gate

Move beyond observation only after one of these is true:

- repeated keyword misses or false approvals are documented;
- a real CDKey receive link is detected;
- a live HAR/fixture exists for CDKey claim protocol.
```

- [x] **Step 2: Write the report template**

Create `docs/web_monitor_observation_report_template.md`:

```markdown
# Web Monitor Observation Report

Date:
Observer:
DB path:
Command:

## Keyword State

```text
runs_total=
hits_total=
pending_count=
notified_count=
skipped_count=
latest_run=
latest_error=
```

## CDKey State

```text
enabled=
mode=
configured_interval_minutes=
global_scan_interval_minutes=
effective_min_interval_minutes=
detections_total=
manual_claim_queue_count=
runs_total=
latest_run=
latest_error=
```

## Decisions

- Keyword action:
- CDKey action:
- Auto-claim gate:

## Follow-Up

- Evidence-backed implementation tasks:
- Deferred tasks:
```

- [x] **Step 3: Verify docs render as plain Markdown**

Run:

```bash
rg -n "TO""DO|TB""D|fill in ""details" docs/web_monitor_observation_runbook.md docs/web_monitor_observation_report_template.md
```

Expected: no matches, exit code 1.

- [x] **Step 4: Commit**

Run:

```bash
git add docs/web_monitor_observation_runbook.md docs/web_monitor_observation_report_template.md
git commit -m "docs(watch): add observation runbook"
```

Expected: commit succeeds.

## Task 6: Focused Regression Command

**Files:**
- Modify: `scripts/check_web_monitor.py`
- Modify: `tests/test_check_web_monitor.py`

- [x] **Step 1: Write failing regression command test**

Modify `tests/test_check_web_monitor.py`:

```python
from scripts.check_web_monitor import build_commands


def test_build_commands_lists_keyword_and_cdkey_monitor_suites() -> None:
    commands = build_commands("python3")

    assert commands == [
        ["python3", "-m", "pytest", "tests/test_watch_monitor_status.py", "-q"],
        ["python3", "-m", "pytest", "watch_runtime/tests/test_cdkey_schedule.py", "-q"],
        ["python3", "-m", "pytest", "content_watch/tests", "-q"],
        ["python3", "-m", "pytest", "watch_runtime/tests", "-q"],
        [
            "python3",
            "-m",
            "pytest",
            "web_admin/tests/test_watch_api.py",
            "web_admin/tests/test_settings_api.py",
            "-q",
        ],
    ]
```

- [x] **Step 2: Run test to verify RED**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected:

```text
AssertionError
```

- [x] **Step 3: Update regression command**

Modify `scripts/check_web_monitor.py`:

```python
def build_commands(python_executable: str) -> list[list[str]]:
    return [
        [python_executable, "-m", "pytest", "tests/test_watch_monitor_status.py", "-q"],
        [python_executable, "-m", "pytest", "watch_runtime/tests/test_cdkey_schedule.py", "-q"],
        [python_executable, "-m", "pytest", "content_watch/tests", "-q"],
        [python_executable, "-m", "pytest", "watch_runtime/tests", "-q"],
        [
            python_executable,
            "-m",
            "pytest",
            "web_admin/tests/test_watch_api.py",
            "web_admin/tests/test_settings_api.py",
            "-q",
        ],
    ]
```

- [x] **Step 4: Run test to verify GREEN**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected:

```text
1 passed
```

- [x] **Step 5: Commit**

Run:

```bash
git add scripts/check_web_monitor.py tests/test_check_web_monitor.py
git commit -m "test(watch): include observation baseline checks"
```

Expected: commit succeeds.

## Task 7: Verification, Review, and Archive

**Files:**
- Modify: `.trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling/prd.md`
- Create: `.trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling/research/verification.md`

- [x] **Step 1: Run focused tests**

Run:

```bash
pytest tests/test_watch_monitor_status.py watch_runtime/tests/test_cdkey_schedule.py tests/test_check_web_monitor.py -q
pytest web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py -q
```

Expected:

```text
all selected tests pass
```

- [x] **Step 2: Run full focused regression**

Run:

```bash
python3 scripts/check_web_monitor.py
```

Expected:

```text
content_watch/tests: passed
watch_runtime/tests: passed
web_admin watch/settings API tests: passed
```

- [x] **Step 3: Run frontend CDKey page test**

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

Expected:

```text
5 passed
```

- [x] **Step 4: Dispatch check/review subagent**

Ask a check/review subagent to verify:

- no runtime scheduling behavior changed;
- status CLI is read-only;
- CDKey cadence note matches `max(cdkey_interval, global_scan_interval)`;
- UI/API fields are covered by tests;
- no auto-claim behavior was enabled;
- no runtime DB/cache/artifact files are staged.

Expected: subagent returns no blocking findings.

- [x] **Step 5: Write verification report**

Create `.trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling/research/verification.md` with:

```markdown
# Verification

## Scope

Weeks 1-2 Web monitor observation baseline and CDKey scheduling semantics.

## Commands

```text
pytest tests/test_watch_monitor_status.py watch_runtime/tests/test_cdkey_schedule.py tests/test_check_web_monitor.py -q
pytest web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py -q
python3 scripts/check_web_monitor.py
cd web_admin/frontend && npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

## Results

- Read-only status CLI:
- CDKey scheduling helper:
- API tests:
- Focused regression:
- Frontend CDKey page test:
- Review subagent:

## Decision

Weeks 1-2 slice is complete if all commands pass and review has no blocking findings.
```

- [x] **Step 6: Validate Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-09-web-monitor-observation-baseline-cdkey-scheduling
rg -n "TB""D|TO""DO|implement ""later|fill in ""details|Similar ""to Task|appropriate error ""handling" .trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling docs/web_monitor_observation_runbook.md docs/web_monitor_observation_report_template.md
```

Expected:

```text
✓ All validations passed
```

The `rg` command should return no matches.

- [x] **Step 7: Commit verification**

Run:

```bash
git add .trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling
git commit -m "docs(task): verify web monitor observation baseline"
```

Expected: commit succeeds.

- [x] **Step 8: Archive task**

Run:

```bash
python3 ./.trellis/scripts/task.py archive 06-09-web-monitor-observation-baseline-cdkey-scheduling --no-commit
python3 ./.trellis/scripts/task.py validate .trellis/tasks/archive/2026-06/06-09-web-monitor-observation-baseline-cdkey-scheduling
git add .trellis/tasks/06-09-web-monitor-observation-baseline-cdkey-scheduling .trellis/tasks/archive/2026-06/06-09-web-monitor-observation-baseline-cdkey-scheduling
git commit -m "chore(task): archive web monitor observation baseline"
```

Expected: commit succeeds and `git status --short` is clean.

## Plan Self-Review

- Spec coverage: this plan covers weeks 1-2 only, matching the approved long-term design recommendation.
- TDD coverage: every code-changing task starts with a failing test and red verification.
- Scope boundary: no auto-claim, live scan, independent CDKey timer, or keyword behavior change is included.
- Subagent use: implementation can be performed by task-scoped workers; final verification requires a check/review subagent.
