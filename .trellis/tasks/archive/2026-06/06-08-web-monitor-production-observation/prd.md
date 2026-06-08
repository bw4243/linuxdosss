# Web Monitor Production Observation PRD

## Goal

Run one production observation window for Web monitoring with current keyword rules and CDKey push-only mode, then record evidence before any rule, claim-path, or UI implementation.

## Scope

1. Confirm clean worktree and current active task state.
2. Inspect the local Web Admin SQLite database read-only before writes.
3. Back up `user_data/web_admin.db`.
4. Preserve current keyword rules.
5. Configure CDKey observation in safe push-only mode:
   - `enabled=true`
   - `mode=push_only`
   - `risk_acknowledged=false`
6. Run exactly one production observation window over `latest`:
   - one keyword scan tick
   - one batch push tick for pending keyword hits created by that scan
   - one CDKey scan tick
   - one CDKey claim tick only as a safety check; it must not claim in push-only mode
7. Record new watch runs, hits, eval observations, CDKey detections, CDKey runs, and manual queue state.
8. Decide whether repeated evidence justifies implementation.

## Non-goals

- No keyword additions.
- No semantic prompt changes.
- No deterministic guardrail changes.
- No CDKey auto-claim.
- No manual CDKey claim.
- No browser live validation.
- No more than one production observation window in this task.

## Acceptance Criteria

1. DB backup path is recorded.
2. Baseline IDs are recorded.
3. Observation command/result is recorded.
4. New keyword and CDKey evidence is recorded.
5. Decision states whether implementation is justified.
