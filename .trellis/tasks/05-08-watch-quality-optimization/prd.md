# Watch quality optimization

## Goal

Improve watch hit precision and usefulness by reducing generic-topic noise, adding an offline evaluation loop, and tightening dispatch policy without changing the single-site linux.do scope.

## What I already know

* The watch pipeline is already split into scanner → enrichment → dedup → store → push.
* Dedup is now rehydrated from persisted hits on startup.
* The biggest remaining noise source is generic-only rules such as `gpt`.
* The repo already has unit tests around rules, dedup, push, store, semantic gating, and the GUI watch runtime.

## Assumptions

* Keep the existing storage schema and app architecture.
* Prefer reversible changes and configuration-driven tuning over new subsystems.
* Use existing watch tables and logs as the primary data source for evaluation.

## Requirements

* Add an offline evaluation path for recent watch hits and rules.
* Reduce low-quality hits from overly generic rules.
* Keep duplicate suppression effective after restart.
* Preserve batch push behavior for legitimate low-score hits.
* Add regression coverage for the new behavior.

## Acceptance Criteria

* [ ] A repeatable evaluation command/script reports per-rule and per-source hit quality.
* [ ] Generic-only rules no longer instant-push low-value title/body echoes.
* [ ] Duplicate verdicts are never dispatched.
* [ ] Dedup state survives restart from persisted hits.
* [ ] Regression tests cover the new quality and dispatch behavior.

## Definition of Done

* Tests added/updated.
* Relevant runtime paths and docs updated.
* No unrelated architecture churn.
* Reversible rollout path preserved.

## Technical Approach

Split the work into four small PRs:

1. Evaluation harness for measuring rule quality.
2. Rule tuning and exclusion-signal improvements.
3. Dispatch policy and semantic-gating refinements.
4. Regression pack and cleanup.

## Decision (ADR-lite)

**Context**: Current watch hits are too generic and can re-notify after restart if state is not restored.

**Decision**: Use existing DB-backed watch data, keep the current pipeline, and improve quality through tuning + evaluation rather than a rewrite.

**Consequences**: Faster delivery, lower risk, but some precision gains will depend on better rule curation rather than a new model.

## Out of Scope

* Multi-site support.
* New persistence tables.
* Large GUI redesign.
* Replacing the current watch pipeline.

## Technical Notes

* Key files: `linux_do_gui.py`, `content_watch/dedup.py`, `content_watch/rules.py`, `content_watch/store.py`, `content_watch/semantic.py`.
* Existing spec references are recorded in `implement.jsonl` and `check.jsonl`.
