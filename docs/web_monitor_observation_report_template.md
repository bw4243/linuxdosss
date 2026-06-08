# Web Monitor Observation Report Template

## Report Metadata

- Date:
- Observer:
- Environment:
- Database path:
- Observation window:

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
- Runs total:
- Latest run time:
- Latest detection:
- Latest error:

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

## Decision

- Keep current configuration:
- Change keyword rule:
- Change CDKey cadence:
- Enable or disable CDKey monitor:
- Defer auto-claim:

