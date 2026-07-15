## Bug Analysis: Worker/session configuration and recovery paths drifted

### 1. Root Cause Category
- **Category**: B/C/E — cross-layer contract, change-propagation failure, and
  implicit default-path assumptions.
- **Specific Cause**: the Worker entrypoint, Web Admin configuration, Session
  router, and Watch guard each derived socket/profile/cookie locations
  independently. A socket inode was also treated as evidence of Worker health;
  concurrent cookie exports and nested-event-loop wrappers relied on implicit
  runtime behavior rather than explicit contracts.

### 2. Why Fixes Failed (if applicable)
1. **Worker-first probe alone**: it improved the normal online check but left
   programmatic Web Admin configuration and background guard paths on separate
   defaults.
2. **Socket-exists check alone**: it could not distinguish a running Worker
   from a stale Unix-socket inode.
3. **A new event loop inside an active loop**: it failed at the async boundary;
   a timed executor context would also wait during shutdown and defeat a
   timeout.

### 3. Prevention Mechanisms

| Priority | Mechanism | Specific Action | Status |
| --- | --- | --- | --- |
| P0 | Architecture | Shared `resolve_browser_worker_paths()` plus explicit paths in Web Admin/Watch config | DONE |
| P0 | Runtime | Failed Worker RPC maps to `worker_unavailable`; guard alerts instead of CF retry | DONE |
| P0 | Storage | Private atomic cookie writer; reject export without `cf_clearance` | DONE |
| P1 | Tests | Path propagation, stale socket, active-loop timeout, threaded write, and non-blocking scan tests | DONE |
| P2 | Documentation | Backend contract and cross-layer checklist updated | DONE |

### 4. Systematic Expansion
- **Similar Issues**: any new Worker RPC consumer must receive a configured
  path, not inspect a client private field or recreate a default.
- **Design Improvement**: Session endpoints must read application configuration
  at request time; Watch configuration carries the same explicit Worker paths
  as the collector.
- **Process Improvement**: cross-layer changes now require a configuration
  propagation test and an active-loop failure-mode test, not only a unit test
  for the local helper.

### 5. Knowledge Capture
- [x] Updated `backend/quality-guidelines.md` with the executable Worker,
  session, CF, and cookie contract.
- [x] Updated `guides/cross-layer-thinking-guide.md` with a Worker/session
  boundary checklist.
- [x] Added regression tests at each affected boundary.
