# Backlog Status - 2026-06-08

## Current State

- CDKey monitor is implemented, accepted, and documented in `docs/cdkey_release_notes.md`.
- Watch quality tuning, low-signal follow-up, next-week quality, and final-stage precision hardening have archived Trellis evidence.
- The latest Watch observation says not to start another precision-hardening implementation task without new repeated evidence.
- No active Trellis task should point to completed CDKey or completed Watch precision plans.

## Active Future Work

- `docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md`: future browser-backend migration. Start with a spike only.
- `docs/superpowers/plans/2026-06-07-ai-rule-regression.md`: keep active until reconciled against current tests.
- `docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md`: keep active until reconciled against current tests and archived task evidence.

## Recommended Next Tasks

1. Run a read-only or no-op Watch quality observation report.
2. Run a CloakBrowser feasibility spike if browser backend migration remains strategic.
3. Observe CDKey production behavior before adding new CDKey features.

## Do Not Start Yet

- Do not add more Watch keywords without repeated unmatched relevant evidence.
- Do not start another Watch precision-hardening task without repeated false-approval evidence.
- Do not expand CDKey auto-claim behavior without real failure/risk evidence.
