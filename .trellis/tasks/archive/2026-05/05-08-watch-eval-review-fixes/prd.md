# Watch eval review fixes

## Goal

Close the two P1 review gaps in `scripts/check_watch_eval.py` so the offline watch evaluation report is trustworthy and truly read-only.

## Review Findings

1. The harness opens `WatchStore(db_path)` in schema-creating mode, which can migrate or create tables despite the read-only contract.
2. The evaluator ignores `rule.source_expr`, deduplicates items only by `topic_id`, and overcounts rules in per-source summaries.

## Requirements

* Keep the harness read-only against an existing DB path.
* Make per-rule and per-source evaluation source-aware.
* Keep the current CLI/report shape unless a tiny wording fix is needed to match reality.
* Add regression tests for both findings.

## Acceptance Criteria

* [ ] Running the harness does not bootstrap schema or mutate a real DB just to read it.
* [ ] A rule only scores items from sources that match its own `source_expr`.
* [ ] The unique-item key keeps the same `topic_id` from different `source_key` values distinct.
* [ ] Per-source summaries count only rules that actually apply to that source.
* [ ] Eval-harness-focused tests cover the two findings and pass.

## Execution Order

1. `05-08-watch-eval-readonly-contract`
2. `05-08-watch-eval-source-scoping`

Do not work on child 2 before child 1 is complete and verified.

## Out of Scope

* New persistence tables or schema changes.
* Rewriting the full watch pipeline.
* Unrelated tuning in `content_watch/rules.py`, `content_watch/push.py`, or GUI runtime code.

## Technical Notes

* Main target: `scripts/check_watch_eval.py`
* Supporting tests: `content_watch/tests/test_eval_harness.py`
* Reuse `content_watch.store.WatchStore` helpers where possible; prefer a narrow helper or constructor flag over a second ad-hoc DB access path.
