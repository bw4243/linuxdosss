# CDKey Auto-Claim Gate Blockers

## Goal

Make the CDKey auto-claim evidence gate explain why the current decision is
`no_go`, without changing any runtime behavior or enabling auto-claim.

## Scope

- Add explicit blocker codes to `scripts/check_cdkey_auto_claim_gate.py`.
- Add tests for missing live HAR evidence and unsafe defaults.
- Update auto-claim protocol/evidence documentation.
- Update the Web Monitor observation report.

## Requirements

1. `evaluate_gate(...)` must return a `blockers: list[str]` field.
2. When no validated live receive HAR is present, blockers must include
   `validated_live_receive_har_required`.
3. When the protocol doc is missing, blockers must include
   `protocol_doc_required`.
4. When default mode is not `push_only`, blockers must include
   `default_mode_must_remain_push_only`.
5. When default `risk_acknowledged` is not `False`, blockers must include
   `risk_acknowledged_default_must_remain_false`.
6. The current repository decision must remain `no_go`.
7. Auto-claim defaults must remain `mode=push_only` and
   `risk_acknowledged=false`.

## Non-Goals

- Do not capture live HAR.
- Do not execute or enqueue a claim.
- Do not enable auto-claim.
- Do not change claim transport, classifier, scanner, push, or watch service
  behavior.

## Verification

- `pytest tests/test_cdkey_auto_claim_gate.py -q`
- `python3 scripts/check_cdkey_auto_claim_gate.py`
- `python3 scripts/check_web_monitor.py`
- `git diff --check`
