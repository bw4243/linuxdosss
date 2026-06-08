# Backlog Status - 2026-06-08

## Current State

- CDKey monitor is implemented, accepted, and documented in `docs/cdkey_release_notes.md`.
- The Web monitor two-week roadmap is completed and archived at `docs/superpowers/plans/archive/2026-06/2026-06-08-web-monitor-two-week-roadmap.md`.
- A focused Web monitoring regression command exists: `python3 scripts/check_web_monitor.py`.
- Keyword false-reject research for short Codex/tool capability questions found that current rules already match the candidate titles.
- CDKey production observation found no current local CDKey production rows; default next state remains push-only observation.
- Runtime health and GUI/API usability reviews found no implementation work justified by current evidence.
- A Web monitoring production observation window ran on 2026-06-08:
  - keyword `latest`: fetched 30, hit 5, notified 2 after one batch push tick, with no implementation evidence.
  - CDKey `latest` push-only: fetched 30, candidate 1, detected 0, claimed 0.
- Watch quality tuning, low-signal follow-up, next-week quality, and final-stage precision hardening have archived Trellis evidence.
- Watch AI rule regression is implemented and covered by `content_watch/tests/test_ai_rule_regression.py`.
- Watch keyword scoring accuracy Slice 1 is implemented/stale and covered by source-scope, eval, runtime, Web Admin, and frontend tests.
- The latest Watch observation says not to start another precision-hardening implementation task without new repeated evidence.
- No active Trellis task should point to completed CDKey or completed Watch precision plans.
- Legacy Watch Admin platform tasks from the archived long-term roadmap are superseded by the current architecture convergence.

## Active Future Work

- No active Superpowers implementation plan remains after the Web monitor two-week roadmap closeout.
- CloakBrowser live linux.do validation is a gated future task only if the user explicitly approves browser access to linux.do; it is not part of the current Web monitoring focus.
- Watch Admin long-term platform tasks for work-area collaboration, high-availability, or web-admin expansion are not scheduled now.

## Recommended Next Tasks

1. Continue natural production monitoring with the current keyword rule and CDKey push-only settings; review accumulated evidence only after repeated keyword misses/false approvals or the first real CDKey detection.

## Do Not Start Yet

- Do not add more Watch keywords without repeated unmatched relevant evidence.
- Do not start another Watch precision-hardening task without repeated false-approval evidence.
- Do not expand CDKey auto-claim behavior without real failure/risk evidence.
- Do not run live CloakBrowser/linux.do validation without explicit user approval.
