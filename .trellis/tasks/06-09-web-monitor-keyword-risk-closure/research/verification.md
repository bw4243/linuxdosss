# Verification

## Scope

Verified weeks 5-6 keyword monitoring risk closure:

- pure LLM-first runtime path;
- per-rule semantic verdict handling;
- rule-level notification channel routing;
- historical hit visibility after rule edits;
- focused regression coverage.

No live scan, live push, browser, production database, or precision/recall broadening validation was run.

## TDD Evidence

- Historical hit visibility:
  - RED: `content_watch/tests/test_store.py` showed `list_recent_hits_with_details()`, `count_hits()`, `get_hit_detail()`, `list_recent_hit_titles()`, and `list_rule_summaries()` lost rows or names after a rule edit changed `rule_hash`.
  - GREEN: `content_watch/store.py` now resolves current and historical rule hashes through `watch_rules` plus `watch_rule_versions` snapshots.

- Per-rule semantic verdicts:
  - RED: `watch_runtime/tests/test_ticks.py::test_run_scan_tick_applies_semantic_verdict_per_rule` showed same-topic two-rule hits shared one topic-level semantic verdict.
  - GREEN: `watch_runtime/ticks.py` now stores semantic verdicts by `(topic_id, rule_hash)` and judges keyword hits per rule.

- Rule-level notification channels:
  - RED: `watch_runtime/tests/test_ticks.py::test_run_scan_tick_passes_rule_notify_channels_to_dispatch` showed `dispatch_one()` received an empty channel tuple.
  - GREEN: `run_scan_tick()` now passes `verdict.rule.notify_channels` into `PushStrategy.dispatch_one()`.

- Pure LLM-first coverage:
  - Added runtime coverage proving a pure `matching_mode="llm_first"` rule reaches `semantic_judge.batch_judge(..., fail_closed=True)` and can persist/dispatch an approved hit without keyword rules.

- Focused regression command:
  - RED: `tests/test_check_web_monitor.py` failed until `scripts/check_web_monitor.py` included `watch_runtime/tests/test_ticks.py` and `content_watch/tests/test_store.py`.
  - GREEN: the command list test passed and the full script ran those commands.

## Commands

```bash
pytest watch_runtime/tests/test_ticks.py content_watch/tests/test_store.py tests/test_check_web_monitor.py -q
```

Result:

```text
50 passed
```

```bash
pytest web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py -q
```

Result:

```text
127 passed, 20 warnings
```

Warnings are existing JWT HMAC key length warnings in `web_admin/tests/test_settings_api.py`.

```bash
pytest watch_runtime/tests -q
```

Result:

```text
91 passed
```

```bash
python3 scripts/check_web_monitor.py
```

Result:

```text
tests/test_watch_monitor_status.py: 4 passed
watch_runtime/tests/test_cdkey_schedule.py: 3 passed
content_watch/tests/test_cdkey_store.py: 14 passed
watch_runtime/tests/test_cdkey_tick.py: 14 passed
watch_runtime/tests/test_ticks.py: 19 passed
content_watch/tests/test_store.py: 30 passed
content_watch/tests: 545 passed
watch_runtime/tests: 91 passed
web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py: 127 passed, 20 warnings
web_admin/frontend CDKeyPage.test.tsx: 5 passed
```

## Independent Review

Review subagent: `019ea86e-9d61-7521-a7f7-ea7903a6746f`.

Result:

```text
Critical: none.
Important: none.
No Critical/Important, allowed to archive.
```

Nice-to-have note:

- `(topic_id, rule_hash)` is accepted for this stage. If future work needs independent verdicts for two rules with identical matcher hashes but different names, prompts, or routing, that should be a separate design.

## Acceptance

- Pure `llm_first` remains opt-in and fail-closed.
- Same-topic semantic verdicts are no longer shared across different dispatching rules.
- Rule-level `notify_channels` reach instant dispatch.
- Historical hit rows remain visible after rule edits change `rule_hash`.
- Web Admin hit history preserves the resolved historical `rule_name` returned by the store.
- Focused regression script includes keyword risk-closure checks.
- No broad keyword scoring, precision, or recall behavior was intentionally changed.
