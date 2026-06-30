# Unified Cloudflare Session Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a shared anti-CF session helper and migrate Web Admin verification plus API-client impersonation selection to it.

**Architecture:** `ai_comment_core.anti_cf_session` centralizes cookie loading, CDP sync, browser-compatible headers, `curl_cffi` request selection, and impersonation defaults. Web Admin consumes it for `/session/verify`; `LinuxDoAPIClient` consumes it for impersonation selection while retaining existing browser fallback.

**Tech Stack:** Python, FastAPI routers, `curl_cffi`, `httpx`, Chrome CDP, pytest.

---

### Task 1: Shared Anti-CF Module

**Files:**
- Create: `ai_comment_core/anti_cf_session.py`
- Test: `tests/test_anti_cf_session.py`

- [ ] Write failing tests for cookie loading, CDP sync, curl request preference, httpx fallback, and impersonation env override.
- [ ] Implement `AntiCFSession` and `choose_impersonate`.
- [ ] Run `pytest tests/test_anti_cf_session.py -q`.

### Task 2: Web Admin Verification Migration

**Files:**
- Modify: `web_admin/routers/session.py`
- Modify: `web_admin/tests/test_session.py`

- [ ] Change `/session/verify` to instantiate `AntiCFSession` with `_API_COOKIES`.
- [ ] Use `sync_cookies_from_cdp()` only when local auth cookies are missing.
- [ ] Use `get_json()` for `/session/current.json`.
- [ ] Keep existing response messages and Cloudflare challenge message.
- [ ] Run `pytest web_admin/tests/test_session.py -q`.

### Task 3: API Client Impersonation Reuse

**Files:**
- Modify: `ai_comment_core/api_scraper.py`
- Test: `tests/test_cloudflare_handling.py`

- [ ] Replace local impersonation derivation body with shared `choose_impersonate`.
- [ ] Keep existing fallback behavior for unsupported impersonation errors.
- [ ] Run `pytest tests/test_cloudflare_handling.py -q`.

### Task 4: Verification and Commit

**Files:**
- All files above.

- [ ] Run `pytest tests/test_anti_cf_session.py web_admin/tests/test_session.py tests/test_refresh_api_cookies.py tests/test_cloudflare_handling.py -q`.
- [ ] Run real `/session/status` and `/session/verify` against `http://127.0.0.1:7396`.
- [ ] Run `git diff --check`.
- [ ] Commit only task-related files.
