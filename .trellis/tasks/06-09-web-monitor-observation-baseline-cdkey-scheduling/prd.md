# Web Monitor Observation Baseline and CDKey Scheduling

## Objective

Implement weeks 1-2 of the Web Monitor Long-Term Optimization Design:

- provide a read-only status snapshot for keyword and CDKey monitoring;
- make CDKey effective scheduling semantics visible to operators;
- document the weekly observation workflow;
- keep runtime scan behavior unchanged.

## Scope

In scope:

- `scripts/watch_monitor_status.py`
- `watch_runtime/cdkey_schedule.py`
- CDKey settings API response scheduling explanation
- CDKey page scheduling note
- observation runbook and report template
- focused regression command update

Out of scope:

- independent CDKey timer
- auto-claim behavior changes
- keyword rule behavior changes
- live scan or browser validation

## Acceptance Criteria

- The status CLI reads SQLite in read-only mode and does not create or migrate a database.
- The CLI reports keyword runs, hits, pending hits, CDKey settings, CDKey detections, CDKey runs, manual claim queue count, and latest errors.
- CDKey settings API includes configured interval, global scan interval, effective minimum interval, and a human-readable cadence note.
- CDKey page displays the cadence note.
- Operator docs explain how to run read-only observation without triggering a scan.
- Focused regression command includes the new backend tests.
- `python3 scripts/check_web_monitor.py` passes.
