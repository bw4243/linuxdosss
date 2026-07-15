# Implement checklist

1. Add canonical Worker path resolution and update config, worker entrypoint,
   Session Health/router/runtime consumers; add default and explicit-path tests.
2. Fix Worker liveness classification, graceful session close, and run Session
   Health from the watch guard without blocking the event loop.
3. Extract/harden cookie storage; require `cf_clearance` before CF recovery
   persists a result; make Worker recovery preferred and budgets coherent.
4. Add the hard live publish gate for automated and approved-draft browser
   publishing; test source/runtime-safe behavior without real credentials.
5. Fix mobile drawer focus isolation and add AppLayout/Sidebar interaction
   tests.
6. Fix Messages mutation refill and stale polling writes; make Audit/Messages
   list/count snapshot-consistent; add frontend/backend tests.
7. Repair relevant Trellis task status/archive metadata and record external
   docs-only evidence without touching etfResearch implementation.
8. Run targeted Python tests, frontend typecheck/lint/Vitest, review diff and
   execute the Trellis quality gate.

## Risky files

- `linux_do_gui.py`: publishing must fail closed.
- `web_admin/services/session_sync.py` and `watch_runtime/session_guard.py`:
  cookie values must never enter logs or test output.
- `watch_runtime/assembly.py`: do not alter scan scheduling semantics beyond
  removing the synchronous block.
- `web_admin/frontend/src/pages/MessagesPage.tsx`: preserve existing API
  contracts and filtering behavior.

## Completed implementation (2026-07-15)

1. Added a shared Browser Worker resolver and propagated explicit socket/profile
   configuration through Worker startup, Web Admin Session routes, and the
   Watch guard. `USER_DATA_DIR_PATH` now remains authoritative for API cookies.
2. Made Worker liveness an RPC result, bounded active-loop bridging correctly,
   moved watch health work off the scan critical path, and closed Worker
   sessions/clients cleanly.
3. Added a private atomic cookie store (`0600`, unique temporary files,
   in-process serialization); CF recovery now rejects exports without
   `cf_clearance` and preserves the prior snapshot.
4. Enforced the `settings.ai_reply.mode == "live"` publish gate immediately
   before every GUI browser reply submission; GUI overrides can only reduce
   risk.
5. Made a closed mobile drawer inert and restored menu focus on close.
6. Coordinated Messages SSE/polling/mutations through one stale-response guard;
   Audit and Messages list/total values now use a single SQLite read snapshot.
7. Archived the completed 07-11/07-13 task records and the external
   etfResearch documentation-only record while preserving their original
   completion dates.

## Verification run

- Targeted Python regression suite for Worker, session, guard, audit/messages,
  and collector paths: passed.
- Static GUI publish-gate tests: passed (no GUI/.env import).
- Frontend: `npm test -- --run` (17 files / 89 tests), `npm run lint`, and
  `npm run typecheck`: passed.
- `python3 -m py_compile` for changed backend modules and `git diff --check`:
  passed.
