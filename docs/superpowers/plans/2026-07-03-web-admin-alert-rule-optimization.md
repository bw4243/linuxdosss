# Web Admin Alert Rule Optimization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Web Admin source-health system alerts configurable and non-spamming during one continuous degraded period.

**Architecture:** Configuration is parsed once in `ai_comment_core.config` and consumed by `WatchRuntimeAssembly` when it creates `SystemAlertDispatcher`. Alert repeat suppression belongs inside `SystemAlertDispatcher` because it owns degraded/recovery state.

**Tech Stack:** Python 3, pytest, dataclasses, existing watch runtime modules.

## Global Constraints

- Preserve existing public alert event fields and message format.
- Do not change source fetch, Cloudflare detection, cookie refresh, or business notification behavior.
- Use TDD: write failing tests before production changes.
- Keep defaults backward-compatible: threshold `3`, cooldown `3600` seconds.

---

### Task 1: Suppress repeated degraded alerts until recovery

**Files:**
- Modify: `watch_runtime/system_alerts.py`
- Test: `watch_runtime/tests/test_system_alerts.py`

**Interfaces:**
- Consumes: `SystemAlertDispatcher.maybe_alert(event: SystemAlertEvent) -> bool`
- Produces: Same method with stronger semantics: one degraded alert per `component:key` degraded period.

- [ ] **Step 1: Write failing dispatcher tests**

Add tests that prove repeated degraded events are suppressed before recovery and allowed again after recovery.

- [ ] **Step 2: Run dispatcher tests and verify failure**

Run: `pytest watch_runtime/tests/test_system_alerts.py -q`

Expected: at least one new test fails because cooldown-expired degraded events currently alert again.

- [ ] **Step 3: Implement minimal dispatcher state check**

In `SystemAlertDispatcher.maybe_alert()`, suppress degraded events when `open_key` is already present in `_open_degraded_keys`.

- [ ] **Step 4: Run dispatcher tests and verify pass**

Run: `pytest watch_runtime/tests/test_system_alerts.py -q`

Expected: all dispatcher tests pass.

### Task 2: Add alert cooldown configuration

**Files:**
- Modify: `ai_comment_core/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `Config.site_health_alert_cooldown_seconds: int`

- [ ] **Step 1: Write failing config test**

Add a test that sets `SITE_HEALTH_ALERT_COOLDOWN_SECONDS=7200` and asserts `cfg.site_health_alert_cooldown_seconds == 7200`.

- [ ] **Step 2: Run config test and verify failure**

Run: `pytest tests/test_config.py -q`

Expected: failure because `Config` does not yet expose `site_health_alert_cooldown_seconds`.

- [ ] **Step 3: Parse and store the new config**

Add the dataclass field, parse `_env("SITE_HEALTH_ALERT_COOLDOWN_SECONDS", "3600")`, validate minimum `60`, and pass it to `Config(...)`.

- [ ] **Step 4: Run config test and verify pass**

Run: `pytest tests/test_config.py -q`

Expected: all config tests pass.

### Task 3: Wire configured values into Web Admin runtime assembly

**Files:**
- Modify: `watch_runtime/assembly.py`
- Test: `watch_runtime/tests/test_assembly.py`

**Interfaces:**
- Consumes: `ai_comment_core.config.cfg.site_health_alert_threshold`
- Consumes: `ai_comment_core.config.cfg.site_health_alert_cooldown_seconds`
- Produces: `SystemAlertDispatcher` configured with those values.

- [ ] **Step 1: Write failing assembly test**

Patch `watch_runtime.assembly.cfg` or its imported config source so the runtime uses non-default threshold/cooldown values; assert the dispatcher carries those values.

- [ ] **Step 2: Run assembly test and verify failure**

Run: `pytest watch_runtime/tests/test_assembly.py -q`

Expected: failure because assembly still hard-codes `3` and `3600`.

- [ ] **Step 3: Import cfg and use configured values**

Change `WatchRuntimeAssembly.runtime()` to create `SystemAlertDispatcher(threshold=cfg.site_health_alert_threshold, cooldown_seconds=cfg.site_health_alert_cooldown_seconds, ...)`.

- [ ] **Step 4: Run assembly tests and verify pass**

Run: `pytest watch_runtime/tests/test_assembly.py -q`

Expected: all assembly tests pass.

### Task 4: Regression verification

**Files:**
- No new production files.

- [ ] **Step 1: Run focused tests**

Run: `pytest watch_runtime/tests/test_system_alerts.py watch_runtime/tests/test_assembly.py tests/test_config.py -q`

Expected: all tests pass.

- [ ] **Step 2: Review diff**

Run: `git diff -- watch_runtime/system_alerts.py watch_runtime/assembly.py ai_comment_core/config.py watch_runtime/tests/test_system_alerts.py watch_runtime/tests/test_assembly.py tests/test_config.py`

Expected: diff only contains alert-rule optimization and tests.
