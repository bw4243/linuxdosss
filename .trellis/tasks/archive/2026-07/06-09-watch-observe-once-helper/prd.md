# Watch Observe-Once Helper

## Goal

Add a small operator helper for Web Monitor that documents and automates the
start-observe-stop status sequence while preventing accidental live watch
starts.

## Scope

- Create `scripts/watch_observe_once.py`.
- Create `tests/test_watch_observe_once.py`.
- Update the Web Monitor observation report with the completed task summary.

## Requirements

1. Provide a pure `build_observation_summary(...)` helper that records whether
   `/watch/start` and `/watch/stop` returned expected success responses and
   extracts final runtime status fields.
2. Provide a CLI with `--help`.
3. The CLI must refuse to call `/watch/start` unless
   `--confirm-live-watch` is provided.
4. The refusal path must exit with code `2` and print:
   `Refusing to start live watch without --confirm-live-watch`.
5. The task must not start live watch during implementation or verification.

## Non-Goals

- Do not change keyword, CDKey, push, claim, or watch runtime behavior.
- Do not enable CDKey auto-claim.
- Do not add a daemon or scheduler.

## Verification

- `pytest tests/test_watch_observe_once.py -q`
- `python3 scripts/watch_observe_once.py --help`
- `python3 scripts/check_cdkey_auto_claim_gate.py`
- `git diff --check`
