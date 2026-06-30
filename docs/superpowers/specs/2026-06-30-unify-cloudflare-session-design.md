# Unified Cloudflare Session Design

## Decision

Use a hybrid anti-CF strategy instead of replacing `curl_cffi` with SeleniumBase. Normal scan and verification traffic should stay on lightweight API requests with `curl_cffi` impersonation and complete Linux.do cookies. SeleniumBase remains the fallback for login, manual challenge clearance, and page/DOM recovery when API calls are blocked.

## Shared Module

Create `ai_comment_core/anti_cf_session.py` with a narrow `AntiCFSession` helper and pure functions. The module owns cookie-file loading, CDP cookie sync, browser-like API headers, `curl_cffi` availability, and impersonation selection. It must not depend on Web Admin, watch runtime, or SeleniumBase.

The helper returns normal response objects from either `curl_cffi.requests` or `httpx`, so existing callers can keep checking `status_code`, `json()`, and `text`.

## Data Flow

1. Load cookies from `dev_data/user_data/cookies.json`.
2. If auth cookies are missing and a CDP endpoint is available, import Linux.do cookies from the already-open Chrome profile.
3. Send API validation/fetch requests through `curl_cffi` with `impersonate=$CURL_IMPERSONATE || chrome120`.
4. If `curl_cffi` is unavailable, fallback to `httpx`.
5. If Cloudflare still blocks an API fetch, existing `LinuxDoAPIClient` browser fallback remains responsible for SeleniumBase recovery.

## Error Handling

CDP import failures are non-fatal and return `False`. Request failures surface as exceptions to the caller, which converts them into existing Web Admin response messages or scraper exceptions. Cookie values must never be logged.

## Testing

Add focused tests for the shared helper and keep existing route/API tests. Regression tests must prove Web Admin verification uses the shared helper and that the API client obtains impersonation through the shared function.
