# Watch Tuning Runbook

## Read Quality Metrics

```bash
curl -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/quality/rules?rule=ai"
```

## Generate Suggestions

```bash
curl -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/tuning/suggestions?rule=ai&generate=true"
```

## Validate A Suggestion

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/tuning/suggestions/1/validate"
```

For medium-risk suggestions:

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/tuning/suggestions/1/validate?run_noop_scan=true"
```

## Apply A Validated Low-Risk Suggestion

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/tuning/suggestions/1/apply"
```

## Roll Back Latest Applied Tuning

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/watch/rules/ai/rollback"
```

## Fixture Sync

Fixture sync is explicit maintainer work. Do not run it from a background job.

```bash
python3 scripts/export_watch_eval_fixture.py \
  --db user_data/web_admin.db \
  --rule ai \
  --out /tmp/ai_rule_regression_export.json
```

Review the exported file before copying selected samples into
`content_watch/tests/fixtures/ai_rule_regression.json`.

## Observation Loop

After a production run, do this before adding more keywords:

1. Label new pushed hits as `relevant` or `irrelevant`.
2. Label new LLM rejects, especially false rejects that should have notified.
3. Re-read metrics:

```bash
python3 -c "from dataclasses import asdict; from web_admin.services.watch_tuning import WatchTuningService; print(asdict(WatchTuningService('user_data/web_admin.db').quality_summary('ai')))"
```

4. Generate suggestions only after repeated evidence appears:

```bash
python3 -c "from web_admin.services.watch_tuning import WatchTuningService; svc=WatchTuningService('user_data/web_admin.db'); print([s.id for s in svc.generate_suggestions('ai')])"
```

Do not apply broad tokens, single-sample phrases, or account/API substrings
without no-op validation and manual review. If `approved_precision` stays high
but `llm_false_reject_count` rises, prefer LLM prompt tuning over keyword
expansion.

## Recent-Window Quality Check

Use cumulative quality for long-term trend and a recent feedback window for
release decisions after guardrail changes:

```bash
python3 -c "from dataclasses import asdict; from web_admin.services.watch_tuning import WatchTuningService; print(asdict(WatchTuningService('user_data/web_admin.db').quality_summary('ai', feedback_limit=30)))"
```

Do not treat cumulative precision as the only gate after old false positives
have already been labeled. Recent-window precision is the release signal.

## Low-Signal No-Op Hit Review

Before a real production push after no-op validation, review new hit titles for:

- account/resource access: `team`, `plus`, `sso`, `账号`, `号池`, `子号`, `额度`, `速蹬`, `猛蹬`
- login and verification: `手机号验证`, `验证教程`, `跳过验证`
- payment/subscription: `订阅`, `扣款`, `退款`, `礼品卡`, `支付`
- relay/API procurement: `中转`, `反代`, `公益站`, `API获取`, relay-style `中转API`

Treat these as evidence requiring final-stage review. Do not add broad keywords
or apply phrase suggestions from these titles unless repeated non-account
model/tool evidence exists.
