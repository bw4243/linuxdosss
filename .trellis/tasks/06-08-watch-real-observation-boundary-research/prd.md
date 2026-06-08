# Watch real observation boundary research

## Goal

Run one real `ai` watch observation after the final-stage precision hardening, then classify the new pushed/rejected/boundary samples without immediately changing rules.

## Scope

1. Confirm clean worktree and clean watch tuning suggestion queue.
2. Back up `user_data/web_admin.db` before the real scan.
3. Capture baseline watch run, hit, and eval observation IDs.
4. Run exactly one real watch scan against `user_data/web_admin.db`.
5. Inspect new `ai` final-stage observations and hits created after the baseline.
6. Label clear pushed/rejected evidence where the category is obvious.
7. Record a research report for boundary topics, especially AI philosophy/reflection posts.
8. Commit the report and archive the task.

## Non-goals

- No keyword additions.
- No semantic prompt or guardrail changes.
- No repeated production scans in this task.
- No automatic suggestion application.

## Acceptance Criteria

- DB backup path is recorded.
- Baseline IDs are recorded.
- Exactly one real scan is recorded.
- New observations and hit outcomes are summarized.
- Boundary samples are classified as `relevant`, `irrelevant`, or `review`.
- Next-step recommendation is explicit.
