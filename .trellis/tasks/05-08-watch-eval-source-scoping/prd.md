# Watch eval source scoping

## Goal

Make the offline evaluator compute trustworthy per-rule and per-source quality numbers.

## Requirements

* Score each rule only against items from sources that match that rule's `source_expr`.
* Preserve distinct items when the same `topic_id` appears under different `source_key` values.
* Fix per-source aggregation so `rules_evaluated` counts only enabled rules that apply to that source.
* Add targeted regression tests for source scoping and cross-source dedup behavior.

## Acceptance Criteria

* [ ] A source-scoped rule is never evaluated against unrelated-source items.
* [ ] The evaluator uses a stable unique key that does not collapse `(source_key=A, topic_id=X)` with `(source_key=B, topic_id=X)`.
* [ ] `items_scored`, `items_total`, `items_unique`, and `rules_evaluated` reflect the scoped dataset.
* [ ] Regression tests cover source scoping, cross-source topic collisions, and per-source rule counts.

## Out of Scope

* New ranking heuristics.
* Changes to runtime dispatch, dedup, or GUI code.

## Suggested Verification

* Run `content_watch/tests/test_eval_harness.py`.
* If helpful, add a minimal fixture with overlapping topic IDs across two sources.
