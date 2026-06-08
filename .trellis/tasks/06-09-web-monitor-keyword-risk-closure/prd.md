# Web Monitor Keyword Risk Closure

## Objective

Implement weeks 5-6 of the Web Monitor Long-Term Optimization Design:

- prove pure LLM-first rules can reach the LLM path;
- keep semantic verdicts tied to the specific rule that produced a hit;
- pass rule-level notification channels to dispatch;
- keep historical hits visible after rule edits change a rule hash.

## Scope

In scope:

- focused runtime tests for LLM-first, per-rule semantic verdicts, and notify channel routing;
- store/API read-model tests for historical hit visibility;
- minimal runtime/store implementation;
- focused regression command update;
- verification, review, and archive.

Out of scope:

- broad keyword tuning;
- rule editor UI changes;
- new live scan or live push validation;
- changing default keyword matching behavior;
- promoting LLM-first as the default matching mode.

## Acceptance Criteria

- A pure `matching_mode="llm_first"` rule can call `semantic_judge.batch_judge(..., fail_closed=True)` even when there are no keyword rules.
- Same-topic hits from different rules can persist different semantic outcomes.
- `WatchRule.notify_channels` reaches `PushStrategy.dispatch_one()` for instant dispatch.
- Old hits remain visible in store and Web Admin hit history after a rule edit changes `rule_hash`.
- Focused regression command includes the keyword risk-closure tests.
- `python3 scripts/check_web_monitor.py` passes.
