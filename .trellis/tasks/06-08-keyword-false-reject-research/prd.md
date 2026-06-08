# Keyword False-Reject Research PRD

## Goal

Determine whether short Codex/tool capability questions are false rejects under the current keyword watch rule.

## Requirements

1. Run the existing AI rule regression test.
2. Score candidate Codex/tool titles against the current exported AI watch rule.
3. Record whether implementation is justified.
4. Do not change production rules from one-off examples.

## Acceptance Criteria

1. `pytest content_watch/tests/test_ai_rule_regression.py -q` passes.
2. Research notes include candidate title scores and matched reasons.
3. Decision is one of `observe`, `fixture_only`, or `rule_change`.
