# Keyword False-Reject Research

## Scope

Research whether short Codex/tool capability questions are being missed by the current keyword watch rule.

## Candidate False-Reject Titles

- codex windows 版本没有 computer use 吗
- codex cli 支持截图识别吗
- claude code 和 codex 哪个支持本地工具调用
- codex 现在能不能自动操作浏览器

## Constraints

- Do not add keywords from one-off examples.
- Do not add broad terms that increase false positives.
- Prefer fixture-only evaluation before production rule changes.

## Regression Result

```text
pytest content_watch/tests/test_ai_rule_regression.py -q
7 passed in 0.23s
```

## Candidate Scores

Scored with `content_watch.rule_io.rules_from_export_payload`, `content_watch.rules.score_item`, and the current `content_watch/tests/fixtures/ai_rule_regression.json` rule export.

```text
codex windows 版本没有 computer use 吗
matched=True total_score=3.0 signal_score=3.0 reasons=['include_keyword:codex:3.0']

codex cli 支持截图识别吗
matched=True total_score=3.0 signal_score=3.0 reasons=['include_keyword:codex:3.0']

claude code 和 codex 哪个支持本地工具调用
matched=True total_score=6.0 signal_score=6.0 reasons=['include_keyword:claude:3.0', 'include_keyword:codex:3.0']

codex 现在能不能自动操作浏览器
matched=True total_score=3.0 signal_score=3.0 reasons=['include_keyword:codex:3.0']
```

## Decision

`observe`

The current keyword rule already catches all four short Codex/tool capability titles. There is no evidence for a production rule change or fixture expansion in this task.
