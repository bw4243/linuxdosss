# Web Monitor Observation Report Template

## Report Metadata

- Date:
- Observer:
- Environment:
- Database path:
- Observation window:
- Observed at:
- Global scan interval:
- Source intervals:
- Runtime process likely running:
- Runtime process matches:
- Runtime warnings:

## Snapshot Command

```bash
python3 scripts/watch_monitor_status.py --db user_data/web_admin.db
```

## Keyword Monitor

- Runs total:
- Hits total:
- Pending hits:
- Notified hits:
- Skipped hits:
- Latest run time:
- Latest source:
- Latest collector:
- Latest error:
- Health severity:
- Stale:
- Age minutes:
- Expected interval:
- Expected interval source:
- Health basis:
- Health warnings:

## CDKey Monitor

- Enabled:
- Mode: `push_only` or `auto_claim`
- Configured CDKey interval:
- Global watch interval:
- Effective minimum interval:
- Bounded by global watch scan: `true` or `false`
- Cadence note:
- Detections total:
- Manual claim queue count:
- Claim events total:
- Runs total:
- Latest run time:
- Latest run candidate count:
- Latest run detected count:
- Latest detection:
- Latest error:
- Health severity:
- Stale:
- Age minutes:
- Expected interval:
- Expected interval source:
- Health basis:
- Health warnings:

## Cadence Interpretation

Use this formula for the current runtime:

```text
max(cdkey.scan_interval_minutes, watch.scan_interval_minutes)
```

Notes:

- A CDKey interval shorter than the global watch scan interval does not create
  an independent timer.
- `push_only` detects and pushes CDKey links without claiming them.
- `auto_claim` is a separate phase and should remain disabled unless risk
  acknowledgement and operational approval are both present.

## Findings

- Healthy signals:
- Problems observed:
- Unknowns:
- Proposed follow-up:

## Health Warning Interpretation

- `keyword_latest_run_stale`: latest keyword run is older than twice the
  configured global scan interval. Confirm whether the Web Admin/runtime process
  is expected to be running before changing rules.
- `cdkey_latest_run_stale`: latest CDKey run is older than twice the effective
  CDKey cadence. Confirm runtime state before changing CDKey detection behavior.
- `cdkey_candidates_without_detection`: the latest CDKey scan found candidate
  text but no receive URL. Treat this as informational unless it repeats with
  known CDKey share posts.
- `latest_run_error`: inspect the latest run error before changing rules or
  cadence.
- `runtime_process_not_detected`: the local machine has stale runs and no
  detected Web Admin/watch runtime process. If continuous monitoring is
  expected, investigate or start the runtime deliberately; starting it may
  trigger live scans and push-only CDKey monitoring actions.

## Decision

- Keep current configuration:
- Change keyword rule:
- Change CDKey cadence:
- Enable or disable CDKey monitor:
- Defer auto-claim:
