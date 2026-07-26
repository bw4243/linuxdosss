# CDKey Manual Claim Readiness

## Goal

Expose whether CDKey manual claim is currently ready in the Web Admin summary
and render that state on the CDKey page before any auto-claim work proceeds.

## Scope

- Modify `/watch/cdkey/summary` response.
- Add backend API tests for readiness and blocker fields.
- Add CDKey frontend type fields and render a compact readiness badge.
- Add frontend regression coverage.
- Update the Web Monitor observation report.

## Requirements

1. `/watch/cdkey/summary` must return:
   - `manual_claim_ready: bool`
   - `manual_claim_blockers: list[str]`
2. When `risk_acknowledged=false`, readiness is false and blockers include
   `risk_acknowledgement_required`.
3. When the runtime has no `cdkey_claim_executor`, readiness is false and
   blockers include `claim_executor_unavailable`.
4. Readiness is true only when risk acknowledgement is present and a claim
   executor exists in the runtime.
5. The CDKey page must render the readiness state independently from CDKey
   auto-claim gate state.

## Non-Goals

- Do not enqueue or execute a claim.
- Do not enable auto-claim.
- Do not change CDKey detection, push, or watch scan behavior.

## Verification

- `pytest web_admin/tests/test_watch_api.py -q -k "manual_claim_ready"`
- `pytest web_admin/tests/test_watch_api.py -q -k "cdkey"`
- `(cd web_admin/frontend && npm test -- src/pages/__tests__/CDKeyPage.test.tsx)`
- `python3 scripts/check_cdkey_auto_claim_gate.py`
- `git diff --check`
