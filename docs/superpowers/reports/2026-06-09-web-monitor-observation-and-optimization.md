# Web Monitor Observation and Optimization Plan - 2026-06-09

## Report Metadata

- Date: 2026-06-09
- Observer: Codex
- Environment: local workspace `/home/oa/Develop/linuxdosss`
- Database path: `user_data/web_admin.db`
- Observation window: latest persisted rows through `2026-06-08T14:29:04Z`

## Snapshot Command

```bash
python3 scripts/watch_monitor_status.py --db user_data/web_admin.db
```

The command opened the SQLite database read-only. It did not trigger a live scan,
browser session, notification push, manual claim, or automatic claim.

## Keyword Monitor

- Runs total: 77
- Hits total: 116
- Pending hits: 0
- Notified hits: 84
- Skipped hits: 32
- Latest run time: `2026-06-08T14:28:41.541993+00:00`
- Latest source: `latest`
- Latest collector: `api`
- Latest error: none

## CDKey Monitor

- Enabled: true
- Mode: `push_only`
- Configured CDKey interval: 1 minute
- Global watch interval: 9 minutes from `user_data/web_admin_watch_profile.json`
- Effective minimum interval: 9 minutes
- Detections total: 0
- Manual claim queue count: 0
- Claim events total: 0
- Runs total: 1
- Latest run time: `2026-06-08T14:29:04.723477+00:00`
- Latest run result: fetched 30, candidate 1, detected 0, pushed 0, claimed 0
- Latest detection: none
- Latest error: none

## Findings

### Healthy Signals

- Keyword pipeline has no pending backlog and no latest run error.
- CDKey is enabled but remains safe: `push_only` mode and
  `risk_acknowledged=false`.
- CDKey has no manual claim queue backlog and no claim events.
- Local evidence still supports the current no-go auto-claim state.

### Problems Observed

1. The latest keyword and CDKey runs are stale relative to the 9-minute global
   scan interval. At observation time `2026-06-09T04:20:27Z`, both latest runs
   were more than 13 hours old.
2. The read-only status command does not report `observed_at`, global watch
   interval, effective CDKey cadence, or stale-run warnings. Operators must
   manually compare timestamps and profile values.
3. The CDKey latest run had `candidate_count=1` and `detected_count=0`, but the
   status command does not classify this as healthy, warning, or informational.
4. A local process check after the first optimization found no Web Admin/watch
   runtime process candidate. The only matching process was the read-only status
   command itself.

## Optimization Decision

Do not change keyword rules, CDKey detection rules, scan cadence, or auto-claim
behavior in this task. The observation did not prove a keyword false positive,
keyword false negative, CDKey detection miss, push failure, claim failure, or
risk-control failure.

Optimize the read-only observation tool instead:

1. Add `observed_at` to the snapshot.
2. Read the watch profile beside the database by default and expose:
   - `global_scan_interval_minutes`;
   - `effective_min_interval_minutes`;
   - `bounded_by_global_scan`;
   - `cadence_note`.
3. Read source-level interval configuration when present so keyword stale
   health uses `max(global_scan_interval_minutes, source_interval_minutes)` for
   the latest source.
4. Add health sections for keyword and CDKey:
   - `stale`;
   - `age_minutes`;
   - `expected_interval_minutes`;
   - `expected_interval_source`;
   - `basis`;
   - `severity`;
   - `warnings`.
5. Add a local runtime process diagnostic that reports whether a likely
   Web Admin/watch runtime process is present, without starting one.
6. Classify CDKey candidate-without-detection as informational unless paired
   with repeated runs, errors, or detections that failed to push.

## Acceptance Criteria

- `scripts/watch_monitor_status.py` remains read-only and does not write to the
  database.
- Running the command on the current local database clearly reports stale
  keyword and CDKey runs.
- CDKey cadence is visible in the same snapshot used for observation reports.
- Existing Web Monitor regression still passes.
- CDKey auto-claim gate remains `no_go`, default mode remains `push_only`, and
  `risk_acknowledged_default=false`.

## Post-Optimization Verification Snapshot

After the observation tool update, the same command reports:

- `observed_at`: present.
- `schedule.global_scan_interval_minutes`: 9.
- `sources.intervals`: `{}` because no local
  `user_data/web_admin_watch_sources.json` exists.
- `runtime.process.likely_running`: false.
- `runtime.process.matches`: `[]`.
- `runtime.warnings`: `["runtime_process_not_detected"]`.
- `keyword.health.stale`: true.
- `keyword.health.age_minutes`: 850 at verification time.
- `keyword.health.expected_interval_minutes`: 9.
- `keyword.health.expected_interval_source`: `global`.
- `keyword.health.basis`: `latest`.
- `keyword.health.warnings`:
  `["keyword_latest_run_stale", "runtime_process_not_detected"]`.
- `cdkey.cadence.effective_min_interval_minutes`: 9.
- `cdkey.health.stale`: true.
- `cdkey.health.age_minutes`: 849 at verification time.
- `cdkey.health.expected_interval_minutes`: 9.
- `cdkey.health.expected_interval_source`: `cdkey_cadence`.
- `cdkey.health.basis`: `latest`.
- `cdkey.health.warnings`:
  `["cdkey_latest_run_stale", "cdkey_candidates_without_detection",
  "runtime_process_not_detected"]`.

The observed runtime staleness and likely local cause are now explicit in the
read-only snapshot: no local Web Admin/watch runtime process was detected. The
remaining action is operational: if continuous local monitoring is expected, the
Web Admin/watch runtime process needs to be started or investigated deliberately.
This report does not start it because that could trigger live scans,
notification pushes, or CDKey monitoring actions outside the read-only
observation scope.

## Authorized Live Watch Start

After operator approval, Web Admin was started locally with the existing
development profile and `/watch/start` was called once.

Observed live results:

- `/watch/start`: `{"detail":"Watch started"}`.
- `/watch/status` after the first scan:
  - `running=true`;
  - `hits_total=116`;
  - `pending_count=0`;
  - `last_error=null`.
- New keyword run:
  - `id=78`;
  - `run_at=2026-06-09T05:21:26.564069+00:00`;
  - `source_key=latest`;
  - `fetched_count=30`;
  - `hit_count=7`;
  - `notify_count=0`;
  - `error=null`.
- New CDKey run:
  - `id=2`;
  - `run_at=2026-06-09T05:22:27.319620+00:00`;
  - `source_key=latest`;
  - `candidate_count=0`;
  - `detected_count=0`;
  - `pushed_count=0`;
  - `claimed_count=0`;
  - `error=null`.

The watch service was then stopped deliberately to avoid repeated live external
requests while the observation findings were analysed.

## Live Findings

The live scan resolved the original stale-runtime observation, but exposed two
follow-up issues:

1. The collector encountered a Cloudflare challenge and attempted a browser
   fallback, but the local optional dependency was unavailable:
   `No module named 'cloakbrowser'`. This opened the circuit breaker for the
   fallback path. This is an operational dependency/collector-hardening item,
   not a CDKey auto-claim blocker.
2. The keyword scan produced 7 rows with `status=pending` and
   `judge_status=skipped_no_content`. Their evaluation observations had
   `semantic_status=skipped_no_content` and `disposition=hit`. These rows should
   not enter the pending push queue because no full content was available for
   semantic judging.

## Second Optimization Decision

Treat `skipped_no_content` as a non-dispatchable runtime status even when the
semantic verdict object is fail-open (`approved=True`). This keeps the semantic
judge resilient to missing content while preventing queue pollution and
accidental batch pushes.

Implemented safeguards:

1. `watch_runtime/ticks.py` now persists no-content semantic verdicts as
   `status=skipped`, records evaluation disposition `skipped`, and does not call
   instant dispatch for those hits.
2. `content_watch/store.py` now respects the caller-provided hit status on
   `REFRESH` and `NEW` conflict paths. The default is still `pending`, but
   explicit semantic skips are no longer overwritten by storage upsert logic.
3. `content_watch/push.py` now drains historical non-dispatchable semantic
   rows such as `pending + judge_status=skipped_no_content` and
   `pending + judge_status=rejected` by marking them `skipped` instead of
   dispatching them. Only `None`, `approved`, and fail-open judge statuses are
   eligible for push dispatch.
4. `content_watch/store.py` base schema now includes the judge metadata columns
   already required by the migration path, so fresh in-memory/new stores behave
   consistently with migrated databases.
5. The 7 local residual rows created by the authorized observation run were
   repaired from `pending` to `skipped`.

## Final Verification Snapshot

Final read-only status after the fix and local residual repair:

- `observed_at`: `2026-06-09T05:34:32.451611+00:00`.
- `runtime.process.likely_running`: true.
- Keyword:
  - `runs_total`: 78;
  - `hits_total`: 123;
  - `pending_count`: 0;
  - `notified_count`: 84;
  - `skipped_count`: 39;
  - `latest_error`: none;
  - `health.stale`: false;
  - `health.severity`: `ok`;
  - `health.warnings`: `[]`.
- CDKey:
  - `mode`: `push_only`;
  - `risk_acknowledged`: false;
  - `runs_total`: 2;
  - `detections_total`: 0;
  - `manual_claim_queue_count`: 0;
  - `claim_events_total`: 0;
  - `health.stale`: false;
  - `health.severity`: `ok`;
  - `health.warnings`: `[]`.

Regression checks:

- `pytest watch_runtime/tests/test_ticks.py -q -k "skips_no_content_semantic_verdict"`
- `pytest content_watch/tests/test_push.py -q -k "skipped_no_content_pending"`
- `pytest content_watch/tests/test_push.py -q -k "rejected_pending"`
- `pytest content_watch/tests/test_store.py -q -k "refresh_resets_status_to_pending or refresh_preserves_explicit_skipped"`
- `pytest content_watch/tests/test_push.py content_watch/tests/test_store.py content_watch/tests/test_store_migration.py watch_runtime/tests/test_ticks.py tests/test_watch_monitor_status.py -q`
- `python3 scripts/check_cdkey_auto_claim_gate.py`
- `python3 scripts/check_web_monitor.py`

All checks passed. CDKey auto-claim remains a no-go:
`decision=no_go`, `default_mode=push_only`,
`risk_acknowledged_default=false`.

## Follow-Up Task 1: Browser Fallback Health

Started from
`docs/superpowers/plans/2026-06-09-web-monitor-next-tasks.md` Task 1.

Change made:

- `LinuxDoAPIClient` now records browser fallback health after fallback import
  failure, page creation failure, and successful fallback page creation.
- `scripts/watch_monitor_status.py` now reports
  `runtime.browser_fallback` from persisted watch run errors and adds
  `browser_fallback_unavailable` to keyword health warnings when the latest
  watch run indicates browser fallback failure.

Regression checks:

- `pytest tests/test_api_scraper_browser_fallback.py -q`
- `pytest tests/test_watch_monitor_status.py -q -k "browser_fallback_missing_dependency"`
- `pytest tests/test_api_scraper_browser_fallback.py tests/test_watch_monitor_status.py -q`
- `pytest tests/test_check_web_monitor.py tests/test_api_scraper_browser_fallback.py tests/test_watch_monitor_status.py -q`
- `python3 scripts/check_cdkey_auto_claim_gate.py`
- `python3 scripts/check_web_monitor.py`

## Follow-Up Task 2: CDKey Receive-Link Regression

Started from
`docs/superpowers/plans/2026-06-09-web-monitor-next-tasks.md` Task 2.

Change made:

- Added parser regression coverage for a Linux.do topic body containing
  `https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e`.
- Added prefilter regression coverage proving the canonical receive URL itself
  is enough to mark text as a CDKey candidate.
- Added parameterized parser regression coverage for title, excerpt, body,
  reply, HTML href, markdown, query/fragment, and whitespace-after-scheme
  variants using the real receive UUID shape.
- Added CDKey scan regression coverage for a topic whose title does not mention
  CDKey but whose excerpt contains the receive URL. The scan records
  `candidate_count=1`, `detected_count=1`, `found_in=excerpt`, and pushes the
  detection in push-only mode. The test also asserts the push payload contains
  both the receive URL and source topic URL.

No production parser/runtime code change was required; existing behavior already
covered this receive-link shape; this task locks that behavior with focused
regression tests.

Regression checks:

- `pytest content_watch/tests/test_cdkey.py -q -k "shared_topic_body_shape or receive_url_without_cdkey_word"`
- `pytest watch_runtime/tests/test_cdkey_tick.py -q -k "receive_url_from_excerpt"`
- `pytest content_watch/tests/test_cdkey.py watch_runtime/tests/test_cdkey_tick.py -q`
- `python3 scripts/check_cdkey_auto_claim_gate.py`

## Follow-Up Task 3: CDKey Candidate Miss Observability

Started from
`docs/superpowers/plans/2026-06-09-web-monitor-next-tasks.md` Task 3.

Change made:

- `scripts/watch_monitor_status.py` now inspects recent CDKey runs and promotes
  health severity to `warning` when at least three recent runs had
  `candidate_count > 0` and `detected_count == 0`.
- `/watch/cdkey/summary` now returns a `health` object with warning codes, so
  the Web Admin UI can surface repeated candidate misses without parsing raw
  scan history.
- `CDKeyPage.tsx` now renders a compact status row for
  `cdkey_repeated_candidates_without_detection`.

This only changes observability. CDKey automatic claim remains disabled by
default and gated by the existing no-go safety check.

Regression checks:

- `pytest tests/test_watch_monitor_status.py -q -k latest_cdkey_candidate_miss`
- `pytest tests/test_watch_monitor_status.py -q -k repeated_cdkey_candidates`
- `pytest tests/test_watch_monitor_status.py -q`
- `pytest web_admin/tests/test_watch_api.py -q -k latest_candidate_miss`
- `pytest web_admin/tests/test_watch_api.py -q -k "cdkey_summary or repeated_candidate_misses"`
- `(cd web_admin/frontend && npm test -- src/pages/__tests__/CDKeyPage.test.tsx)`
- `pytest tests/test_watch_monitor_status.py web_admin/tests/test_watch_api.py -q -k "cdkey"`
- `python3 scripts/check_cdkey_auto_claim_gate.py`

## Follow-Up Task 4: Watch Observe-Once Helper

Started from
`docs/superpowers/plans/2026-06-09-web-monitor-next-tasks.md` Task 4.

Change made:

- Added `scripts/watch_observe_once.py` with a pure
  `build_observation_summary(...)` helper for start/stop/final-status
  reporting.
- Added an explicit CLI safety gate: without `--confirm-live-watch`, the script
  exits with code `2` and prints
  `Refusing to start live watch without --confirm-live-watch`.
- Added confirmed-run orchestration that calls `/watch/start`, checks
  `/watch/status`, calls `/watch/stop`, and checks final `/watch/status`.
  Verification used injected fake requests only; no live watch was started.

This task does not change keyword rules, CDKey detection, push, claim, or
auto-claim behavior.

Regression checks:

- `pytest tests/test_watch_observe_once.py -q`
- `python3 scripts/watch_observe_once.py --help`
- `python3 scripts/check_cdkey_auto_claim_gate.py`

## Follow-Up Task 5: CDKey Manual-Claim Readiness

Started from
`docs/superpowers/plans/2026-06-09-web-monitor-next-tasks.md` Task 5.

Change made:

- `/watch/cdkey/summary` now returns `manual_claim_ready` and
  `manual_claim_blockers`.
- Manual claim readiness is true only when `risk_acknowledged=true` and a
  `cdkey_claim_executor` exists in the watch runtime.
- If runtime construction fails while reading the summary, readiness degrades
  to blocked with `claim_executor_unavailable` instead of failing the whole
  summary response.
- The CDKey page now renders an independent manual-claim readiness row. When
  blocked, it shows the blocker reason, such as `风险确认未完成`.

This only improves operator visibility for the push-only/manual workflow. It
does not enqueue claims, execute claims, enable auto-claim, or change CDKey
detection and push behavior.

Regression checks:

- `pytest web_admin/tests/test_watch_api.py -q -k "manual_claim"`
- `pytest web_admin/tests/test_watch_api.py -q -k "cdkey_summary or cdkey"`
- `pytest content_watch/tests/test_cdkey_claim.py -q`
- `(cd web_admin/frontend && npm test -- src/pages/__tests__/CDKeyPage.test.tsx)`
- `python3 scripts/check_cdkey_auto_claim_gate.py`
- `python3 scripts/check_web_monitor.py`

## Follow-Up Task 6: Auto-Claim Gate Blockers

Started from
`docs/superpowers/plans/2026-06-09-web-monitor-next-tasks.md` Task 6.

Change made:

- `scripts/check_cdkey_auto_claim_gate.py` now returns explicit `blockers`.
- The current repository reports only
  `validated_live_receive_har_required`, because no sanitized live
  browser-exported receive HAR exists.
- Unsafe default settings are now reported with dedicated blockers:
  `default_mode_must_remain_push_only` and
  `risk_acknowledged_default_must_remain_false`.
- `docs/cdkey_claim_protocol.md` now documents blocker code meanings.

This task does not change claim transport, detection, push, runtime behavior,
or CDKey defaults. Auto-claim remains gated and disabled by default.

Regression checks:

- `pytest tests/test_cdkey_auto_claim_gate.py -q`
- `python3 scripts/check_cdkey_auto_claim_gate.py`
