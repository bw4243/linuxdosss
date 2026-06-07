# watch tab modularization and hardening

## Goal

Reduce watch-tab complexity, make the generic-rule tuning configurable, add a clean-checkout regression workflow, and add focused semantic-judge unit tests without changing observed behavior.

## What I already know

* `linux_do_gui_watch_tab.py` is the current monolith and is close to 3000 lines.
* The watch rule engine currently has a hardcoded generic-keyword set and a hardcoded threshold floor.
* The prior issue was caused by a clean checkout hiding a missing file / commit gap.
* `ContentSemanticJudge` currently has stronger integration coverage than unit coverage.

## Assumptions (temporary)

* `linux_do_gui_watch_tab.py` should stay as a thin compatibility facade so existing imports keep working.
* Generic-keyword tuning should be configurable via existing app config / env plumbing.
* The clean-checkout workflow should be scriptable and runnable locally in CI-like conditions.

## Requirements (evolving)

* Split watch-tab code into these modules:
  * `watch_tab_controller.py`
  * `watch_tab_exports.py`
  * `watch_tab_history.py`
  * `watch_tab_widgets.py`
* Keep `linux_do_gui_watch_tab.py` as a compatibility export layer.
* Move hardcoded generic-keyword tuning into config/settings.
* Add a clean-checkout validation script that creates a git worktree and runs watch-related tests.
* Add unit tests for `ContentSemanticJudge` covering fail-open, prompt clipping, and malformed `confidence` / `reason` values.

## Acceptance Criteria (evolving)

* [ ] `linux_do_gui_watch_tab.py` is reduced to a thin facade and imports continue to work.
* [ ] Watch-tab behavior passes existing tests after the split.
* [ ] Generic keyword list and threshold floor are configurable, with defaults preserved.
* [ ] A clean-checkout script exists and runs the watch test subset from a fresh worktree.
* [ ] `ContentSemanticJudge` has dedicated unit tests for fail-open, prompt clipping, and invalid JSON fields.
* [ ] Regression tests cover the new split/import paths.

## Definition of Done

* Tests added/updated.
* Full watch-related test suite passes.
* The clean-checkout script is documented or self-describing.
* No behavior regression in the watch GUI or rule engine.

## Technical Approach

* Extract pure formatting/export logic first.
* Extract controller/state logic second.
* Keep UI widgets and history dialog in separate modules.
* Parameterize generic tuning through `Config` → `WatchSettings`.
* Add a small helper script for clean-checkout validation.

## Decision (ADR-lite)

**Context**: One large GUI module and hidden local-state gaps made watch work harder to review and safer to break.

**Decision**: Split the watch tab into four focused modules, keep a compatibility facade, and move generic tuning into config.

**Consequences**: Slightly more imports, but much better SRP, testability, and reviewability.

## Out of Scope

* Behavioral redesign of the watch pipeline.
* New watch features beyond the requested hardening.
* Removing the compatibility facade in this task.

## Technical Notes

* Relevant files: `linux_do_gui_watch_tab.py`, `content_watch/rules.py`, `content_watch/semantic.py`, `ai_comment_core/config.py`, `ai_comment_core/settings.py`, `ai_comment_core/tests/test_watch_settings.py`, `content_watch/tests/test_rules.py`, `content_watch/tests/test_semantic.py`, `scripts/check_watch_clean_checkout.py`.
* Existing task parent: `05-08-watch-quality-optimization`.
