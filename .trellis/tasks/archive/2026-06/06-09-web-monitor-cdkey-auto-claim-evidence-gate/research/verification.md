# Verification

## Scope

Verified weeks 7-8 CDKey auto-claim evidence gate:

- written go/no-go decision;
- local evidence-gate checker;
- default auto-claim safety state;
- HAR capture instructions;
- manual claim safety boundaries;
- push-only observation guidance;
- focused regression coverage.

No live browser, live scan, live push, live claim, transport change, classifier change, migration, or UI claim behavior change was performed.

## TDD Evidence

- RED: `tests/test_cdkey_auto_claim_gate.py` failed with `ModuleNotFoundError` before `scripts/check_cdkey_auto_claim_gate.py` existed.
- GREEN: checker tests passed after adding `evaluate_gate()` and the CLI.
- RED: `tests/test_check_web_monitor.py` failed until the gate test command was added.
- GREEN: command list test passed after `scripts/check_web_monitor.py` included `tests/test_cdkey_auto_claim_gate.py`.

## Commands

```bash
pytest tests/test_cdkey_auto_claim_gate.py tests/test_check_web_monitor.py content_watch/tests/test_cdkey_store.py watch_runtime/tests/test_cdkey_tick.py -q
```

Result:

```text
32 passed
```

```bash
python3 scripts/check_cdkey_auto_claim_gate.py
```

Result:

```json
{
  "auto_claim_default_enabled": false,
  "decision": "no_go",
  "default_mode": "push_only",
  "has_fixture": true,
  "has_live_har": false,
  "has_protocol_doc": true,
  "risk_acknowledged_default": false
}
```

```bash
python3 scripts/check_web_monitor.py
```

Result:

```text
tests/test_watch_monitor_status.py: 4 passed
watch_runtime/tests/test_cdkey_schedule.py: 3 passed
tests/test_cdkey_auto_claim_gate.py: 3 passed
content_watch/tests/test_cdkey_store.py: 14 passed
watch_runtime/tests/test_cdkey_tick.py: 14 passed
watch_runtime/tests/test_ticks.py: 19 passed
content_watch/tests/test_store.py: 30 passed
content_watch/tests: 545 passed
watch_runtime/tests: 91 passed
web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py: 127 passed, 20 warnings
web_admin/frontend CDKeyPage.test.tsx: 5 passed
```

Warnings are existing JWT HMAC key length warnings in `web_admin/tests/test_settings_api.py`.

## Independent Review

Review subagent: `019ea86e-9d61-7521-a7f7-ea7903a6746f`.

Result:

```text
Critical: none.
Important: none.
No Critical/Important, allowed to archive.
```

Nice-to-have note:

- Future GO gate checks should validate live HAR structure, receive URL, response status, and sanitized fields rather than relying only on a live marker.

## Acceptance

- Written decision exists in `docs/cdkey_auto_claim_evidence_gate.md`.
- Current decision is `NO-GO` because no live browser-exported HAR exists.
- Auto-claim defaults remain disabled: `mode=push_only`, `risk_acknowledged=false`, and `auto_claim_default_enabled=false`.
- Future HAR capture instructions are explicit and require user approval.
- Manual claim safety boundaries are documented.
- Push-only observation guidance is documented.
- Focused regression command includes the evidence-gate tests.
