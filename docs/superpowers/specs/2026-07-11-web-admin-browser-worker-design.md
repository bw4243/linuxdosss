# Web Admin Browser Worker Reliability Design

## Status

Proposed and approved in conversation on 2026-07-11. This document is the
implementation gate for task `07-11-web-admin-browser-worker`.

## Problem Statement

The Web Admin watch runtime currently reaches Linux.do through
`ai_comment_core.api_scraper.LinuxDoAPIClient`. Its HTTP path can receive
Cloudflare or authentication `403` responses. The recovery path constructs a
synchronous Playwright-backed browser page from work that is ultimately called
inside an asyncio-driven Web Admin process. That combination fails with
"Playwright Sync API inside the asyncio loop" and leaves source retries to
repeat without a usable session recovery path.

The same path derives a `curl_cffi` impersonation target directly from the
browser user agent. A Chromium 148 user agent therefore becomes `chrome148`,
which is not necessarily a target supported by the installed `curl_cffi`
distribution. This produces a local configuration error before the request is
sent.

Web Admin also logs a short-lived SSE JWT in the EventSource URL query string,
and currently accepts an HMAC signing key shorter than the recommended 32-byte
minimum for HS256.

## Goals

1. Make an isolated async browser process the authority for Linux.do browser
   session state and authenticated fetches.
2. Remove all synchronous Playwright usage from the watch runtime request path.
3. Make source failures explicit, rate-limited, observable, and safe to retry.
4. Remove credentials from URLs and access logs; use secure cookie-backed SSE
   authentication.
5. Provide a staged migration that can be rolled back without losing watch
   runtime data or operator visibility.

## Non-Goals

- Bypassing Cloudflare, platform restrictions, or manual login requirements.
- Adding multi-site monitoring.
- Changing keyword, CDKey, notification, or AI-rule semantics.
- Running more than one browser identity concurrently for this single-site
  deployment.

## Architecture

### Process Boundaries

`web_admin` and `watch_runtime` remain the API, UI, scheduling, matching, and
notification process. A new `browser_worker` process owns exactly one
Playwright asynchronous event loop, one persistent Chromium profile, and one
authenticated `BrowserContext`.

The two processes communicate over a Unix domain socket. The socket is created
with owner-only permissions under `user_data/`, so there is no additional TCP
listener. Each request uses JSON Lines framing and carries a unique request ID.
The Worker serializes operations against the single browser context, preventing
interleaved navigation, cookie mutation, or session refresh races.

### Fetch Path

The watch collector calls a `BrowserWorkerClient` instead of invoking browser
fallback methods on `LinuxDoAPIClient`.

1. The client sends `fetch_source` or `fetch_topic` with a source identifier,
   request deadline, and correlation ID.
2. The Worker uses `BrowserContext.request` for JSON endpoints. Those requests
   share the context cookie storage, so the browser context remains the only
   session authority.
3. On an authentication or challenge response, the Worker records sanitized
   evidence and returns a classified failure. It does not loop through
   endpoints or invent new fingerprints.
4. A single explicit `refresh_session` command opens the persistent profile for
   an operator to complete any required login or challenge. It increments the
   session revision only after a health probe succeeds.

The legacy direct HTTP client is retained only during the dual-run observation
phase. It must use a bounded, validated impersonation profile registry and may
not launch a browser.

### RPC Contract

Every request includes `id`, `method`, `deadline_ms`, and `payload`. Every
response includes `id`, `ok`, `result`, or `error`.

Supported methods:

- `health`: returns process state, browser readiness, session revision, and
  sanitized last failure.
- `fetch_source`: returns normalized source topic rows and a fetch method.
- `fetch_topic`: returns normalized topic content and replies.
- `refresh_session`: runs the explicit operator recovery flow and validates the
  session before reporting success.
- `shutdown`: accepted only from a local authenticated supervisor during
  controlled deployment shutdown.

Error payloads use a stable category: `auth_expired`, `challenge_required`,
`rate_limited`, `upstream_unavailable`, `worker_unavailable`, `invalid_request`,
or `internal`. They contain no URLs with query parameters, cookies,
authorization headers, response bodies, or screenshots paths outside the
configured reports directory.

### Source State Machine

The watch runtime persists a per-source state record:

- `healthy`: the most recent fetch succeeded.
- `degraded`: a transient upstream or worker failure occurred; normal polling
  continues only after the retry deadline.
- `challenge_required`: a 401/403 response requires an explicit browser
  session check. One recovery command may be scheduled; concurrent scans do
  not schedule more recovery work.
- `auth_expired`: the browser health probe confirms the session is not logged
  in. Operator action is required.
- `cooldown`: repeated failures have triggered exponential backoff with jitter.
- `blocked`: the configured retry budget is exhausted. The source stays visible
  in Web Admin and emits a rate-limited operator alert.

The state record stores `failure_count`, `last_failure_category`,
`last_failure_at`, `retry_after`, `session_revision`, and a sanitized detail.
The scheduler must skip fetch attempts before `retry_after`.

### Security Model

- `WEB_ADMIN_SECRET_KEY` must contain at least 32 bytes in non-development
  mode. Startup fails for a weaker key.
- Token verification supports an active key and explicitly configured previous
  keys for a short rotation window. Token issuance always uses the active key.
- The frontend opens SSE with credentials included through a same-origin
  HttpOnly, Secure, SameSite cookie. It does not request a stream token and
  never puts a credential in the EventSource URL.
- Access and application logging remove query strings and redact
  `authorization`, `cookie`, `set-cookie`, `token`, `access_token`, and
  `refresh_token` values before rendering records.
- Persistent browser-profile and socket paths are owner-only. The worker never
  returns raw cookies to Web Admin.

## Migration Plan

### Phase 1: Security Baseline

Add key-length validation, secret rotation support, secure auth cookie issuance,
SSE migration, and log sanitization. Existing URL-token support is disabled by
default and may be enabled only through an explicit temporary compatibility
setting that still redacts access logs.

### Phase 2: Worker Foundation

Add the Worker configuration, Unix socket protocol, process entry point,
supervisor integration, health endpoint, Playwright async lifecycle, and
operator session-refresh command. No watch collector uses the Worker yet.

### Phase 3: Gateway and State Machine

Add a Worker-backed collector/gateway and persist source health state. The
dispatcher uses the state machine to avoid duplicate recovery requests and
retry storms. Web Admin exposes state and recovery guidance.

### Phase 4: Dual Run and Cutover

For a configured observation window, run the Worker fetch path as the source
of truth while the legacy client runs only as a non-publishing comparison. Log
only aggregate, sanitized divergence metrics. Cut over after stable health,
then remove synchronous browser fallback code and unbounded impersonation
derivation.

## Rollback

The Worker is enabled through an explicit runtime setting. If the Worker fails
health checks or has an unrecoverable browser launch error, the scheduler marks
the source `worker_unavailable`, alerts the operator, and uses the existing
read-only direct API path only when that path is explicitly enabled. It never
silently resumes the old synchronous browser fallback.

Disabling Worker mode returns the system to direct API-only collection and
preserves source state/history. Authentication cookie and log-security changes
remain enabled because they are independent security fixes.

## Acceptance Criteria

1. No code running in Web Admin or watch runtime imports `playwright.sync_api`
   or calls a synchronous browser factory.
2. A Worker `fetch_source` call can use an authenticated browser context to
   fetch a JSON endpoint and returns a normalized success response.
3. A Worker 401/403 causes one classified state transition and no duplicate
   recovery jobs while the source is in `challenge_required` or `cooldown`.
4. Worker restart closes its browser cleanly and subsequent health checks show
   a new process/session revision without corrupting the persistent profile.
5. SSE access-log records contain no token query parameter, cookie value, or
   authorization value.
6. Production startup rejects an HMAC key shorter than 32 bytes.
7. Existing watch, CDKey, notification, and message-center test suites continue
   to pass.

## Operational Requirements

- The Worker process must be supervised separately from Uvicorn and restart on
  failure with bounded restart backoff.
- The browser profile requires a display-capable deployment mode for manual
  login/challenge recovery. Headless-only deployments must surface
  `challenge_required` rather than pretending recovery succeeded.
- Reports may retain sanitized diagnostics and screenshots only under
  `reports/cloudflare/` with restrictive permissions and retention cleanup.

## Implementation Record

Implemented on 2026-07-11 in commits on `feat/web-admin-browser-worker`.
The Browser Worker owns the only async Playwright lifecycle. Web Admin and the
watch runtime communicate with it through the local Unix socket and no longer
create in-process browser pages. The legacy API client remains available only
for explicit API-only rollback and reports `worker_required` for retired
browser fallback requests.
