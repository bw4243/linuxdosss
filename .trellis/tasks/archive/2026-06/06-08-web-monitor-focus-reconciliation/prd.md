# Web Monitor Focus Reconciliation PRD

## Goal

Update planning state so the next two weeks focus only on Web monitoring: keyword rules and CDKey.

## Requirements

1. Backlog status must identify keyword monitoring and CDKey as the only active investment areas.
2. CloakBrowser live validation must remain a gated future task, not part of this two-week plan.
3. Web Admin platform expansion, work-area collaboration, high-availability deployment, and Phase 3 roadmap must remain out of scope.
4. `Plans.md` must not suggest Web Admin UI or Phase 3 platform work is active.

## Acceptance Criteria

1. `docs/superpowers/backlog-status-2026-06-08.md` points to the Web monitor two-week plan.
2. `Plans.md` points to the same Web monitor focus and to the backlog-status file as authority.
3. `python3 ./.trellis/scripts/task.py list` contains only this reconciliation task while it is active.
4. `rg -n "Web Admin UI.*active|Phase 3.*active|M12 .*🚧|workspace|HA deployment" Plans.md docs/superpowers/backlog-status-2026-06-08.md` returns no output.
