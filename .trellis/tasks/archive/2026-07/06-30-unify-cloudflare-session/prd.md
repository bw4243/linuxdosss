# Unify Cloudflare Session Handling

## Goal

Centralize Linux.do Cloudflare handling behind a small shared session helper while keeping the current hybrid strategy:

1. Use `curl_cffi` with browser impersonation for normal API requests.
2. Use the already-open Chrome DevTools endpoint to import fresh Linux.do cookies when local API cookies are missing or stale.
3. Keep SeleniumBase/browser fallback only for login, challenge clearance, and content fallback after API requests are blocked.

## Non-Goals

- Do not replace all API scans with SeleniumBase.
- Do not change watch scheduling, source selection, notification behavior, or AI model settings.
- Do not log cookie values, bearer tokens, or API keys.

## Requirements

- Provide one reusable backend module for:
  - loading flat cookie files,
  - syncing Linux.do cookies from CDP,
  - building browser-like API headers,
  - choosing `curl_cffi` impersonation,
  - making browser-compatible GET requests with an `httpx` fallback.
- Web Admin `/session/verify` must use the shared helper instead of duplicating CF request logic.
- `LinuxDoAPIClient` must use the shared impersonation selection so API scraping and Web Admin validation do not drift.
- Existing browser fallback behavior remains intact for Cloudflare-blocked topic/source fetches.
- Tests must cover CDP sync, curl impersonation request path, httpx fallback, and API client impersonation selection.

## Success Criteria

- `pytest web_admin/tests/test_session.py tests/test_refresh_api_cookies.py tests/test_anti_cf_session.py tests/test_cloudflare_handling.py -q` passes.
- Real `/session/verify` returns `valid=true` using current API cookies.
- Web Admin keeps running on `http://127.0.0.1:7396`.
- Working tree contains only task-related tracked changes before commit.
