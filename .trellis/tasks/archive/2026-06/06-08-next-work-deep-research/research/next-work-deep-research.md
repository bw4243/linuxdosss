# Next Work Deep Research

Date: 2026-06-08

## Scope

This research re-checks the remaining active backlog after the backlog reconciliation task.
It compares active plan files against the current implementation, focused tests, and archived Watch observation evidence.

## Current Project State

- Worktree before research task creation was clean.
- Current branch: `cloakBrowser`.
- CDKey monitor is implemented, accepted, and documented in `docs/cdkey_release_notes.md`.
- Active Superpowers plans after the previous cleanup:
  - `docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md`
  - `docs/superpowers/plans/2026-06-07-ai-rule-regression.md`
  - `docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md`
- Active Trellis tasks before this research task:
  - `05-11-watch-admin-phase3-longterm`
  - `05-11-phase3-multi-user-workspace`
  - `05-11-phase3-ha-deployment`

## Test Evidence

Focused backend/runtime tests:

```text
pytest content_watch/tests/test_ai_rule_regression.py -q
7 passed

pytest content_watch/tests/test_source_scope.py content_watch/tests/test_rules.py content_watch/tests/test_eval_sampling.py content_watch/tests/test_store.py -q
61 passed

pytest watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py watch_runtime/tests/test_ticks_experiments_db.py watch_runtime/tests/test_assembly.py -q
52 passed

pytest web_admin/tests/test_watch_api.py web_admin/tests/test_watch_tuning.py web_admin/tests/test_settings_api.py -q
153 passed, 26 warnings
```

Frontend tests:

```text
npm run test -- RuleEditorPage.test.tsx CDKeyPage.test.tsx
2 files passed, 9 tests passed
```

Browser abstraction tests:

```text
pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q
failed during collection because root modules were not importable.

PYTHONPATH=. pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q
43 passed
```

Interpretation:

- Watch scoring/regression/eval/tuning features are not merely present; they are covered by passing focused tests.
- Browser abstraction unit tests pass only when the repo root is explicitly on `PYTHONPATH`; this is a test harness issue worth fixing before treating the browser migration as mature.

## Active Plan Assessment

### AI Rule Regression

Plan: `docs/superpowers/plans/2026-06-07-ai-rule-regression.md`

Current evidence:

- `content_watch/tests/test_ai_rule_regression.py` exists.
- `content_watch/tests/fixtures/ai_rule_regression.json` exists.
- Fixture contains:
  - tuned `ai` rule export
  - relevant samples
  - direct irrelevant controls
  - LLM-rejected keyword hits
  - irrelevant approved keyword hits
  - low-signal keyword hits
- Focused test passed: `7 passed`.

Conclusion:

- This plan is complete in current code.
- It should be archived or rewritten as an operational runbook item.
- Do not execute the old plan task-by-task; that would duplicate existing work.

### Watch Keyword Scoring Accuracy

Plan: `docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md`

Current evidence:

- `content_watch/source_scope.py` exists.
- `content_watch/eval_models.py` exists.
- `content_watch/eval_sampling.py` exists.
- Migration `022_add_watch_eval_observations.sql` and rollback exist.
- `content_watch/store.py` has eval observation persistence methods.
- `watch_runtime/ticks.py` records eval observations.
- `web_admin/routers/watch.py` exposes eval observation and feedback endpoints.
- `web_admin/services/runtime_settings.py` maps `WATCH_EVAL_SAMPLE_LIMIT`.
- `web_admin/frontend/src/pages/RuleEditorPage.tsx` defaults new keyword rules to threshold `1`.
- `web_admin/frontend/src/pages/__tests__/RuleEditorPage.test.tsx` asserts the threshold default.
- Focused tests covering this line passed:
  - source/rules/eval/store: 61 passed
  - runtime ticks/assembly: 52 passed
  - Web Admin API/tuning/settings: 153 passed
  - frontend RuleEditor: included in 9 passing frontend tests

Conclusion:

- The plan is mostly complete and stale.
- Remaining value is reconciliation, not implementation.
- Recommended action: create a small cleanup task to mark or archive the plan after checking whether any acceptance item is still missing.

Possible residual issue:

- Browser tests revealed a harness/import-path problem outside this Watch plan.
- No direct failing Watch scoring tests were found in the focused suite.

### CloakBrowser Migration

Plan: `docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md`

Current evidence:

- Migration files already exist:
  - `browser_protocol.py`
  - `browser_factory.py`
  - `selenium_backend.py`
  - `cloakbrowser_backend.py`
  - `cookie_codec.py`
  - `auth_state_store.py`
  - `challenge_handler.py`
  - `cloudflare_detector_adapter.py`
  - `browser_paths.py`
  - `legacy_state_migrator.py`
- Main callers already import `create_browser_page`:
  - `bootstrap_login_profile.py`
  - `refresh_api_cookies.py`
  - `ai_comment_core/api_scraper.py`
  - `linux_do_auto_browse.py`
  - `linux_do_headless.py`
  - `linux_do_gui.py`
- `requirements.txt` includes `cloakbrowser>=0.3.30`.
- README documents CloakBrowser as the default backend.
- Unit tests pass with `PYTHONPATH=.`: 43 passed.

Gaps:

- The planned spike scripts do not exist under `scripts/`.
- No persisted evidence was found for a real CloakBrowser linux.do access spike.
- No evidence was found for persistent profile reuse on a real login.
- No evidence was found for storage-state reuse against the live site.
- No evidence was found for Xvfb/headless live behavior.
- The plan/design originally frames Selenium as a safer fallback/default in places, but current `browser_factory.py` defaults to `cloakbrowser`.
- Browser unit tests fail without `PYTHONPATH=.` because root modules are not importable under the default pytest collection path.

Conclusion:

- This is not a from-zero migration anymore.
- The next CloakBrowser task should be validation/hardening, not implementation.
- Before any further code migration, verify the default backend decision and real runtime behavior.

## Watch Quality Direction

Latest archived Watch evidence:

- `06-08-watch-second-real-observation-research` says:
  - no repeated false-positive category appeared
  - do not start another precision-hardening implementation task now
  - do not add keywords or broad exclude terms
  - one possible false reject exists around short Codex feature/support availability
- Earlier final-stage hardening tasks strengthened filtering for social-hook GPT posts, service-status threads, shallow support/availability posts, and account-resource topics.

Conclusion:

- Do not start another precision-hardening task without new repeated pushed false positives.
- Do not add keywords now.
- If Watch work is chosen, the useful research target is false rejects around short Codex/tool capability questions.
- A read-only/no-op observation is still useful, but only after stale active plans are reconciled so the backlog stays accurate.

## CDKey Direction

Current evidence:

- CDKey monitor is implemented, accepted, and documented.
- CDKey plans were archived in the previous cleanup.

Conclusion:

- CDKey should remain in observation mode.
- Do not expand auto-claim behavior without real production failure, queue, or risk evidence.

## Recommended Next Task Order

### 1. Reconcile and archive stale active plans

This should be the immediate next task.

Actions:

- Archive `2026-06-07-ai-rule-regression.md` as complete.
- Reconcile `2026-06-07-watch-keyword-scoring-accuracy.md` against current code and tests, then likely archive it as complete/stale.
- Rewrite or replace `2026-05-25-cloakbrowser-migration.md` with a smaller validation/hardening plan, because much of the migration already exists.

Reason:

- The active backlog still misrepresents project reality.
- Starting implementation from these old checkbox plans would duplicate existing work.

### 2. CloakBrowser validation/hardening task

Start this only after plan reconciliation.

Proposed scope:

- Fix browser test harness so root browser tests pass without manually setting `PYTHONPATH=.`, or document the required invocation if intentional.
- Decide whether `BROWSER_BACKEND=cloakbrowser` should really be default.
- Add/restore spike scripts or a single structured validation command.
- Run live validation only with explicit user approval:
  - basic linux.do access
  - persistent profile reuse
  - storage-state reuse
  - headless/Xvfb behavior
- Record results in a Trellis research artifact.

Reason:

- CloakBrowser is already wired into main callers.
- The unknown is runtime reliability and safety, not missing abstraction code.

### 3. Watch false-reject research

Start this if Watch quality remains the priority.

Proposed scope:

- Study short Codex/tool capability/support questions like `codex windows版本 没有computer use`.
- Do not add keywords.
- Do not add deterministic precision guardrails.
- Prefer no-op or fixture-only prompt/boundary research.

Reason:

- Latest observation says precision hardening should pause.
- The only new weakness was a possible false reject, not a false approval cluster.

### 4. CDKey production observation

Start only if real CDKey failures appear.

Proposed scope:

- Monitor detection/claim history.
- Collect examples of missed links, duplicate detections, claim errors, or queue accumulation.
- Add functionality only from real evidence.

## Final Recommendation

The next concrete task should be:

`Backlog active-plan reconciliation after deep research`

It should be small and mostly documentation/status work:

1. Archive `AI Rule Regression` active plan.
2. Reconcile and likely archive `Watch Keyword Scoring Accuracy`.
3. Replace the old CloakBrowser migration plan with a current validation/hardening plan.

After that, choose between:

- CloakBrowser validation/hardening, if browser backend reliability is strategic.
- Watch false-reject research, if watch quality is strategic.

Do not start new CDKey work or new Watch precision hardening now.
