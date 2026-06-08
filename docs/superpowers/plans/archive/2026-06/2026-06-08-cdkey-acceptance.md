# CDKey Acceptance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete post-implementation acceptance for the CDKey monitor using the real local Web Admin database and runtime while keeping automatic claim disabled.

**Architecture:** The acceptance uses the existing Web Admin startup path to validate migrations, the HTTP API to validate the `/cdkey` UI contract, and a direct `run_cdkey_scan_tick` invocation with an in-memory notifier to validate `push_only` scanning without external push or claim side effects. The real database is backed up before mutation and restored after evidence is captured.

**Tech Stack:** Python 3, SQLite, FastAPI/Uvicorn, curl, existing `watch_runtime` and `content_watch` modules.

---

## Task 1: Baseline and Backup

**Files:**
- Read: `user_data/web_admin.db`
- Create: `user_data/backups/web_admin_before_cdkey_acceptance_20260608_190411.db`

- [x] **Step 1: Verify clean worktree**

Run:

```bash
git status --short
```

Expected: no output.

- [x] **Step 2: Capture current migration baseline**

Run:

```bash
sqlite3 user_data/web_admin.db "SELECT migration_name FROM schema_migrations ORDER BY id DESC LIMIT 3;"
```

Expected: current production-like DB may still be at `023_add_watch_tuning.sql`.

- [x] **Step 3: Back up database**

Run:

```bash
cp user_data/web_admin.db user_data/backups/web_admin_before_cdkey_acceptance_20260608_190411.db
```

Expected: backup file exists.

## Task 2: Web Admin Migration and API Acceptance

**Files:**
- Read/Write during runtime: `user_data/web_admin.db`

- [x] **Step 1: Start Web Admin in dev mode**

Run:

```bash
WEB_ADMIN_DEV_MODE=1 WEB_ADMIN_HOST=127.0.0.1 WEB_ADMIN_PORT=8100 python3 -m web_admin.main
```

Expected: Uvicorn serves `http://127.0.0.1:8100`.

- [x] **Step 2: Verify health and SPA route**

Run:

```bash
curl -sS -i http://127.0.0.1:8100/health
curl -sS -i http://127.0.0.1:8100/cdkey
```

Expected: both return `HTTP/1.1 200 OK`; `/cdkey` returns SPA HTML.

- [x] **Step 3: Verify migration 024 is applied**

Run:

```bash
sqlite3 user_data/web_admin.db "SELECT migration_name FROM schema_migrations ORDER BY id DESC LIMIT 3; SELECT name FROM sqlite_master WHERE name LIKE 'cdkey%';"
```

Expected: includes `024_add_cdkey_monitor.sql` and `cdkey_settings`, `cdkey_detections`, `cdkey_manual_claim_queue`, `cdkey_runs`.

- [x] **Step 4: Verify CDKey APIs**

Run:

```bash
TOKEN=$(curl -sS -X POST http://127.0.0.1:8100/auth/login -H 'Content-Type: application/json' -d '{"username":"admin","password":"admin123"}' | python3 -c "import json,sys; print(json.load(sys.stdin)['access_token'])")
curl -sS -i http://127.0.0.1:8100/watch/cdkey/settings -H "Authorization: Bearer $TOKEN"
curl -sS -i http://127.0.0.1:8100/watch/cdkey/history -H "Authorization: Bearer $TOKEN"
curl -sS -i http://127.0.0.1:8100/watch/cdkey/runs -H "Authorization: Bearer $TOKEN"
```

Expected: all return `HTTP/1.1 200 OK`.

- [x] **Step 5: Verify risk gate**

Run:

```bash
curl -sS -i -X PUT http://127.0.0.1:8100/watch/cdkey/settings -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"enabled":true,"sources":"latest","scan_interval_minutes":2,"mode":"push_only","risk_acknowledged":false}'
curl -sS -i -X PUT http://127.0.0.1:8100/watch/cdkey/settings -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"mode":"auto_claim","risk_acknowledged":false}'
```

Expected: first returns 200 with `mode=push_only`; second returns 422 with `auto_claim requires risk_acknowledged=true`.

## Task 3: GUI Entry Acceptance

**Files:**
- Read: `linux_do_gui_watch_tab.py`

- [x] **Step 1: Verify GUI helper**

Run:

```bash
python3 - <<'PY'
from linux_do_gui_watch_tab import cdkey_web_admin_label, cdkey_web_admin_url
print({'label': cdkey_web_admin_label(), 'url': cdkey_web_admin_url('http://127.0.0.1:8100')})
PY
```

Expected: `{'label': 'CDKey 监控', 'url': 'http://127.0.0.1:8100/cdkey'}`.

- [x] **Step 2: Verify Tk availability**

Run:

```bash
python3 - <<'PY'
import tkinter as tk
root = tk.Tk()
root.withdraw()
print({'tk_available': True})
root.destroy()
PY
```

Expected: `{'tk_available': True}` or a documented display limitation.

## Task 4: Push-only CDKey Scan Acceptance

**Files:**
- Read/Write during runtime: `user_data/web_admin.db`

- [x] **Step 1: Run direct CDKey scan with in-memory notifier**

Run:

```bash
python3 - <<'PY'
# Directly invokes run_cdkey_scan_tick with mode=push_only,
# risk_acknowledged=false, and an in-memory notifier.
PY
```

Expected: scan records a `cdkey_runs` row, `claimed_count=0`, and manual queue remains empty.

- [x] **Step 2: Stop Web Admin watch service if it was started**

Run:

```bash
curl -sS -i -X POST http://127.0.0.1:8100/watch/stop -H "Authorization: Bearer $TOKEN"
```

Expected: `200 OK` or already stopped.

## Task 5: Restore and Final Audit

**Files:**
- Restore: `user_data/web_admin.db`

- [x] **Step 1: Stop Web Admin process**

Run:

```bash
pgrep -af "python3 -m web_admin.main|uvicorn"
kill <pid>
```

Expected: no Web Admin process remains.

- [x] **Step 2: Restore database backup**

Run:

```bash
cp user_data/backups/web_admin_before_cdkey_acceptance_20260608_190411.db user_data/web_admin.db
```

Expected: production-like DB is back to its original state.

- [x] **Step 3: Verify clean worktree**

Run:

```bash
git status --short
```

Expected: only the acceptance plan changes until it is archived/committed.

- [x] **Step 4: Archive this plan**

Move the completed plan to:

```text
docs/superpowers/plans/archive/2026-06/2026-06-08-cdkey-acceptance.md
```

Expected: no active acceptance plan remains.

## Self-review

- Spec coverage: migration, Web UI route/API, GUI entry, push-only scan, risk gate, no auto-claim, restore, and final audit are covered.
- Placeholder scan: no implementation placeholders remain; the direct scan command is expanded during execution and the completed evidence is recorded in the final response.
- Type consistency: CDKey settings use the existing keys `enabled`, `sources`, `scan_interval_minutes`, `mode`, and `risk_acknowledged`.
