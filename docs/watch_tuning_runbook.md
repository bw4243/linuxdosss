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
