# Verification

## Scope

Verified weeks 3-4 CDKey infrastructure hardening:

- runtime reload after CDKey settings updates;
- claim lifecycle telemetry for queued, attempting, final status, and risk-stop events;
- Web Admin operations visibility for queue, scan, claim, and risk state;
- focused regression coverage for keyword and CDKey Web monitoring;
- no auto-claim default enablement.

No live browser, live scan, live push, or live claim validation was run.

## TDD Evidence

- `PUT /watch/cdkey/settings` runtime reload: API test failed before `assembly.reload_runtime()` was added, then passed.
- Claim event persistence and tick telemetry: store/runtime/API/status tests failed before migration and helpers were implemented, then passed.
- CDKey operations page telemetry: frontend test failed before summary and claim events were rendered, then passed.
- Telemetry-only page behavior: frontend test failed while the history table exposed the manual `领取` action, then passed after the action column was removed.
- Manual claim queue risk gate: runtime test failed while queued claims could run in `push_only`, then passed after the claim tick required `enabled=true`, `mode=auto_claim`, and `risk_acknowledged=true`.
- Explicit `auto_claim` risk acknowledgement: API test failed while an old stored acknowledgement could be reused, then passed after the router required the current request to submit `risk_acknowledged=true`.
- Manual claim queue failure cooldown: runtime test failed while a queued failed detection inside `claim_failure_cooldown_minutes` still called the executor, then passed after the manual queue branch used the same cooldown gate as the automatic branch.
- Focused regression script frontend coverage: command test failed before `CommandSpec(cwd=...)` and the frontend CDKeyPage test command were added, then passed.

`dedup_cooldown_hours` remains a CDKey detection/push de-duplication setting in this slice. Claim retry eligibility is governed by `claim_failure_cooldown_minutes`; the weeks 3-4 PRD and plan do not require `dedup_cooldown_hours` to participate in claim tick eligibility.

## Commands

```bash
pytest content_watch/tests/test_cdkey_store.py watch_runtime/tests/test_cdkey_tick.py tests/test_watch_monitor_status.py tests/test_check_web_monitor.py -q
```

Result:

```text
33 passed
```

```bash
pytest web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py -q
```

Result:

```text
126 passed, 20 warnings
```

Warnings are existing JWT HMAC key length warnings in `web_admin/tests/test_settings_api.py`.

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

Result:

```text
5 passed
```

```bash
python3 scripts/check_web_monitor.py
```

Result:

```text
tests/test_watch_monitor_status.py: 4 passed
watch_runtime/tests/test_cdkey_schedule.py: 3 passed
content_watch/tests/test_cdkey_store.py: 14 passed
watch_runtime/tests/test_cdkey_tick.py: 14 passed
content_watch/tests: 541 passed
watch_runtime/tests: 88 passed
web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py: 126 passed, 20 warnings
web_admin/frontend CDKeyPage.test.tsx: 5 passed
```

## Independent Review

Review subagent: `019ea86e-9d61-7521-a7f7-ea7903a6746f`.

First review findings:

- Critical: CDKey page still exposed manual `领取`.
- Critical: manual queue could bypass `push_only`/risk eligibility.
- Important: `auto_claim` could reuse old stored risk acknowledgement.
- Important: focused regression script did not run the frontend CDKeyPage test.

Actions taken:

- Removed manual claim action from the CDKey operations page and frontend tests.
- Required claim tick settings gate before draining manual queue.
- Applied `should_attempt_claim()` and failure cooldown checks to manual queued detections.
- Required explicit submitted `risk_acknowledged=true` when switching to `auto_claim`.
- Added frontend CDKeyPage test execution to `scripts/check_web_monitor.py`.

Second review result:

```text
Critical: none.
Important: none.
No Critical/Important, allowed to archive.
```

## Acceptance

- Settings changes cannot leave stale runtime components.
- Claim events and manual queue count are queryable from Web Admin APIs.
- CDKey page shows recent scan and claim operations telemetry without exposing live claim actions.
- Auto-claim remains gated by settings and risk acknowledgement, and remains disabled by default.
- Manual queued claims cannot bypass mode, risk acknowledgement, daily limit, final-status, URL, or failure-cooldown gates.
- Focused regression script covers backend, runtime, API, and frontend CDKey checks.
