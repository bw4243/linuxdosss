# PRD: Web Admin Browser Worker Reliability Architecture

## Objective

Replace the synchronous in-process browser fallback used by Web Admin watch
collection with an isolated asynchronous Playwright Worker. Secure SSE
authentication and establish a source health state machine that prevents
repeated Cloudflare/authentication retry storms.

## User Value

Operators receive reliable, actionable watch health rather than silent missed
pushes or repeated 403 errors. Browser session recovery is explicit and
serialized. Web Admin stops recording authentication tokens in access logs.

## Scope

- Async Browser Worker with a persistent profile and Unix socket RPC.
- Worker-backed source/topic fetch gateway.
- Persistent source state machine and Web Admin operator visibility.
- Validated HTTP impersonation fallback during migration only.
- JWT key-strength/rotation support, SSE Cookie authentication, and log
  redaction.
- Deployment, health, recovery, unit, integration, and regression tests.

## Exclusions

- Circumventing third-party challenges or platform restrictions.
- Multi-site collection.
- Rule-engine, CDKey, notification, or AI-comment behavior changes.

## Design Reference

`docs/superpowers/specs/2026-07-11-web-admin-browser-worker-design.md`

## Success Criteria

- Browser fallback no longer invokes synchronous Playwright inside Web Admin.
- A 401/403 results in one visible source state transition and bounded retry.
- Browser Worker owns all Linux.do session cookies and authenticated requests.
- SSE and logs contain no URL-embedded credential.
- Production rejects weak JWT signing keys.
- Full relevant test suites pass before cutover.

## Risks and Mitigations

- Browser process crash: supervisor restart, health checks, and source state
  `worker_unavailable`.
- Manual challenge requirement: explicit operator recovery flow and no retry
  storm.
- Migration regression: feature-gated dual-run observation and API-only
  rollback.
- Existing worktree changes: all implementation occurs on
  `feat/web-admin-browser-worker` in its dedicated worktree.

## Implementation Status

Completed on 2026-07-11.

- Added an isolated async Playwright Worker with an owner-only Unix socket,
  persistent Chromium profile, session revision, structured source/topic RPC,
  and systemd deployment asset.
- Switched Web Admin watch collection and topic enrichment to the Worker while
  retaining an explicit API-only rollback flag.
- Added persistent source retry state, cooldown enforcement, and source-health
  API visibility.
- Replaced URL-token SSE setup with HttpOnly access-cookie authentication,
  added credential sanitizers, enforced production key strength, and retired
  in-process browser creation from `api_scraper`.
