# Watch second real observation research

## Goal

Run one more real `ai` watch observation after the first boundary research round, label new evidence, and decide whether repeated false positives justify a no-op-only hardening task.

## Scope

1. Confirm clean worktree and clean watch tuning suggestion queue.
2. Back up `user_data/web_admin.db`.
3. Capture baseline watch run, hit, and eval observation IDs.
4. Run exactly one real watch scan.
5. Inspect and label new `ai` final-stage observations.
6. Compare new labels with the prior boundary report.
7. If a repeated false-positive category appears, write a follow-up hardening recommendation only; do not implement rule changes in this task.
8. Commit and archive the research task.

## Non-goals

- No keyword additions.
- No semantic prompt changes.
- No deterministic guardrail changes.
- No more than one production scan.
- No automatic suggestion application.

## Acceptance Criteria

- DB backup path is recorded.
- Baseline IDs and run result are recorded.
- New observations are labeled where clear.
- Metrics after labeling are recorded.
- Decision says whether another hardening task is needed.
