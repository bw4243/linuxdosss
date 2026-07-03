# Browser Fallback Cloudflare 403 Diagnostics Design

## Design

Enhance `LinuxDoAPIClient._fetch_source_topics_via_browser_session()` diagnostics. The browser-side JavaScript should collect failed XHR attempts with `path`, `status`, `statusText`, and a short response snippet. The Python side should include those attempts plus `page.current_url`, `page.title`, and a strict human-verification check in the recorded `FetchFailure.detail`.

When the final state indicates Cloudflare or auth blocking (`challenge still active`, XHR `401/403`, or response text mentions Cloudflare/challenge), attempt to save a screenshot under `reports/cloudflare/`. Screenshot failure must be swallowed and logged because diagnostics must never break monitoring.

## Non-goals

- No automatic cookie refresh changes.
- No browser challenge bypass changes.
- No frontend UI changes.
