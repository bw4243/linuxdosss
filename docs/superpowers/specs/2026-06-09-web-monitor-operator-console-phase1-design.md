# Web Monitor Operator Console Phase 1 Design

Date: 2026-06-09

## Purpose

Build the first operator-console slice for Web Monitor. This phase improves day-to-day diagnosis and triage for keyword monitoring and CDKey monitoring without adding live claiming, live browser capture, automatic rule changes, or external-site actions.

The user selected three improvement areas:

1. Web Monitor runtime log visibility.
2. Keyword false-positive and false-negative feedback loop.
3. CDKey page usability.

This phase keeps those areas connected through one operator workflow: understand what happened, filter the affected records, and mark what needs human feedback.

## Current State

The project already has:

- CDKey settings, history, runs, summary, and claim-event APIs under `/watch/cdkey/*`.
- A CDKey page at `web_admin/frontend/src/pages/CDKeyPage.tsx`.
- Keyword hit details and hit feedback under `/watch/hits/{id}` and `/watch/hits/{id}/feedback`.
- Evaluation observations and feedback under `/watch/eval/observations` and `/watch/eval/observations/{id}/feedback`.
- Push logs under `/watch/push/log`.
- Runtime status and runs stored through `WatchStore`.
- CDKey auto-claim gate remains `NO-GO` unless validated live HAR evidence exists.

The gaps are mostly product and read-model gaps:

- CDKey history has no practical filters for push status, claim status, source, or text search.
- Scan, push, claim-gate, and error information is split across several sections and APIs.
- Operators can submit keyword feedback from hit detail, but there is no compact triage entry point for “needs feedback”.
- The UI does not make enough distinction between status, actionability, and risk blocks.

## Goals

1. Add a unified read-only operator event feed for recent Web Monitor activity.
2. Improve the CDKey page with filters, clearer status labels, and operational summaries.
3. Add a minimal keyword feedback triage surface that links to existing hit detail feedback actions.
4. Keep all actions explicit and local to existing safe APIs.
5. Preserve CDKey `push_only / NO-GO` defaults and live-HAR safety gates.

## Non-Goals

- No automatic CDKey claim.
- No live browser capture.
- No live scan execution.
- No automatic keyword rule editing.
- No automatic rule recommendation acceptance.
- No new notification channel.
- No broad dashboard redesign.

## Operator Event Feed

Add a backend read model endpoint:

```text
GET /watch/operator/events?limit=50&kind=&source_key=&status=
```

The endpoint composes existing data into a normalized list. It should not create a new table in Phase 1.

Event kinds:

- `keyword_scan`
- `keyword_push`
- `cdkey_scan`
- `cdkey_push`
- `cdkey_claim`
- `cdkey_gate`
- `error`

Each event includes:

- `id`: stable derived id, such as `cdkey_run:<run_at>:<source_key>`.
- `at`: ISO timestamp.
- `kind`: event kind.
- `source_key`: source if known.
- `status`: `ok`, `warning`, `error`, `blocked`, or `unknown`.
- `title`: compact operator-facing title.
- `detail`: short diagnostic detail.
- `target_type`: `hit`, `cdkey_detection`, `cdkey_run`, `claim_event`, or `none`.
- `target_id`: optional integer or string id.
- `url`: optional app or external URL.

Data sources:

- keyword scan events from recent watch runs;
- keyword push events from push log;
- CDKey scan events from recent CDKey runs;
- CDKey claim events from `cdkey_claim_events`;
- CDKey gate event from current auto-claim gate evaluation;
- error events from recent run errors and push failures.

The feed is diagnostic only. It must not mutate settings or trigger scans.

## CDKey Page Improvements

Enhance `CDKeyPage.tsx` as an operator surface rather than a basic table page.

### Filters

Add filters for:

- `push_status`: all, pending, pushed, push_failed;
- `claim_status`: all, not_attempted, claim_pending, claimed, claim_failed, expired_or_unavailable, duplicate_or_already_claimed, blocked_by_risk_control;
- `source_key`;
- free-text query across topic title, receive UUID, and receive URL.

The backend should support these filters on:

```text
GET /watch/cdkey/history
```

The response can stay compatible with `PaginatedCDKeyHistoryResponse`.

### Summary

Add compact summary counters:

- detections shown;
- push failures;
- claim failures;
- risk-blocked claims;
- pending manual queue;
- latest scan error;
- current gate decision.

The current gate decision should come from the same gate logic as `scripts/check_cdkey_auto_claim_gate.py`, or from a small shared helper if needed. The UI must continue to present `NO-GO` as a safety state, not an error.

### Tables

Keep the existing sections but make them easier to scan:

- Recent activity: normalized operator events.
- Recent CDKey scans: run metrics and errors.
- Recent claim events: source, status, summary, topic.
- CDKey history: filtered detections, push status, claim status, last seen.

Status labels should use stable semantic classes:

- neutral for pending/not attempted;
- green for successful push or claim;
- amber for warning/blocked/manual queue;
- red for failed push, failed claim, or scan error.

## Keyword Feedback Triage

Add a small triage surface for keyword monitoring. It should reuse existing APIs and avoid a new feedback model.

Phase 1 includes:

- a list of recent hits that have no feedback;
- filters for rule name, source, and judge status if available;
- per-row link to the existing hit detail page;
- compact feedback summary counts: good, bad, unreviewed.

Phase 1 does not submit feedback inline. The triage surface links to the existing hit detail page, and hit detail remains the place where operators submit good/bad feedback.

False negatives are represented through existing evaluation observations:

- show recent `unmatched_sample` or rejected observations;
- link to the eval observation feedback endpoint when a UI surface exists;
- if no existing page exists, Phase 1 may expose the data in the operator console but defer full annotation UI.

## API Boundaries

Expected backend additions:

- `GET /watch/operator/events`
- `GET /watch/operator/keyword-feedback-summary`
- query filters on `GET /watch/cdkey/history`
- gate summary field on `GET /watch/cdkey/summary`

The API must remain read-first. Write operations should reuse existing feedback endpoints.

## Frontend Boundaries

Expected frontend additions:

- Extend `CDKeyPage.tsx` with filters and event feed.
- Add shared lightweight status-label helpers if needed.
- Add types for operator events and keyword feedback summary.
- Link to existing hit detail routes for keyword feedback.

This phase should not create a large new dashboard shell. The first usable screen remains the actual operator surface.

## Error Handling

- If the operator event endpoint cannot read one source, it should return the remaining events and include an `error` event for the failed source.
- If CDKey gate evaluation fails, the event should be `warning` or `blocked`, not `ok`.
- If feedback summary cannot be computed, the UI should show an empty state with retry rather than blocking CDKey operations.
- Frontend errors should use the existing toast pattern.

## Testing Strategy

Use TDD for implementation.

Backend tests:

- operator events combine keyword runs, CDKey runs, claim events, push logs, and gate state;
- operator events sort by timestamp descending;
- CDKey history filters apply push status, claim status, source key, and query;
- keyword feedback summary counts good, bad, and unreviewed hits;
- gate summary remains `NO-GO` when no validated live HAR exists.

Frontend tests:

- CDKey page renders filters and sends query parameters;
- CDKey page renders gate state as safety status;
- operator events render scan, push, claim, gate, and error rows;
- keyword feedback summary renders counts and hit-detail links;
- read-only users do not see unsafe action affordances.

Regression:

- `python3 scripts/check_web_monitor.py`
- focused API tests under `web_admin/tests/test_watch_api.py`
- focused frontend tests for `CDKeyPage`.

## Acceptance Criteria

- Operators can filter CDKey history by status, source, and text.
- Operators can see recent Web Monitor activity in one normalized event feed.
- Operators can identify keyword hits that still need feedback.
- Existing hit feedback remains the source of truth.
- CDKey auto-claim remains disabled by default.
- No browser capture, live scan, live claim, or automatic rule edit is introduced.

## Implementation Order

1. Backend read models and tests.
2. CDKey history filters and tests.
3. Frontend CDKey page filters and event feed.
4. Keyword feedback summary surface.
5. Regression and subagent review.
