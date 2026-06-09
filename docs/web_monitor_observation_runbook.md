# Web Monitor Observation Runbook

This runbook is for the weeks 1-2 observation baseline of Web monitor keyword
and CDKey monitoring. It is read-only by default and must not trigger a live
scan, browser session, notification push, or CDKey claim.

## Scope

Use this workflow when you need to understand current Web monitor health before
changing keyword rules, CDKey cadence, or claim behavior.

In scope:

- keyword watch run and hit counts;
- pending, notified, and skipped keyword hit counts;
- CDKey settings, detections, run counts, manual claim queue count, and latest
  errors;
- CDKey scheduling interpretation.

Out of scope:

- live scan execution;
- browser validation;
- notification push tests;
- manual or automatic CDKey claim attempts.

## Read-Only Snapshot

Run the status command against the persisted Web Admin SQLite database:

```bash
python3 scripts/watch_monitor_status.py --db user_data/web_admin.db
```

The command opens SQLite with `mode=ro`. If the database does not exist, it
fails instead of creating or migrating a new database.

Expected top-level sections:

- `database`: database path and `read_only=true`;
- `observed_at`: timestamp used for health calculations;
- `schedule`: global scan and batch-push intervals from the Web Admin watch
  profile;
- `sources`: source-level intervals from the Web Admin watch sources profile;
- `runtime`: local process diagnostic for Web Admin/watch runtime candidates;
- `keyword`: total watch runs, total hits, pending/notified/skipped counts,
  latest run, latest error, and health warnings;
- `cdkey`: settings, detection count, manual claim queue count, CDKey run count,
  latest CDKey run, latest detection, latest error, cadence, and health
  warnings.

## CDKey Cadence

CDKey has its own configured `scan_interval_minutes`, but the current runtime
checks CDKey due state from the global watch scan tick. Therefore the actual
minimum CDKey scan cadence is:

```text
max(cdkey.scan_interval_minutes, watch.scan_interval_minutes)
```

Example:

- global watch scan interval: `10` minutes;
- CDKey configured scan interval: `2` minutes;
- actual minimum CDKey scan cadence: `10` minutes.

The CDKey settings API and Web Admin CDKey page expose the same interpretation:

- `configured_interval_minutes`;
- `global_scan_interval_minutes`;
- `effective_min_interval_minutes`;
- `bounded_by_global_scan`;
- `cadence_note`.

Do not treat a shorter CDKey interval as an independent timer in this slice.
Adding an independent CDKey scheduler is a later design decision.

## Weekly Observation Steps

1. Run the read-only status command.
2. Copy the JSON summary into the weekly observation report.
3. Review `keyword.latest_error` and `cdkey.latest_error`.
4. Check whether `keyword.pending_count` is growing across observations.
5. Check whether `cdkey.manual_claim_queue_count` is stuck above zero.
6. Confirm the CDKey cadence note matches the intended operational expectation.
7. Review `keyword.health.warnings` and `cdkey.health.warnings`.
8. Record any proposed changes as observations, not immediate rule changes.

Health warnings:

- `keyword_latest_run_stale`: latest keyword run is older than twice the global
  scan interval, or older than twice the latest source's explicit interval when
  that source has a longer configured interval. Check
  `keyword.health.expected_interval_source` and `keyword.health.basis` before
  interpreting this as a stopped runtime.
- `cdkey_latest_run_stale`: latest CDKey run is older than twice the effective
  CDKey cadence.
- `cdkey_candidates_without_detection`: latest CDKey scan saw candidate text but
  no receive URL. This is informational unless it repeats with known CDKey share
  posts.
- `latest_run_error`: latest persisted run has an error and should be inspected
  before changing rules or cadence.
- `runtime_process_not_detected`: stale persisted runs and no local Web
  Admin/watch runtime process candidate were detected. If continuous monitoring
  is expected, investigate or start the runtime deliberately; starting it may
  trigger live scans, notification pushes, and push-only CDKey monitoring
  actions.

Health basis fields:

- `expected_interval_minutes`: interval used for stale calculation.
- `expected_interval_source`: `global`, `source`, or `cdkey_cadence`.
- `basis`: source key used for the calculation, when available.

## Acceptance Gates

Before changing keyword rules or CDKey behavior, the report should answer:

- Are keyword runs executing on the expected schedule?
- Are pending hits accumulating without notification?
- Are CDKey detections appearing when shared receive links are present?
- Is the effective CDKey cadence acceptable for the current phase?
- Is auto-claim still disabled unless explicitly acknowledged and configured?
