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

## Completion Summary

- DB backup path: `user_data/backups/web_admin_before_real_scan_20260608_144816_second_observation.db`.
- Baseline IDs: `max_run_id=75`, `max_hit_id=105`, `max_observation_id=304`.
- Real production scans run: exactly one.
- Real scan run ID: `76`.
- Scan result: `fetched_count=30`, `hit_count=6`, `notify_count=2`.
- New observations labeled: `334` through `339`.
- Report: `research/second-real-observation-report.md`.
- Decision: no repeated false-positive category; do not start another precision-hardening task now.
- Follow-up direction: false-reject research for short Codex/tool capability questions if recall recovery becomes the priority.
