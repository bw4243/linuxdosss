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

## Completion Summary

- DB backup path: `user_data/backups/web_admin_before_real_scan_20260608_142917_boundary_research.db`.
- Baseline IDs: `max_run_id=74`, `max_hit_id=98`, `max_observation_id=269`.
- Real production scans run: exactly one.
- Real scan run ID: `75`.
- Scan result: `fetched_count=30`, `hit_count=7`, `notify_count=2`.
- New observations labeled: `298` through `304`.
- Report: `research/real-observation-boundary-report.md`.
- Decision: do not add keywords or new guardrails immediately; observe one more production round before another hardening task.
