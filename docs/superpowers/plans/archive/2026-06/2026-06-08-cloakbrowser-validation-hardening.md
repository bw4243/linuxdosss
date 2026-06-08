# CloakBrowser Validation Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Validate and harden the already-wired CloakBrowser browser backend before relying on it as the default runtime backend.

**Architecture:** Treat the browser migration as partially implemented, not from-zero. First fix local test reproducibility and document the default-backend decision, then add non-live smoke checks, and only run live linux.do validation after explicit user approval and with persisted evidence.

**Tech Stack:** Python, pytest, CloakBrowser, SeleniumBase fallback, Playwright-style storage state, Trellis research artifacts.

---

## Current State

The old migration plan is superseded because these files already exist:

- `browser_protocol.py`
- `browser_factory.py`
- `selenium_backend.py`
- `cloakbrowser_backend.py`
- `cookie_codec.py`
- `auth_state_store.py`
- `challenge_handler.py`
- `cloudflare_detector_adapter.py`
- `browser_paths.py`
- `legacy_state_migrator.py`

Main callers already import `create_browser_page`:

- `bootstrap_login_profile.py`
- `refresh_api_cookies.py`
- `ai_comment_core/api_scraper.py`
- `linux_do_auto_browse.py`
- `linux_do_headless.py`
- `linux_do_gui.py`

Known validation evidence:

```text
PYTHONPATH=. pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q
43 passed
```

Known gap:

```text
pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q
6 collection errors: root-level browser modules are not importable without PYTHONPATH=.
```

Live validation has not been proven:

- linux.do access through CloakBrowser
- persistent profile reuse
- storage-state reuse
- headless/Xvfb behavior
- default backend safety

## Non-Goals

- Do not remove SeleniumBase fallback.
- Do not run live linux.do browser automation without explicit user approval.
- Do not commit screenshots, browser profiles, SQLite runtime DBs, or downloaded browser artifacts.
- Do not expand AI watch/CDKey behavior in this task.

### Task 1: Browser Test Harness Hardening

**Files:**
- Modify or create the smallest appropriate pytest configuration file, such as `pytest.ini` or `tests/conftest.py`.
- Test: `tests/test_browser_protocol.py`
- Test: `tests/test_selenium_backend.py`
- Test: `tests/test_cookie_codec.py`
- Test: `tests/test_auth_state_store.py`
- Test: `tests/test_legacy_state_migrator.py`
- Test: `tests/test_cloakbrowser_backend.py`

- [x] **Step 1: Reproduce the current harness failure**

Run:

```bash
pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q
```

Expected: FAIL during collection with `ModuleNotFoundError` for root browser modules.

- [x] **Step 2: Fix root module import path for tests**

Prefer the least invasive project-wide test harness fix. One acceptable option is a root `pytest.ini` with:

```ini
[pytest]
pythonpath = .
```

If the project already has a pytest config when this task starts, modify that instead of adding a duplicate config file.

- [x] **Step 3: Verify browser tests pass without env override**

Run:

```bash
pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q
```

Expected: PASS without `PYTHONPATH=.`

### Task 2: Default Backend Decision

**Files:**
- Check: `browser_factory.py`
- Check: `README.md`
- Check: `docs/superpowers/specs/2026-05-24-cloakbrowser-migration-design.md`
- Modify: documentation only, unless tests prove runtime behavior requires code change.

- [x] **Step 1: Compare intended and actual defaults**

Check:

```bash
rg -n "BROWSER_BACKEND|default|默认|seleniumbase|cloakbrowser" browser_factory.py README.md docs/superpowers/specs/2026-05-24-cloakbrowser-migration-design.md
```

Expected: identify whether docs and code agree that CloakBrowser is the default.

- [x] **Step 2: Decide default policy**

Record one of these decisions in a Trellis research artifact:

- Keep `cloakbrowser` as default if local live validation passes.
- Switch default back to `seleniumbase` until live validation passes.
- Keep code default but document that production operators should set `BROWSER_BACKEND=seleniumbase` until validation completes.

Do not change the default without a written decision.

### Task 3: Non-Live Smoke Validation

**Files:**
- Create or modify a local smoke script only if it avoids live network access.
- Check: `browser_factory.py`
- Check: `cloakbrowser_backend.py`
- Check: `selenium_backend.py`

- [x] **Step 1: Add a factory import smoke check**

Use a test or script that imports `browser_factory`, confirms `create_browser_page` is callable, and confirms both backend modules can be imported without launching a browser.

- [x] **Step 2: Verify Selenium fallback import**

Run a non-live check that imports `selenium_backend` and `seleniumbase_uc` without opening a browser.

- [x] **Step 3: Verify CloakBrowser backend import**

Run a non-live check that imports `cloakbrowser_backend` without opening a browser.

### Task 4: Live Validation Gate

**Files:**
- Create: `.trellis/tasks/<task>/research/cloakbrowser-live-validation.md` when executing this task.
- Optional create: `scripts/spike_cloakbrowser_validate.py`

- [x] **Step 1: Ask for explicit approval before live access**

Live validation must be explicitly approved because it opens a browser and accesses linux.do.

Status: approval was requested; no approval was granted. The guarded completion record is in `.trellis/tasks/06-08-cloakbrowser-validation-hardening/research/cloakbrowser-live-validation.md`.

- [ ] **Step 2: Validate basic linux.do access**

Only after approval, record:

- backend
- headless/headed mode
- title
- final URL
- Cloudflare/challenge status
- login button presence
- error stack if failed

Status: not executed because explicit approval was not granted. Open a new live-validation task if approval is granted later.

- [ ] **Step 3: Validate persistent profile reuse**

Only after approval, record whether the same profile can retain login state across launches.

Status: not executed because explicit approval was not granted.

- [ ] **Step 4: Validate storage-state reuse**

Only after approval, record whether exported storage state can support API scraper fallback behavior.

Status: not executed because explicit approval was not granted.

- [ ] **Step 5: Validate headless/Xvfb behavior**

Only after approval, record whether headless or Xvfb mode is usable in the target Linux environment.

Status: not executed because explicit approval was not granted.

### Task 5: Final Decision

**Files:**
- Modify: `.trellis/tasks/<task>/research/cloakbrowser-live-validation.md`
- Modify: `docs/superpowers/backlog-status-2026-06-08.md` if the recommendation changes.

- [x] **Step 1: Decide runtime readiness**

Choose one:

- `ready`: CloakBrowser remains the default.
- `guarded`: CloakBrowser remains available but SeleniumBase is recommended until more evidence exists.
- `blocked`: CloakBrowser should not be used until a specific blocker is fixed.

- [x] **Step 2: Record rollback guidance**

Document the exact fallback command:

```bash
BROWSER_BACKEND=seleniumbase python linux_do_gui.py
```

- [x] **Step 3: Archive task when done**

Archive the Trellis task and leave no active runtime task.

Status: archived after guarded completion.
