# Web Admin Watchdog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a small watchdog command and runbook so Web Admin/watch monitoring can be checked and recovered by cron or systemd without changing CDKey detection or push rules.

**Architecture:** A new `scripts/watchdog_web_admin.py` module evaluates process health, public HTTP health, authenticated watch status when credentials are available, and the existing read-only `watch_monitor_status.py` snapshot. It takes conservative recovery actions: process start/restart for process or HTTP failure, watch start/restart only when a token or login credentials are explicitly provided, and operator-required status for Cloudflare/auth failures.

**Tech Stack:** Python 3 standard library, pytest, existing `scripts.watch_monitor_status.collect_status`, existing Web Admin `/health` and `/watch/*` APIs.

---

### Task 1: Watchdog Decision Model

**Files:**
- Create: `scripts/watchdog_web_admin.py`
- Create: `tests/test_watchdog_web_admin.py`

- [ ] **Step 1: Write failing tests for status classification**

Create `tests/test_watchdog_web_admin.py` with tests that import:

```python
from scripts.watchdog_web_admin import (
    EXIT_DEGRADED,
    EXIT_HEALTHY,
    EXIT_RECOVERED,
    EXIT_UNHEALTHY,
    WatchdogConfig,
    WatchdogDecision,
    decide_action,
)
```

The tests should cover:

```python
def test_decide_action_healthy_when_process_http_and_runs_ok():
    status = {
        "runtime": {"process": {"likely_running": True}},
        "keyword": {"latest_error": None, "health": {"stale": False}},
        "cdkey": {"latest_error": None, "health": {"stale": False}},
    }
    decision = decide_action(status=status, http_ok=True, has_watch_credentials=False)
    assert decision == WatchdogDecision(
        action="none",
        exit_code=EXIT_HEALTHY,
        reason="healthy",
        operator_required=False,
    )
```

Add separate tests for:

```python
def test_decide_action_starts_process_when_missing():
    ...
    assert decision.action == "start_process"
    assert decision.exit_code == EXIT_RECOVERED
```

```python
def test_decide_action_restarts_process_when_http_unhealthy():
    ...
    assert decision.action == "restart_process"
```

```python
def test_decide_action_restarts_watch_when_stale_and_credentials_available():
    ...
    assert decision.action == "restart_watch"
```

```python
def test_decide_action_reports_operator_required_for_stale_without_credentials():
    ...
    assert decision.action == "operator_required"
    assert decision.exit_code == EXIT_DEGRADED
```

```python
def test_decide_action_does_not_restart_for_cloudflare_or_auth_errors():
    ...
    assert decision.action == "operator_required"
    assert decision.reason == "source_blocked_by_auth_or_cloudflare"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
pytest tests/test_watchdog_web_admin.py -q
```

Expected: fail because `scripts.watchdog_web_admin` does not exist.

- [ ] **Step 3: Implement decision model**

Create `scripts/watchdog_web_admin.py` with:

```python
#!/usr/bin/env python3
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

EXIT_HEALTHY = 0
EXIT_RECOVERED = 0
EXIT_UNHEALTHY = 1
EXIT_DEGRADED = 3
BLOCKING_ERROR_CATEGORIES = {"cloudflare_challenge", "auth_expired"}


@dataclass(frozen=True)
class WatchdogConfig:
    base_url: str = "http://127.0.0.1:7396"
    db_path: str = "user_data/web_admin.db"
    start_command: tuple[str, ...] = ("./start_web_admin.sh", "7396")
    stop_command: tuple[str, ...] = ()
    timeout: float = 10.0
    token: str | None = None
    username: str | None = None
    password: str | None = None
    dry_run: bool = False


@dataclass(frozen=True)
class WatchdogDecision:
    action: str
    exit_code: int
    reason: str
    operator_required: bool = False
```

Implement `decide_action(status, http_ok, has_watch_credentials)` so:

- process missing -> `start_process`, exit `EXIT_RECOVERED`;
- HTTP unhealthy -> `restart_process`, exit `EXIT_RECOVERED`;
- latest keyword/CDKey error category is `cloudflare_challenge` or `auth_expired` -> `operator_required`, exit `EXIT_DEGRADED`;
- keyword/CDKey stale and credentials exist -> `restart_watch`, exit `EXIT_RECOVERED`;
- keyword/CDKey stale and no credentials -> `operator_required`, exit `EXIT_DEGRADED`;
- otherwise -> `none`, exit `EXIT_HEALTHY`.

- [ ] **Step 4: Run tests to verify pass**

Run:

```bash
pytest tests/test_watchdog_web_admin.py -q
```

Expected: all tests pass.

### Task 2: Watchdog Runtime Actions

**Files:**
- Modify: `scripts/watchdog_web_admin.py`
- Modify: `tests/test_watchdog_web_admin.py`

- [ ] **Step 1: Write failing tests for action execution**

Add tests for:

```python
def test_run_watchdog_starts_process_in_dry_run_without_spawning():
    ...
    assert result["action"] == "start_process"
    assert result["executed"] is False
```

```python
def test_run_watchdog_calls_authenticated_watch_restart_when_stale():
    ...
    assert calls == [("POST", "http://admin.test/watch/restart", None)]
```

```python
def test_login_returns_access_token_without_printing_secret():
    ...
    assert token == "abc"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
pytest tests/test_watchdog_web_admin.py -q
```

Expected: fail because runtime action helpers are missing.

- [ ] **Step 3: Implement runtime helpers**

Add:

- `_join_url(base_url, path)`;
- `request_json(method, url, token=None, payload=None, timeout=10.0)`;
- `login_for_token(config, requester=request_json)`;
- `execute_decision(decision, config, requester=request_json, popen=subprocess.Popen)`;
- `run_watchdog(config, status_loader=collect_status, http_checker=check_http_health, requester=request_json, popen=subprocess.Popen)`.

Runtime rules:

- `dry_run=True` never starts/restarts anything, but returns the intended action.
- `start_process` calls `Popen(config.start_command)` when not dry-run.
- `restart_process` calls `stop_command` first only when configured, then `start_command`.
- `restart_watch` calls `/watch/restart` using token or login credentials.
- `operator_required` performs no recovery action.
- Returned dict includes `action`, `reason`, `exit_code`, `executed`, and `operator_required`.

- [ ] **Step 4: Run tests to verify pass**

Run:

```bash
pytest tests/test_watchdog_web_admin.py -q
```

Expected: all tests pass.

### Task 3: CLI and Runbook

**Files:**
- Modify: `scripts/watchdog_web_admin.py`
- Create: `docs/web_admin_watchdog_runbook.md`
- Modify: `tests/test_watchdog_web_admin.py`

- [ ] **Step 1: Write failing tests for CLI behavior**

Add tests that run:

```python
completed = subprocess.run(
    [
        sys.executable,
        "scripts/watchdog_web_admin.py",
        "--dry-run",
        "--status-json",
        str(status_path),
    ],
    check=False,
    capture_output=True,
    text=True,
)
assert completed.returncode == 0
assert '"action": "none"' in completed.stdout
```

Add a second CLI test with stale status and no credentials:

```python
assert completed.returncode == 3
assert "operator_required" in completed.stdout
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
pytest tests/test_watchdog_web_admin.py -q
```

Expected: fail because CLI status fixture loading is missing.

- [ ] **Step 3: Implement CLI**

Add argparse options:

- `--base-url`
- `--db`
- `--status-json` for tests and offline diagnosis
- `--start-command`
- `--stop-command`
- `--token`
- `--username`
- `--password`
- `--dry-run`
- `--timeout`

CLI prints JSON with `ensure_ascii=False` and returns `result["exit_code"]`.

- [ ] **Step 4: Write runbook**

Create `docs/web_admin_watchdog_runbook.md` covering:

- dry-run command;
- live command using `--token` or username/password from a protected environment;
- cron example;
- systemd user timer example;
- meanings of exit codes `0`, `1`, `3`;
- Cloudflare/cookie failure handling;
- why CDKey auto-claim is not changed.

- [ ] **Step 5: Run focused verification**

Run:

```bash
pytest tests/test_watchdog_web_admin.py tests/test_watch_monitor_status.py -q
python3 scripts/watchdog_web_admin.py --dry-run --db user_data/web_admin.db
```

Expected: tests pass and dry-run prints JSON.

### Task 4: Regression Integration

**Files:**
- Modify: `scripts/check_web_monitor.py`
- Modify: `tests/test_check_web_monitor.py`

- [ ] **Step 1: Write failing test adding watchdog tests to monitor check**

Update `tests/test_check_web_monitor.py` so `build_commands("python3")` includes:

```python
CommandSpec(["python3", "-m", "pytest", "tests/test_watchdog_web_admin.py", "-q"])
```

immediately after `tests/test_watch_monitor_status.py`.

- [ ] **Step 2: Run test to verify failure**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected: fail because `scripts/check_web_monitor.py` does not include the watchdog suite.

- [ ] **Step 3: Update regression script**

Add the same command to `scripts/check_web_monitor.py`.

- [ ] **Step 4: Run full monitor regression**

Run:

```bash
AI_BACKEND=openai_compatible python3 scripts/check_web_monitor.py
```

Expected: exit code 0.

---

## Self-Review

- Spec coverage: process health, source stale health, Cloudflare/auth blocked state, watch restart with explicit credentials, and operational deployment are all covered.
- Placeholder scan: no `TODO`/`TBD` remains in this plan.
- Type consistency: `WatchdogConfig`, `WatchdogDecision`, and exit constants are used consistently across tasks.
