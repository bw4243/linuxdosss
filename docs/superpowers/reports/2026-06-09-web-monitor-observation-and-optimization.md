# Web Monitor Observation and Optimization Plan - 2026-06-09

## Report Metadata

- Date: 2026-06-09
- Observer: Codex
- Environment: local workspace `/home/oa/Develop/linuxdosss`
- Database path: `user_data/web_admin.db`
- Observation window: latest persisted rows through `2026-06-08T14:29:04Z`

## Snapshot Command

```bash
python3 scripts/watch_monitor_status.py --db user_data/web_admin.db
```

The command opened the SQLite database read-only. It did not trigger a live scan,
browser session, notification push, manual claim, or automatic claim.

## Keyword Monitor

- Runs total: 77
- Hits total: 116
- Pending hits: 0
- Notified hits: 84
- Skipped hits: 32
- Latest run time: `2026-06-08T14:28:41.541993+00:00`
- Latest source: `latest`
- Latest collector: `api`
- Latest error: none

## CDKey Monitor

- Enabled: true
- Mode: `push_only`
- Configured CDKey interval: 1 minute
- Global watch interval: 9 minutes from `user_data/web_admin_watch_profile.json`
- Effective minimum interval: 9 minutes
- Detections total: 0
- Manual claim queue count: 0
- Claim events total: 0
- Runs total: 1
- Latest run time: `2026-06-08T14:29:04.723477+00:00`
- Latest run result: fetched 30, candidate 1, detected 0, pushed 0, claimed 0
- Latest detection: none
- Latest error: none

## Findings

### Healthy Signals

- Keyword pipeline has no pending backlog and no latest run error.
- CDKey is enabled but remains safe: `push_only` mode and
  `risk_acknowledged=false`.
- CDKey has no manual claim queue backlog and no claim events.
- Local evidence still supports the current no-go auto-claim state.

### Problems Observed

1. The latest keyword and CDKey runs are stale relative to the 9-minute global
   scan interval. At observation time `2026-06-09T04:20:27Z`, both latest runs
   were more than 13 hours old.
2. The read-only status command does not report `observed_at`, global watch
   interval, effective CDKey cadence, or stale-run warnings. Operators must
   manually compare timestamps and profile values.
3. The CDKey latest run had `candidate_count=1` and `detected_count=0`, but the
   status command does not classify this as healthy, warning, or informational.
4. A local process check after the first optimization found no Web Admin/watch
   runtime process candidate. The only matching process was the read-only status
   command itself.

## Optimization Decision

Do not change keyword rules, CDKey detection rules, scan cadence, or auto-claim
behavior in this task. The observation did not prove a keyword false positive,
keyword false negative, CDKey detection miss, push failure, claim failure, or
risk-control failure.

Optimize the read-only observation tool instead:

1. Add `observed_at` to the snapshot.
2. Read the watch profile beside the database by default and expose:
   - `global_scan_interval_minutes`;
   - `effective_min_interval_minutes`;
   - `bounded_by_global_scan`;
   - `cadence_note`.
3. Read source-level interval configuration when present so keyword stale
   health uses `max(global_scan_interval_minutes, source_interval_minutes)` for
   the latest source.
4. Add health sections for keyword and CDKey:
   - `stale`;
   - `age_minutes`;
   - `expected_interval_minutes`;
   - `expected_interval_source`;
   - `basis`;
   - `severity`;
   - `warnings`.
5. Add a local runtime process diagnostic that reports whether a likely
   Web Admin/watch runtime process is present, without starting one.
6. Classify CDKey candidate-without-detection as informational unless paired
   with repeated runs, errors, or detections that failed to push.

## Acceptance Criteria

- `scripts/watch_monitor_status.py` remains read-only and does not write to the
  database.
- Running the command on the current local database clearly reports stale
  keyword and CDKey runs.
- CDKey cadence is visible in the same snapshot used for observation reports.
- Existing Web Monitor regression still passes.
- CDKey auto-claim gate remains `no_go`, default mode remains `push_only`, and
  `risk_acknowledged_default=false`.

## Post-Optimization Verification Snapshot

After the observation tool update, the same command reports:

- `observed_at`: present.
- `schedule.global_scan_interval_minutes`: 9.
- `sources.intervals`: `{}` because no local
  `user_data/web_admin_watch_sources.json` exists.
- `runtime.process.likely_running`: false.
- `runtime.process.matches`: `[]`.
- `runtime.warnings`: `["runtime_process_not_detected"]`.
- `keyword.health.stale`: true.
- `keyword.health.age_minutes`: 850 at verification time.
- `keyword.health.expected_interval_minutes`: 9.
- `keyword.health.expected_interval_source`: `global`.
- `keyword.health.basis`: `latest`.
- `keyword.health.warnings`:
  `["keyword_latest_run_stale", "runtime_process_not_detected"]`.
- `cdkey.cadence.effective_min_interval_minutes`: 9.
- `cdkey.health.stale`: true.
- `cdkey.health.age_minutes`: 849 at verification time.
- `cdkey.health.expected_interval_minutes`: 9.
- `cdkey.health.expected_interval_source`: `cdkey_cadence`.
- `cdkey.health.basis`: `latest`.
- `cdkey.health.warnings`:
  `["cdkey_latest_run_stale", "cdkey_candidates_without_detection",
  "runtime_process_not_detected"]`.

The observed runtime staleness and likely local cause are now explicit in the
read-only snapshot: no local Web Admin/watch runtime process was detected. The
remaining action is operational: if continuous local monitoring is expected, the
Web Admin/watch runtime process needs to be started or investigated deliberately.
This report does not start it because that could trigger live scans,
notification pushes, or CDKey monitoring actions outside the read-only
observation scope.
