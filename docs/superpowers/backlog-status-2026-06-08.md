# Backlog Status - 2026-06-08

## Current State

- CDKey monitor is implemented, accepted, and documented in `docs/cdkey_release_notes.md`.
- Watch quality tuning, low-signal follow-up, next-week quality, and final-stage precision hardening have archived Trellis evidence.
- Watch AI rule regression is implemented and covered by `content_watch/tests/test_ai_rule_regression.py`.
- Watch keyword scoring accuracy Slice 1 is implemented/stale and covered by source-scope, eval, runtime, Web Admin, and frontend tests.
- The latest Watch observation says not to start another precision-hardening implementation task without new repeated evidence.
- No active Trellis task should point to completed CDKey or completed Watch precision plans.
- Legacy Watch Admin Phase 3 platform tasks are superseded by the current architecture convergence and should not remain active.

## Active Future Work

- `docs/superpowers/plans/2026-06-08-web-monitor-two-week-roadmap.md`: current two-week focus for Web monitoring only, covering keyword monitoring and CDKey.
- CloakBrowser live linux.do validation is a gated future task only if the user explicitly approves browser access to linux.do; it is not part of the current Web monitoring focus.
- No Watch Admin Phase 3 workspace/HA/web-admin platform task should remain active.

## Recommended Next Tasks

1. Reconcile planning state so Web monitoring is the only active investment area.
2. Run keyword false-reject research for short Codex/tool capability questions.
3. Observe CDKey production behavior before adding new CDKey features.
4. Add or document a focused Web monitoring regression command.

## Do Not Start Yet

- Do not add more Watch keywords without repeated unmatched relevant evidence.
- Do not start another Watch precision-hardening task without repeated false-approval evidence.
- Do not expand CDKey auto-claim behavior without real failure/risk evidence.
- Do not run live CloakBrowser/linux.do validation without explicit user approval.
