# Watch Low-Signal Precision Design

Date: 2026-06-08

## Summary

The watch tuning loop should now shift from recall expansion to precision protection. The latest no-op scan found useful AI/Codex/Figma hits, but also account-resource and "速蹬" style hits. Those titles are not clean keyword misses; they are risky keyword hits that need final-stage rejection, exclusion, or manual review before production push expansion.

## Recommended approach

Use a deterministic low-signal classifier plus fixture coverage.

This is preferable to adding more keywords because current approved precision is already high (`1.0`) and new no-op hits show precision risk. It is also preferable to relying only on LLM prompt tuning because the suggestion generator currently needs local guardrails before it creates new durable rule proposals.

## Components

### Regression fixture

Extend `content_watch/tests/fixtures/ai_rule_regression.json` with `low_signal_keyword_hits`.

This group documents risky keyword-layer hits. They are expected to match the keyword rule, but they should not be treated as automatically relevant. Samples can use `expected_final_label="irrelevant"` for clearly bad hits and `expected_final_label="review"` for ambiguous ones.

### Rule regression test

Extend `content_watch/tests/test_ai_rule_regression.py` with a test that:

- loads `low_signal_keyword_hits`
- asserts each sample keyword-matches the AI rule
- asserts each sample declares `low_signal_category`
- asserts `expected_final_label` is `irrelevant` or `review`

This keeps broad terms such as `team`, `plus`, `sso`, `中转`, and account-resource phrases visible as controlled risks.

### Low-signal classifier

Add a deterministic helper in `web_admin/services/watch_tuning.py`:

- `classify_low_signal_title(title: str) -> LowSignalTitleClassification`

The classifier is intentionally simple. It checks normalized title text for category-specific terms and returns `is_low_signal`, `category`, and `reason`. It does not access the DB, does not call LLMs, and can be unit-tested directly.

### Suggestion generator guardrail

Use the classifier in `WatchTuningService.generate_suggestions()` and `_keyword_suggestions()`.

When a `relevant` `unmatched_sample` is low-signal, the generator must skip durable `add_phrase_or_regex` and repeated-entity `add_keyword` suggestions from that row. This prevents single-sample account-resource topics from resurfacing as pending suggestions after they were already triaged as risky.

## Data flow

1. Runtime observations and human feedback accumulate in `watch_eval_observations` and `watch_eval_feedback`.
2. The generator reads labeled rows through `_labeled_observations("ai")`.
3. Before producing phrase or keyword suggestions, the generator classifies the title.
4. Low-signal rows are retained as feedback and fixture evidence but do not create durable keyword/phrase changes.
5. No-op scan results are reviewed using the fixture and classifier before another real production push.

## Error handling

The classifier should be fail-closed for suggestion generation: blank or malformed titles return `is_low_signal=False`, but matched account-resource terms return low-signal and suppress durable suggestions.

The regression fixture test should fail loudly if the group is missing or malformed.

## Testing

Focused coverage:

- fixture structure and keyword-match behavior
- classifier categories
- suggestion suppression for low-signal unmatched rows
- regression that non-low-signal repeated entities can still generate suggestions

Validation commands:

```bash
pytest content_watch/tests/test_ai_rule_regression.py web_admin/tests/test_watch_tuning.py -q
pytest content_watch/tests/test_rules.py -q
```

## Operational decision

Do not run a real production push as part of this task. Use no-op scans and labeled fixture evidence first.
