# Design: post-merge reliability fixes

## 1. Publication safety boundary

`settings.ai_reply.mode` is the sole authority for a browser publish. Introduce
one small helper in `linux_do_gui.py` and call it immediately before every
browser `do_reply()` path. GUI controls may select preview/review intent but
must never upgrade a non-live settings mode to live.

Affected paths:

- automated `Bot.browse_topic()` live branch;
- approved-review browser publish path.

## 2. Canonical Browser Worker paths and health

Create a shared, dependency-light path resolver that accepts the existing
environment spellings for compatibility and emits one socket/profile/data-dir
set. Web Admin config, Session Health, session router, runtime guard and worker
entrypoint will consume it. Prefer the current public Web Admin environment
names while honoring legacy `WEB_ADMIN_*` names.

Worker liveness is an RPC fact, not merely a socket-file fact. Preserve the
local `socket_ok` field as presence metadata, but map a failed Worker probe to
`alert_worker` before CF recovery policy is chosen.

## 3. Non-blocking session guard

The existing synchronous `SessionHealthService.build()` remains compatible for
FastAPI sync routes. The async watch tick invokes it via `asyncio.to_thread`,
with a process-local single-flight marker so a slow health probe does not pile
up. The scan callback must continue after scheduling/skipping the probe.

## 4. Cookie recovery and storage

Move durable cookie write mechanics into a neutral module to avoid the current
`web_admin.services.session_sync <-> watch_runtime.session_guard` dependency.
The writer will:

- serialize writers in-process;
- create a unique temp file in the destination directory;
- force data and metadata files to `0600`;
- replace both safely;
- return only cookie names and boolean summaries.

CF recovery requires a non-empty `cf_clearance`; otherwise it returns failure
without replacing the old file. Worker responses and logs continue to expose
names/flags only.

## 5. Time budgets and Worker lifecycle

Worker `close()` must close its persistent session. The cold collector deadline
will accommodate initial browser warmup. FlareSolverr remains optional; when a
Worker socket is available, Worker CF recovery is preferred before expensive
FS attempts. Timeouts are configuration-compatible and bounded; no new
challenge-bypass technique is added.

## 6. Frontend interaction consistency

- A closed mobile drawer is inert and aria-hidden; opening restores interaction.
- Messages mutations refetch or navigate to the canonical current page.
- Polling uses the page's request-coordination path; stale responses cannot
  overwrite newer page/filter/SSE state.
- Backend list/count responses use one SQLite read snapshot per request.

## 7. Tests and rollback

Tests use synthetic values only. Each change has a focused regression test;
run targeted Python suites plus frontend typecheck/lint/Vitest. Rollback is by
logical commit group: publication gate, session reliability, pagination/UI,
then Trellis bookkeeping.
