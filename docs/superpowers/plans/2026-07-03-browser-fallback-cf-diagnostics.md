# Browser Fallback Cloudflare 403 Diagnostics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make browser fallback source-fetch failures explain whether XHR 403 or active challenge caused the failure.

**Architecture:** Keep behavior inside `ai_comment_core.api_scraper.LinuxDoAPIClient`; add small helper methods for diagnostic formatting and screenshot capture.

**Tech Stack:** Python, pytest.

## Global Constraints

- Do not alter source selection, cookies, or Cloudflare bypass behavior.
- Diagnostics must be best-effort and must not raise.
- Use TDD.

---

### Task 1: Browser XHR failure detail

**Files:**
- Modify: `ai_comment_core/api_scraper.py`
- Test: `tests/test_api_scraper_browser_fallback_diagnostics.py`

- [ ] Write failing test for XHR 403 detail.
- [ ] Implement JS attempts collection and Python detail formatting.
- [ ] Verify test passes.

### Task 2: Screenshot best effort

**Files:**
- Modify: `ai_comment_core/api_scraper.py`
- Test: `tests/test_api_scraper_browser_fallback_diagnostics.py`

- [ ] Write failing test that screenshot is attempted for blocking XHR.
- [ ] Implement best-effort screenshot helper.
- [ ] Verify related tests pass.
