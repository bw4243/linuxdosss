# Active plan reconciliation after deep research

## Background

Deep research in `.trellis/tasks/archive/2026-06/06-08-next-work-deep-research/research/next-work-deep-research.md` found that the remaining active Superpowers plans no longer match the current codebase:

- `2026-06-07-ai-rule-regression.md` is complete and covered by passing tests.
- `2026-06-07-watch-keyword-scoring-accuracy.md` is mostly complete and stale; current code/tests cover the intended Slice 1 behavior.
- `2026-05-25-cloakbrowser-migration.md` is no longer an accurate from-zero migration plan because the browser protocol, factory, Selenium adapter, CloakBrowser backend, and main caller wiring already exist.

## Goal

Make the active plan directory reflect the actual next work: archive complete/stale Watch plans and replace the old CloakBrowser migration plan with a current validation/hardening plan.

## Scope

This task modifies project-management documentation only:

- `docs/superpowers/plans/`
- `docs/superpowers/plans/archive/2026-06/`
- `docs/superpowers/backlog-status-2026-06-08.md`
- `.trellis/tasks/06-08-active-plan-reconciliation/`

No business code, runtime DB, frontend code, or browser automation behavior is changed.

## Requirements

1. Archive `docs/superpowers/plans/2026-06-07-ai-rule-regression.md` as complete.
2. Archive `docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md` as stale/complete after focused verification.
3. Archive `docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md` as superseded.
4. Add a new active `CloakBrowser validation/hardening` plan that reflects current state:
   - browser abstraction already exists
   - main callers already use `create_browser_page`
   - unit tests pass with `PYTHONPATH=.`
   - default backend and live linux.do behavior still need validation
   - live validation requires explicit user approval
5. Update `docs/superpowers/backlog-status-2026-06-08.md` with the new active plan state and next task order.
6. Run focused verification commands and record results in the plan.
7. End with no active Trellis task and a clean worktree.

## Non-goals

- No live Linux.do browser access.
- No CloakBrowser real login/profile test.
- No Watch rule tuning.
- No CDKey feature changes.
- No production scan.

## Acceptance Criteria

- Active Superpowers plans contain only the new CloakBrowser validation/hardening plan.
- Archived plan directory contains the three superseded/complete plans.
- Backlog status says Watch AI regression and Watch scoring accuracy are complete/stale.
- Focused tests pass:
  - `pytest content_watch/tests/test_ai_rule_regression.py -q`
  - `pytest content_watch/tests/test_source_scope.py content_watch/tests/test_rules.py content_watch/tests/test_eval_sampling.py content_watch/tests/test_store.py -q`
  - `pytest watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py watch_runtime/tests/test_ticks_experiments_db.py watch_runtime/tests/test_assembly.py -q`
  - `pytest web_admin/tests/test_watch_api.py web_admin/tests/test_watch_tuning.py web_admin/tests/test_settings_api.py -q`
  - `npm run test -- RuleEditorPage.test.tsx CDKeyPage.test.tsx`
  - `PYTHONPATH=. pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q`
  - The plain browser test invocation without `PYTHONPATH=.` is documented as the next harness issue, not hidden.
