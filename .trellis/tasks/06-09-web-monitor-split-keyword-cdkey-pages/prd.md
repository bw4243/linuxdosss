# Split Keyword Monitor Surface From CDKey Page

## Objective

Make keyword monitoring and CDKey monitoring independent Web Admin pages while
preserving the existing shared backend read models.

## Problem

`web_admin/frontend/src/pages/CDKeyPage.tsx` currently owns CDKey configuration,
CDKey scan/claim status, operator events, and keyword feedback summary. This
violates the product decision that keyword monitor and CDKey monitor should be
independent on the page even if backend logic is shared.

## Scope

In scope:

- create a `KeywordMonitorPage` for keyword operator events and keyword
  feedback summary;
- add a `/keyword` route and navigation item;
- keep the CDKey page focused on CDKey settings, CDKey summary, CDKey events,
  CDKey runs, detections, and claim events;
- split shared frontend types so CDKey-specific types are not the home for
  keyword/operator read models;
- write frontend tests first and verify the RED/GREEN cycle;
- keep CDKey auto-claim gate unchanged.

Out of scope:

- backend API changes;
- live watch start;
- browser/HAR capture;
- manual claim enqueue or execution;
- enabling auto-claim;
- keyword rule tuning, feedback metrics, or direct review actions beyond moving
  the existing summary UI.

## Acceptance Criteria

- `CDKeyPage` does not request or render keyword feedback summary.
- `CDKeyPage` filters operator events to CDKey events only.
- `KeywordMonitorPage` renders keyword operator events, feedback counts,
  unreviewed hits, and false-negative candidates.
- `/keyword` route is available and visible in navigation for viewers.
- Existing CDKey tests pass after updates.
- New keyword page tests pass.
- `python3 scripts/check_cdkey_auto_claim_gate.py` still reports `no_go`,
  `default_mode=push_only`, and `risk_acknowledged_default=false`.
