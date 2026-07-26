# Error Handling

> How errors are handled in this project.

---

## Overview

<!--
Document your project's error handling conventions here.

Questions to answer:
- What error types do you define?
- How are errors propagated?
- How are errors logged?
- How are errors returned to clients?
-->

(To be filled by the team)

---

## Error Types

<!-- Custom error classes/types -->

(To be filled by the team)

---

## Error Handling Patterns

<!-- Try-catch patterns, error propagation -->

### Browser worker self-heal contract (2026-07-26)

Background: from 07-16 to 07-26 the production worker sat alive-but-stuck
polling a dead Chrome handle, so systemd never restarted it and watch
monitoring silently stopped for 10 days
(task: `.trellis/tasks/07-26-browser-worker-warmup-systemd`).

Contracts that must not be broken by future changes:

1. **Dead-context reset** (`browser_worker/session.py`): any error whose
   type name contains `TargetClosedError` or whose message contains a
   closed/connection marker resets `PersistentBrowserSession._context` /
   `_warmup_page` / `_warmed_up` so the next request relaunches the
   browser. Never cache a browser context without a reset path.
   `FetchFailure` and plain network errors must NOT trigger reset.
2. **Consecutive-failure exit** (`browser_worker/service.py`): dispatch
   timeouts and `INTERNAL` failures increment a counter; at
   `max_consecutive_failures` (env
   `WEB_ADMIN_BROWSER_WORKER_MAX_CONSECUTIVE_FAILURES`, default 5,
   0 disables) the worker sets `shutdown_event` and `main()` exits
   non-zero so systemd `Restart=on-failure` relaunches it.
   - Classified states (`CHALLENGE_REQUIRED` / `AUTH_EXPIRED` /
     `RATE_LIMITED` / `INVALID_REQUEST` / `UPSTREAM_UNAVAILABLE`) never
     count — a human solving Turnstile via VNC must not be interrupted.
   - `health` responses neither count nor clear the counter: health does
     not touch the browser, so a periodic health poll succeeding must not
     mask a failing browser.
3. **Liveness ≠ health**: a long-running daemon that can enter a
   wait-for-human loop must either bound that wait without holding the
   global dispatch lock, or expose real state in its health payload
   (`browser_ok`, `consecutive_failures`) — a bare `status: ok` is not
   evidence the service works.

---

## API Error Responses

<!-- Standard error response format -->

(To be filled by the team)

---

## Common Mistakes

<!-- Error handling mistakes your team has made -->

(To be filled by the team)
