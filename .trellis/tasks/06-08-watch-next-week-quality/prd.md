# Watch next-week quality loop

## Goal

Stabilize the `ai` watch quality loop by measuring recent-window quality, protecting substantive AI/tool posts from false rejects, and keeping low-signal account-resource topics out of production pushes and durable tuning suggestions.

## Scope

1. Add recent-window metrics or a repeatable recent-window query.
2. Add false-reject protection tests for AI workflow/model/tool/project-experience posts.
3. Tune final-stage prompt/guardrail only after failing tests.
4. Run no-op validation before any real scan.
5. Run at most one real observation scan after backup and suggestion checks.
6. Label final-stage observations and sync durable fixture evidence.
7. Record week-end decision.

## Non-goals

- No broad keyword additions.
- No automatic suggestion application.
- No dashboard/UI work.
- No repeated real scans in one session.
- No collector rewrite.

## Acceptance Criteria

- Focused semantic and fixture tests pass.
- Recent-window quality is computed and documented.
- No-op validation is reviewed with hit status, stage, and semantic reason.
- Any real scan has a DB backup first and is followed by observation labels.
- Suggestion queue remains clean unless manually accepted.
- Runtime artifacts are not committed.
