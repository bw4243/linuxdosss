# Keyword Monitor Feedback Review Loop

## Objective

Make keyword-monitor feedback review actionable from the independent
`KeywordMonitorPage`.

## Problem

The keyword monitor page shows unreviewed hits and false-negative candidates,
but the review loop still requires extra navigation to classify each hit. The
backend already exposes hit feedback APIs used by the hit detail page.

## Scope

In scope:

- add direct `有效` and `误报` actions to unreviewed hit rows on
  `KeywordMonitorPage`;
- call the existing `POST /watch/hits/{id}/feedback` API with labels `good` and
  `bad`;
- refresh the keyword feedback summary after a successful action;
- show success and error toast feedback;
- keep the existing hit detail link for deeper inspection;
- add frontend tests first.

Out of scope:

- backend API changes;
- changing feedback labels or schema;
- rule tuning, precision metrics, or recommendation logic;
- live watch start;
- CDKey detection, push, manual claim, or auto-claim behavior.

## Acceptance Criteria

- Each unreviewed keyword hit row exposes direct review actions.
- Clicking `有效` posts `{ label: "good" }` to `/watch/hits/<id>/feedback`.
- Clicking `误报` posts `{ label: "bad" }` to `/watch/hits/<id>/feedback`.
- The page reloads keyword feedback data after successful review.
- API errors surface through the existing toast path.
- Existing CDKey auto-claim gate remains `no_go`.
