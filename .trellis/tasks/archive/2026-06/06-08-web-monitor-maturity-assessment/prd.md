# Web Monitor Maturity Assessment

## Objective

Assess the current Web monitoring subsystem for the user's active focus area: keyword monitoring and CDKey monitoring.

The assessment must answer:

- What is implemented today?
- How mature is each lane?
- What gaps remain before treating the system as production-stable?
- Which follow-up tasks should come next, and which should not start without more evidence?

## Scope

In scope:

- Keyword monitoring under `content_watch/`, `watch_runtime/`, GUI watch tab, and Web Admin watch APIs.
- CDKey detection, push-only notification, manual claim queue, and auto-claim risk gates.
- Runtime scheduling, failure isolation, persistence, observability, tests, and production observation evidence.
- Superpowers-style workflow usage: subagent-assisted assessment and TDD applicability.

Out of scope:

- CloakBrowser validation.
- Linux.do browsing, liking, AI comment posting, and tray behavior outside Web monitoring.
- Expanding Web Admin into a platform, multi-site support, workspaces, HA, notification center, or analytics.
- Implementing fixes during this assessment.
- Running another live production scan. The report may use read-only code review, focused local tests, and archived production observations.

## Constraints

- Current project direction is single-site Linux.do automation.
- Web monitoring investment should stay focused on keyword monitoring and CDKey monitoring.
- CDKey auto-claim must remain risk-gated and should not be promoted without real receive-link and claim-path evidence.
- For future implementation tasks, use TDD: write a failing behavior test first, verify red, implement minimally, verify green, then refactor.

## Evidence Sources

- Local code review of `content_watch/`, `watch_runtime/`, `web_admin/routers/watch.py`, GUI watch tab files, and CDKey documentation.
- Three read-only subagent assessments:
  - Keyword monitor maturity.
  - CDKey monitor and claim maturity.
  - GUI/API/observability/test maturity.
- Focused regression command:

```text
python3 scripts/check_web_monitor.py
```

- Archived Trellis observations from 2026-06-08:
  - `06-08-web-monitor-production-observation`
  - `06-08-web-monitor-natural-status-review`
  - `06-08-two-week-web-monitor-review`

## Deliverable

Write `research/web-monitor-maturity-assessment.md` with:

- Overall maturity score.
- Scores for keyword monitoring, CDKey push-only, and CDKey auto-claim.
- Functional inventory.
- Architecture and scheduling assessment.
- UI/API/operations assessment.
- Test and production-evidence assessment.
- Gaps ordered by severity.
- Recommended next tasks and explicit non-goals.
