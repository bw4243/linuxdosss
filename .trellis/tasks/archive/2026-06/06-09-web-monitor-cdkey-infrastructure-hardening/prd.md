# Web Monitor CDKey Infrastructure Hardening

## Objective

Implement weeks 3-4 of the Web Monitor Long-Term Optimization Design:

- reload runtime safely after CDKey settings changes;
- persist claim lifecycle telemetry;
- expose queue, scan, claim, and risk-state diagnostics to operators;
- keep auto-claim gated and disabled by default.

## Scope

In scope:

- CDKey settings runtime reload after save;
- `cdkey_claim_events` migration and store helpers;
- claim tick event recording;
- claim events and CDKey summary API endpoints;
- CDKey page operational state display;
- focused regression command update;
- verification, review, and archive.

Out of scope:

- independent CDKey scheduler;
- claim protocol or transport changes;
- auto-claim default enablement;
- keyword monitor behavior changes;
- live scan, push, browser, or claim validation.

## Acceptance Criteria

- `PUT /watch/cdkey/settings` rebuilds the runtime after a successful save.
- Claim lifecycle events are persisted for manual queued, attempting, final status, and risk-stop outcomes.
- Operators can query recent claim events and manual queue count from Web Admin APIs.
- CDKey page shows queue count, latest scan error, latest claim event, recent scan runs, and recent claim events.
- Read-only status snapshot reports claim event count and latest event without writing to the database.
- Focused regression command includes the new CDKey infrastructure tests.
- Auto-claim remains gated by `enabled=true`, `mode=auto_claim`, and `risk_acknowledged=true`.
- `python3 scripts/check_web_monitor.py` passes.

