# Web Monitor CDKey Infrastructure Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the weeks 3-4 Web monitor slice by making CDKey settings hot-reload safe, claim activity observable, and the CDKey operations page useful for diagnosing scan, claim, queue, and risk states.

**Architecture:** Keep the existing global watch tick and CDKey claim executor model. Add a narrow runtime reload call after CDKey settings writes, persist claim lifecycle events in a new SQLite table, expose those events and manual queue count through focused Web Admin APIs, and render the new operational state on the existing CDKey page.

**Tech Stack:** Python 3, SQLite migrations through `WatchStore`, pytest, FastAPI/Pydantic router tests, React/Vitest, Trellis task artifacts.

---

## Scope Boundary

This plan covers weeks 3-4 from `docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md`.

In scope:

- CDKey settings runtime reload after Web Admin settings updates.
- Persistent CDKey claim events for queued, attempting, final status, and risk-stop activity.
- Manual claim queue count visibility.
- Claim events API.
- CDKey page display of recent scan runs, claim events, queue count, and recent errors.
- Regression script coverage for the new focused tests.
- Trellis task setup, verification, review, and archive.

Out of scope:

- Enabling auto-claim by default.
- Changing claim transport/protocol behavior.
- Independent CDKey scheduler.
- Keyword rule behavior changes.
- Live browser, live scan, live push, or live claim validation.

## File Structure

- Create `.trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening/`
  - PRD, context, verification, archive evidence.

- Create `ai_comment_core/migrations/025_add_cdkey_claim_events.sql`
  - Adds `cdkey_claim_events` for operational telemetry.

- Create `ai_comment_core/migrations/025_add_cdkey_claim_events_rollback.sql`
  - Drops the claim events table and indexes.

- Modify `content_watch/store.py`
  - Adds claim event record/list helpers.
  - Adds manual claim queue count helper.
  - Records a queued event when a manual claim is newly enqueued.

- Modify `content_watch/tests/test_cdkey_store.py`
  - Covers claim event persistence and manual queue count.

- Modify `watch_runtime/cdkey_tick.py`
  - Records `attempting`, final claim status, and `risk_stop` events.

- Modify `watch_runtime/tests/test_cdkey_tick.py`
  - Covers claim event writes for manual queue, auto claim, failure, and risk stop.

- Modify `web_admin/routers/watch.py`
  - Calls `assembly.reload_runtime()` after CDKey settings save.
  - Adds claim event and operational summary response models.
  - Adds `GET /watch/cdkey/claim-events` and `GET /watch/cdkey/summary`.

- Modify `web_admin/tests/test_watch_api.py`
  - Covers runtime reload on CDKey settings update.
  - Covers claim events and summary APIs.

- Modify `web_admin/frontend/src/types/cdkey.ts`
  - Adds `CDKeyClaimEvent` and `CDKeySummary`.

- Modify `web_admin/frontend/src/pages/CDKeyPage.tsx`
  - Loads summary and claim events.
  - Displays queue count, latest scan error, latest claim event, scan run rows, and claim event rows.

- Modify `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`
  - Covers the new operational fields.

- Modify `scripts/watch_monitor_status.py`
  - Adds claim event count and latest claim event to the read-only snapshot.

- Modify `tests/test_watch_monitor_status.py`
  - Covers read-only claim event reporting.

- Modify `scripts/check_web_monitor.py`
  - Adds focused CDKey infrastructure tests.

- Modify `tests/test_check_web_monitor.py`
  - Asserts the focused regression command includes the new tests.

## Task 1: Trellis Execution Task

**Files:**
- Create: `.trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening/prd.md`
- Modify: `.trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening/implement.jsonl`
- Modify: `.trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening/check.jsonl`

- [x] **Step 1: Create and start the Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Web monitor CDKey infrastructure hardening" --slug web-monitor-cdkey-infrastructure-hardening
python3 ./.trellis/scripts/task.py start 06-09-web-monitor-cdkey-infrastructure-hardening
```

Expected:

```text
.trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening
```

- [x] **Step 2: Write the task PRD**

Create `.trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening/prd.md`:

```markdown
# Web Monitor CDKey Infrastructure Hardening

## Objective

Implement weeks 3-4 of the Web Monitor Long-Term Optimization Design:

- reload runtime safely after CDKey settings changes;
- persist claim lifecycle telemetry;
- expose queue, scan, claim, and risk-state diagnostics to operators;
- keep auto-claim gated and disabled by default.

## Scope

In scope:

- CDKey settings runtime reload after save;
- `cdkey_claim_events` migration and store helpers;
- claim tick event recording;
- claim events and CDKey summary API endpoints;
- CDKey page operational state display;
- focused regression command update;
- verification, review, and archive.

Out of scope:

- independent CDKey scheduler;
- claim protocol or transport changes;
- auto-claim default enablement;
- keyword monitor behavior changes;
- live scan, push, browser, or claim validation.

## Acceptance Criteria

- `PUT /watch/cdkey/settings` rebuilds the runtime after a successful save.
- Claim lifecycle events are persisted for manual queued, attempting, final status, and risk-stop outcomes.
- Operators can query recent claim events and manual queue count from Web Admin APIs.
- CDKey page shows queue count, latest scan error, latest claim event, recent scan runs, and recent claim events.
- Read-only status snapshot reports claim event count and latest event without writing to the database.
- Focused regression command includes the new CDKey infrastructure tests.
- Auto-claim remains gated by `enabled=true`, `mode=auto_claim`, and `risk_acknowledged=true`.
- `python3 scripts/check_web_monitor.py` passes.
```

- [x] **Step 3: Add Trellis context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-cdkey-infrastructure-hardening implement docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md "Approved long-term Web monitor design"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-cdkey-infrastructure-hardening implement docs/superpowers/plans/2026-06-09-web-monitor-cdkey-infrastructure-hardening.md "Weeks 3-4 implementation plan"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-cdkey-infrastructure-hardening check docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md "Design scope and acceptance criteria"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-cdkey-infrastructure-hardening check docs/superpowers/plans/2026-06-09-web-monitor-cdkey-infrastructure-hardening.md "Plan checklist for verification"
```

Expected: each command prints an added-file message.

- [x] **Step 4: Validate the task**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-09-web-monitor-cdkey-infrastructure-hardening
```

Expected:

```text
✓ All validations passed
```

- [x] **Step 5: Commit task setup**

Run:

```bash
git add .trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening
git commit -m "chore(task): start cdkey infrastructure hardening"
```

Expected: commit succeeds.

## Task 2: Runtime Reload After CDKey Settings Save

**Files:**
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `web_admin/routers/watch.py`

- [x] **Step 1: Write the failing API test**

Add this test to `TestCDKeyAPI` in `web_admin/tests/test_watch_api.py`:

```python
def test_update_cdkey_settings_reloads_runtime_after_save(
    self, client, operator_token, mock_assembly
):
    store = mock_assembly.store.return_value
    store.save_cdkey_settings.return_value = {
        "enabled": True,
        "sources": "latest",
        "scan_interval_minutes": 2,
        "mode": "push_only",
        "claim_delay_seconds_min": 3,
        "claim_delay_seconds_max": 9,
        "claim_failure_cooldown_minutes": 60,
        "daily_claim_limit": 5,
        "dedup_cooldown_hours": 24,
        "risk_acknowledged": False,
    }

    resp = client.put(
        "/watch/cdkey/settings",
        json={"enabled": True},
        headers=_auth(operator_token),
    )

    assert resp.status_code == 200
    mock_assembly.reload_runtime.assert_called_once()
```

- [x] **Step 2: Run test to verify RED**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_update_cdkey_settings_reloads_runtime_after_save -q
```

Expected: fails because `reload_runtime` is not called.

- [x] **Step 3: Implement runtime reload**

Change `update_cdkey_settings()` in `web_admin/routers/watch.py` so the successful save path is:

```python
    try:
        saved = store.save_cdkey_settings(payload)
        assembly.reload_runtime()
        return _with_cdkey_cadence(assembly, saved)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
```

- [x] **Step 4: Run tests to verify GREEN**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_update_cdkey_settings_reloads_runtime_after_save web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_update_cdkey_settings_as_operator web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_update_cdkey_settings_rejects_auto_claim_without_risk_ack -q
```

Expected: all selected tests pass.

- [x] **Step 5: Commit**

Run:

```bash
git add web_admin/tests/test_watch_api.py web_admin/routers/watch.py
git commit -m "fix(cdkey): reload runtime after settings updates"
```

Expected: commit succeeds.

## Task 3: Claim Events Store, Tick, API, and Snapshot

**Files:**
- Create: `ai_comment_core/migrations/025_add_cdkey_claim_events.sql`
- Create: `ai_comment_core/migrations/025_add_cdkey_claim_events_rollback.sql`
- Modify: `content_watch/store.py`
- Modify: `content_watch/tests/test_cdkey_store.py`
- Modify: `watch_runtime/cdkey_tick.py`
- Modify: `watch_runtime/tests/test_cdkey_tick.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `scripts/watch_monitor_status.py`
- Modify: `tests/test_watch_monitor_status.py`

- [x] **Step 1: Write failing store tests**

Add these tests to `content_watch/tests/test_cdkey_store.py`:

```python
class TestCDKeyClaimEvents(_CDKeyStoreCase):
    def test_record_and_list_recent_claim_events(self) -> None:
        detection_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="66666666-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/66666666-2222-3333-4444-555555555555",
            topic_id=6,
            topic_url="https://linux.do/t/6",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )

        self.store.record_cdkey_claim_event(
            detection_id=detection_id,
            event_type="attempting",
            event_at=_utc(11),
            source="auto",
            status="claim_pending",
            summary="attempting",
        )
        self.store.record_cdkey_claim_event(
            detection_id=detection_id,
            event_type="claimed",
            event_at=_utc(12),
            source="auto",
            status="claimed",
            summary="领取成功",
        )

        rows = self.store.list_recent_cdkey_claim_events(limit=10)

        self.assertEqual([row["event_type"] for row in rows], ["claimed", "attempting"])
        self.assertEqual(rows[0]["detection_id"], detection_id)
        self.assertEqual(rows[0]["receive_uuid"], "66666666-2222-3333-4444-555555555555")
        self.assertEqual(rows[0]["topic_title"], "CDKey")
        self.assertEqual(rows[0]["status"], "claimed")
        self.assertEqual(rows[0]["summary"], "领取成功")

    def test_manual_claim_queue_count(self) -> None:
        self.assertEqual(self.store.count_cdkey_manual_claim_queue(), 0)
        self.store.enqueue_cdkey_manual_claim(1)
        self.assertEqual(self.store.count_cdkey_manual_claim_queue(), 1)
```

- [x] **Step 2: Run store tests to verify RED**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py::TestCDKeyClaimEvents -q
```

Expected: fails because `record_cdkey_claim_event`, `list_recent_cdkey_claim_events`, and `count_cdkey_manual_claim_queue` do not exist.

- [x] **Step 3: Add migration and store helpers**

Create `ai_comment_core/migrations/025_add_cdkey_claim_events.sql`:

```sql
-- Migration: 025_add_cdkey_claim_events.sql
-- Description: Persist CDKey claim lifecycle events for operator diagnostics.

CREATE TABLE IF NOT EXISTS cdkey_claim_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_at TEXT NOT NULL,
  detection_id INTEGER,
  event_type TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'auto' CHECK (source IN ('auto','manual','system')),
  status TEXT,
  summary TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cdkey_claim_events_event_at
  ON cdkey_claim_events(event_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_claim_events_detection
  ON cdkey_claim_events(detection_id, event_at DESC);
```

Create `ai_comment_core/migrations/025_add_cdkey_claim_events_rollback.sql`:

```sql
-- Rollback: 025_add_cdkey_claim_events.sql

DROP INDEX IF EXISTS idx_cdkey_claim_events_detection;
DROP INDEX IF EXISTS idx_cdkey_claim_events_event_at;
DROP TABLE IF EXISTS cdkey_claim_events;
```

Add these methods to `WatchStore` in `content_watch/store.py` near the CDKey monitor methods:

```python
    def record_cdkey_claim_event(
        self,
        *,
        detection_id: Optional[int],
        event_type: str,
        event_at: datetime,
        source: str = "auto",
        status: Optional[str] = None,
        summary: str = "",
    ) -> int:
        if source not in {"auto", "manual", "system"}:
            raise WatchStoreError(f"invalid cdkey claim event source: {source!r}")
        when = _iso(event_at)
        with self._txn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO cdkey_claim_events
                  (event_at, detection_id, event_type, source, status, summary, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    when,
                    int(detection_id) if detection_id is not None else None,
                    str(event_type),
                    source,
                    status,
                    str(summary or ""),
                    when,
                ),
            )
        return int(cursor.lastrowid)

    def list_recent_cdkey_claim_events(self, *, limit: int = 20) -> list[dict]:
        if limit <= 0:
            return []
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT e.*,
                       d.receive_uuid,
                       d.receive_url,
                       d.topic_title,
                       d.topic_url
                  FROM cdkey_claim_events e
             LEFT JOIN cdkey_detections d ON d.id = e.detection_id
              ORDER BY e.event_at DESC, e.id DESC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(row) for row in rows]

    def count_cdkey_manual_claim_queue(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS count FROM cdkey_manual_claim_queue"
            ).fetchone()
        return int(row["count"] or 0) if row else 0
```

Update `enqueue_cdkey_manual_claim()` so a newly queued manual claim records an event:

```python
        queued = cursor.rowcount > 0
        if queued:
            self.record_cdkey_claim_event(
                detection_id=int(detection_id),
                event_type="queued",
                event_at=datetime.fromisoformat(now),
                source="manual",
                status="queued",
                summary="manual claim queued",
            )
        return queued
```

- [x] **Step 4: Run store tests to verify GREEN**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py::TestCDKeyClaimEvents content_watch/tests/test_cdkey_store.py::TestCDKeyManualQueue -q
```

Expected: all selected tests pass.

- [x] **Step 5: Write failing tick tests**

In `watch_runtime/tests/test_cdkey_tick.py`, extend `_ClaimStore` with:

```python
        self.claim_events: list[dict] = []

    def record_cdkey_claim_event(self, **kwargs):
        self.claim_events.append(kwargs)
        return len(self.claim_events)
```

Add this assertion to `test_cdkey_claim_tick_uses_executor_when_enabled` after `claim_updates`:

```python
    assert [event["event_type"] for event in store.claim_events] == ["attempting", "claimed"]
    assert store.claim_events[-1]["status"] == "claimed"
```

Add this assertion to `test_cdkey_claim_tick_records_executor_failure`:

```python
    assert [event["event_type"] for event in store.claim_events] == ["attempting", "claim_failed"]
    assert store.claim_events[-1]["summary"] == "claim boom"
```

Add this assertion to `test_cdkey_claim_tick_stops_current_run_after_risk_control`:

```python
    assert store.claim_events[-1]["event_type"] == "risk_stop"
    assert store.claim_events[-1]["status"] == "blocked_by_risk_control"
```

- [x] **Step 6: Run tick tests to verify RED**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_uses_executor_when_enabled watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_records_executor_failure watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_stops_current_run_after_risk_control -q
```

Expected: fails because `run_cdkey_claim_tick()` does not record claim events.

- [x] **Step 7: Implement tick event recording**

In `watch_runtime/cdkey_tick.py`, add a helper:

```python
def _record_claim_event(
    *,
    store: Any,
    detection: Mapping[str, Any],
    event_type: str,
    now: datetime,
    source: str,
    status: str,
    summary: str,
) -> None:
    recorder = getattr(store, "record_cdkey_claim_event", None)
    if recorder is None:
        return
    recorder(
        detection_id=int(detection["id"]),
        event_type=event_type,
        event_at=now,
        source=source,
        status=status,
        summary=summary,
    )
```

Call it in `_attempt_claim()` before and after the executor call. Add a `source: str = "auto"` argument to `_attempt_claim()` and pass `source="manual"` from the manual queue branch:

```python
    _record_claim_event(
        store=store,
        detection=detection,
        event_type="attempting",
        now=now,
        source=source,
        status="claim_pending",
        summary="attempting",
    )
```

After the final `mark_cdkey_claim_status(...)`, call:

```python
    _record_claim_event(
        store=store,
        detection=detection,
        event_type=status,
        now=now,
        source=source,
        status=status,
        summary=summary,
    )
```

When `status == "blocked_by_risk_control"` stops the current run, record:

```python
            store.record_cdkey_claim_event(
                detection_id=int(detection["id"]),
                event_type="risk_stop",
                event_at=anchor,
                source="system",
                status="blocked_by_risk_control",
                summary="stopped current claim run after risk-control block",
            )
```

- [x] **Step 8: Run tick tests to verify GREEN**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_uses_executor_when_enabled watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_records_executor_failure watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_stops_current_run_after_risk_control watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_claims_manual_queue_even_in_push_only_mode -q
```

Expected: all selected tests pass.

- [x] **Step 9: Write failing API and snapshot tests**

Add to `TestCDKeyAPI` in `web_admin/tests/test_watch_api.py`:

```python
def test_list_cdkey_claim_events_as_viewer(self, client, viewer_token, mock_assembly):
    store = mock_assembly.store.return_value
    store.list_recent_cdkey_claim_events.return_value = [{
        "id": 1,
        "event_at": "2026-06-09T01:00:00+00:00",
        "detection_id": 1,
        "event_type": "blocked_by_risk_control",
        "source": "auto",
        "status": "blocked_by_risk_control",
        "summary": "登录或风控拦截",
        "receive_uuid": "11111111-2222-3333-4444-555555555555",
        "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
        "topic_title": "分享 CDKey",
        "topic_url": "https://linux.do/t/1",
    }]

    resp = client.get("/watch/cdkey/claim-events", headers=_auth(viewer_token))

    assert resp.status_code == 200
    assert resp.json()[0]["event_type"] == "blocked_by_risk_control"
    assert resp.json()[0]["topic_title"] == "分享 CDKey"
    store.list_recent_cdkey_claim_events.assert_called_once_with(limit=20)

def test_get_cdkey_summary_as_viewer(self, client, viewer_token, mock_assembly):
    store = mock_assembly.store.return_value
    store.count_cdkey_manual_claim_queue.return_value = 2
    store.list_recent_cdkey_runs.return_value = [{
        "run_at": "2026-06-09T01:00:00+00:00",
        "task_key": "cdkey::latest",
        "source_key": "latest",
        "collector": "api",
        "fetched_count": 30,
        "candidate_count": 1,
        "detected_count": 1,
        "pushed_count": 1,
        "claimed_count": 0,
        "error": "scan boom",
    }]
    store.list_recent_cdkey_claim_events.return_value = [{
        "id": 1,
        "event_at": "2026-06-09T01:10:00+00:00",
        "detection_id": 1,
        "event_type": "risk_stop",
        "source": "system",
        "status": "blocked_by_risk_control",
        "summary": "stopped current claim run after risk-control block",
        "receive_uuid": None,
        "receive_url": None,
        "topic_title": None,
        "topic_url": None,
    }]

    resp = client.get("/watch/cdkey/summary", headers=_auth(viewer_token))

    assert resp.status_code == 200
    assert resp.json()["manual_claim_queue_count"] == 2
    assert resp.json()["latest_scan_error"] == "scan boom"
    assert resp.json()["latest_claim_event"]["event_type"] == "risk_stop"
```

Update `tests/test_watch_monitor_status.py` seed DB with:

```sql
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
```

and insert:

```python
        conn.execute(
            "INSERT INTO cdkey_claim_events (event_at, detection_id, event_type, source, status, summary, created_at) VALUES (?, 1, 'claimed', 'auto', 'claimed', '领取成功', ?)",
            (_iso(), _iso()),
        )
```

Then assert:

```python
    assert result["cdkey"]["claim_events_total"] == 1
    assert result["cdkey"]["latest_claim_event"]["event_type"] == "claimed"
```

- [x] **Step 10: Run API and snapshot tests to verify RED**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_list_cdkey_claim_events_as_viewer web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_get_cdkey_summary_as_viewer tests/test_watch_monitor_status.py::test_collect_status_reads_existing_db_without_writing -q
```

Expected: fails because the new API routes and snapshot fields are missing.

- [x] **Step 11: Implement API and snapshot**

In `web_admin/routers/watch.py`, add response models:

```python
class CDKeyClaimEventResponse(BaseModel):
    id: int
    event_at: str
    detection_id: int | None = None
    event_type: str
    source: str
    status: str | None = None
    summary: str | None = None
    receive_uuid: str | None = None
    receive_url: str | None = None
    topic_title: str | None = None
    topic_url: str | None = None


class CDKeySummaryResponse(BaseModel):
    manual_claim_queue_count: int
    latest_scan_error: str | None = None
    latest_claim_event: CDKeyClaimEventResponse | None = None
```

Add routes:

```python
@router.get("/cdkey/claim-events", response_model=list[CDKeyClaimEventResponse])
def list_cdkey_claim_events(
    request: Request,
    user: User = Depends(_read_dep),
    limit: int = Query(20, ge=1, le=100),
):
    assembly = _get_assembly(request)
    return assembly.store().list_recent_cdkey_claim_events(limit=limit)


@router.get("/cdkey/summary", response_model=CDKeySummaryResponse)
def get_cdkey_summary(request: Request, user: User = Depends(_read_dep)):
    assembly = _get_assembly(request)
    store = assembly.store()
    runs = store.list_recent_cdkey_runs(limit=1)
    events = store.list_recent_cdkey_claim_events(limit=1)
    latest_scan_error = runs[0].get("error") if runs else None
    return {
        "manual_claim_queue_count": store.count_cdkey_manual_claim_queue(),
        "latest_scan_error": latest_scan_error,
        "latest_claim_event": events[0] if events else None,
    }
```

In `scripts/watch_monitor_status.py`, add:

```python
        latest_claim_event = _latest_row(
            conn,
            "cdkey_claim_events",
            "event_at DESC, id DESC",
        )
```

and under `cdkey`:

```python
                "claim_events_total": _count(conn, "cdkey_claim_events"),
                "latest_claim_event": latest_claim_event,
```

- [x] **Step 12: Run API and snapshot tests to verify GREEN**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_list_cdkey_claim_events_as_viewer web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_get_cdkey_summary_as_viewer tests/test_watch_monitor_status.py -q
```

Expected: all selected tests pass.

- [x] **Step 13: Commit**

Run:

```bash
git add ai_comment_core/migrations/025_add_cdkey_claim_events.sql ai_comment_core/migrations/025_add_cdkey_claim_events_rollback.sql content_watch/store.py content_watch/tests/test_cdkey_store.py watch_runtime/cdkey_tick.py watch_runtime/tests/test_cdkey_tick.py web_admin/routers/watch.py web_admin/tests/test_watch_api.py scripts/watch_monitor_status.py tests/test_watch_monitor_status.py
git commit -m "feat(cdkey): record claim telemetry"
```

Expected: commit succeeds.

## Task 4: CDKey Operations Page

**Files:**
- Modify: `web_admin/frontend/src/types/cdkey.ts`
- Modify: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`

- [x] **Step 1: Write failing frontend test**

In `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`, update the default mocks so:

```typescript
if (url === '/watch/cdkey/summary') {
  return Promise.resolve({
    manual_claim_queue_count: 1,
    latest_scan_error: 'scan boom',
    latest_claim_event: {
      id: 1,
      event_at: '2026-06-09T01:10:00+00:00',
      detection_id: 1,
      event_type: 'risk_stop',
      source: 'system',
      status: 'blocked_by_risk_control',
      summary: 'stopped current claim run after risk-control block',
      receive_uuid: null,
      receive_url: null,
      topic_title: null,
      topic_url: null,
    },
  });
}
if (url === '/watch/cdkey/claim-events') {
  return Promise.resolve([{
    id: 2,
    event_at: '2026-06-09T01:11:00+00:00',
    detection_id: 1,
    event_type: 'claimed',
    source: 'auto',
    status: 'claimed',
    summary: '领取成功',
    receive_uuid: '11111111-2222-3333-4444-555555555555',
    receive_url: 'https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555',
    topic_title: '分享 CDKey',
    topic_url: 'https://linux.do/t/1',
  }]);
}
```

Add assertions to `renders settings and history`:

```typescript
expect(screen.getByText('待处理领取')).toBeInTheDocument();
expect(screen.getByText('1 个')).toBeInTheDocument();
expect(screen.getByText('scan boom')).toBeInTheDocument();
expect(screen.getByText('最近扫描')).toBeInTheDocument();
expect(screen.getByText('最近领取事件')).toBeInTheDocument();
expect(screen.getByText('领取成功')).toBeInTheDocument();
```

- [x] **Step 2: Run frontend test to verify RED**

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

Expected: fails because the page does not call summary/claim-events or render those labels.

- [x] **Step 3: Implement frontend types and display**

In `web_admin/frontend/src/types/cdkey.ts`, add:

```typescript
export interface CDKeyClaimEvent {
  id: number;
  event_at: string;
  detection_id: number | null;
  event_type: string;
  source: string;
  status: string | null;
  summary: string | null;
  receive_uuid: string | null;
  receive_url: string | null;
  topic_title: string | null;
  topic_url: string | null;
}

export interface CDKeySummary {
  manual_claim_queue_count: number;
  latest_scan_error: string | null;
  latest_claim_event: CDKeyClaimEvent | null;
}
```

In `CDKeyPage.tsx`, load:

```typescript
api.get<CDKeySummary>('/watch/cdkey/summary')
api.get<CDKeyClaimEvent[]>('/watch/cdkey/claim-events')
```

Render:

```tsx
<div className="status-detail__row">
  <span className="status-detail__label">待处理领取</span>
  <span>{summary.manual_claim_queue_count} 个</span>
</div>
<div className="status-detail__row">
  <span className="status-detail__label">最近扫描错误</span>
  <span>{summary.latest_scan_error || '--'}</span>
</div>
<div className="status-detail__row">
  <span className="status-detail__label">最近领取事件</span>
  <span>{summary.latest_claim_event ? statusLabel(summary.latest_claim_event.status || summary.latest_claim_event.event_type) : '--'}</span>
</div>
```

Add compact tables for recent scan runs and claim events below the config section.

- [x] **Step 4: Run frontend test to verify GREEN**

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

Expected: all CDKey page tests pass.

- [x] **Step 5: Commit**

Run:

```bash
git add web_admin/frontend/src/types/cdkey.ts web_admin/frontend/src/pages/CDKeyPage.tsx web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx
git commit -m "feat(cdkey): show operations telemetry"
```

Expected: commit succeeds.

## Task 5: Focused Regression Command

**Files:**
- Modify: `scripts/check_web_monitor.py`
- Modify: `tests/test_check_web_monitor.py`

- [x] **Step 1: Write failing regression command test**

Update `tests/test_check_web_monitor.py` so `build_commands("python3")` includes these commands before the broader suites:

```python
["python3", "-m", "pytest", "content_watch/tests/test_cdkey_store.py", "-q"],
["python3", "-m", "pytest", "watch_runtime/tests/test_cdkey_tick.py", "-q"],
```

- [x] **Step 2: Run test to verify RED**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected: fails because the command list is missing the new focused tests.

- [x] **Step 3: Update regression command**

Modify `scripts/check_web_monitor.py` so `build_commands()` includes:

```python
        [python_executable, "-m", "pytest", "content_watch/tests/test_cdkey_store.py", "-q"],
        [python_executable, "-m", "pytest", "watch_runtime/tests/test_cdkey_tick.py", "-q"],
```

- [x] **Step 4: Run test to verify GREEN**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected: passes.

- [x] **Step 5: Commit**

Run:

```bash
git add scripts/check_web_monitor.py tests/test_check_web_monitor.py
git commit -m "test(cdkey): include infrastructure checks"
```

Expected: commit succeeds.

## Task 6: Verification, Review, and Archive

**Files:**
- Create: `.trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening/research/verification.md`
- Modify: `docs/superpowers/plans/2026-06-09-web-monitor-cdkey-infrastructure-hardening.md`
- Archive: `.trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening`

- [x] **Step 1: Run focused backend tests**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py watch_runtime/tests/test_cdkey_tick.py tests/test_watch_monitor_status.py tests/test_check_web_monitor.py -q
pytest web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py -q
```

Expected: all selected tests pass.

- [x] **Step 2: Run full focused regression**

Run:

```bash
python3 scripts/check_web_monitor.py
```

Expected: all command groups pass.

- [x] **Step 3: Run frontend CDKey page test**

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

Expected: all CDKey page tests pass.

- [x] **Step 4: Dispatch check/review subagent**

Ask a check/review subagent to verify:

- runtime reload happens after CDKey settings save;
- auto-claim defaults and risk gates remain unchanged;
- claim events are telemetry only and do not change transport/protocol behavior;
- manual queue count and recent claim events are readable by viewer role;
- CDKey page renders operations telemetry without enabling live claim;
- no runtime DB/cache/artifacts are staged.

Expected: no blocking or important findings.

- [x] **Step 5: Write verification report**

Create `.trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening/research/verification.md` with:

```markdown
# Verification

## Scope

Verified weeks 3-4 CDKey infrastructure hardening:

- runtime reload after CDKey settings updates;
- claim lifecycle telemetry;
- Web Admin operations visibility;
- focused regression coverage;
- no auto-claim default enablement.

## Commands

```bash
pytest content_watch/tests/test_cdkey_store.py watch_runtime/tests/test_cdkey_tick.py tests/test_watch_monitor_status.py tests/test_check_web_monitor.py -q
```

Result:

```text
all selected tests passed
```

```bash
pytest web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py -q
```

Result:

```text
all selected tests passed
```

```bash
python3 scripts/check_web_monitor.py
```

Result:

```text
all command groups passed
```

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

Result:

```text
CDKey page tests passed
```

## Independent Review

- Reviewer: check/review subagent.
- Blocking findings: none.
- Important findings: none.
- Minor findings: addressed or documented.

## Acceptance

- Settings changes cannot leave stale runtime components.
- Claim events and manual queue count are queryable.
- CDKey page shows recent scan and claim operations.
- Auto-claim remains risk gated and disabled by default.
```

- [x] **Step 6: Validate Trellis task and scan for placeholders**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-09-web-monitor-cdkey-infrastructure-hardening
rg "TO""DO|TB""D|FIX""ME|PLACE""HOLDER|待""定|待""补充" docs/superpowers/plans/2026-06-09-web-monitor-cdkey-infrastructure-hardening.md .trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening
git diff --check
```

Expected:

- Trellis validation passes.
- `rg` returns no matches.
- `git diff --check` returns no output.

- [x] **Step 7: Mark plan checklist complete and commit verification**

Change every actual task checklist item in this plan from `- [ ]` to `- [x]`, leaving the header's syntax example unchanged.

Run:

```bash
git add docs/superpowers/plans/2026-06-09-web-monitor-cdkey-infrastructure-hardening.md .trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening/research/verification.md
git commit -m "docs(task): verify cdkey infrastructure hardening"
```

Expected: commit succeeds.

- [x] **Step 8: Archive task**

Run:

```bash
python3 ./.trellis/scripts/task.py archive 06-09-web-monitor-cdkey-infrastructure-hardening --no-commit
python3 ./.trellis/scripts/task.py validate .trellis/tasks/archive/2026-06/06-09-web-monitor-cdkey-infrastructure-hardening
git add .trellis/tasks/06-09-web-monitor-cdkey-infrastructure-hardening .trellis/tasks/archive/2026-06/06-09-web-monitor-cdkey-infrastructure-hardening
git commit -m "chore(task): archive cdkey infrastructure hardening"
```

Expected:

- archive validation passes;
- commit succeeds;
- `git status --short` is clean.
