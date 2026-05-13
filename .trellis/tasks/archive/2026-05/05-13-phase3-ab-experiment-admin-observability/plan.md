# Implementation Plan

## Phase 1 — Service Summary

1. Add `ExperimentSummary` / `ExperimentPreview` dataclasses or serializable dict builders.
2. Implement `summary(exp_id)` and `list_summaries(...)`.
3. Implement derived fields:
   - `precision_delta`
   - `hit_rate_delta`
   - `leading_variant`
   - `lead_reason`
   - `warnings`
4. Add focused service tests.

## Phase 2 — Router Endpoints

1. Add `GET /admin/experiments/summary`.
2. Add `GET /admin/experiments/{id}/summary`.
3. Add `GET /admin/experiments/{id}/adopt-preview?variant=a|b`.
4. Test RBAC and feature flag behavior.

## Phase 3 — Dashboard + Metrics

1. Extend dashboard payload with running experiment cards.
2. Ensure dashboard is fail-soft if metrics for one experiment fails.
3. Add low-cardinality Prometheus metrics for variant totals.
4. Test no high-cardinality labels.

## Phase 4 — Docs + Regression

1. Update `web_admin/README.md`.
2. Run targeted tests.
3. Run backend regression suite excluding Tkinter GUI tests.
4. Summarize AC1–AC10 status.

