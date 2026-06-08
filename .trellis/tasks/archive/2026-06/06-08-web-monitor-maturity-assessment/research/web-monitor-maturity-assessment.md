# Web Monitor Maturity Assessment

Date: 2026-06-08

## Executive Summary

The Web monitoring subsystem is no longer a prototype. Keyword monitoring has a full scan, enrichment, semantic filtering, deduplication, persistence, push, GUI/API, and tuning loop. CDKey monitoring has a separate product surface and a mostly complete push-only detection path, but real CDKey samples are still missing. CDKey auto-claim has code and tests, but it should remain a gated experimental capability until real protocol and risk evidence exists.

Overall maturity: **7/10**.

| Area | Score | Current status |
| --- | ---: | --- |
| Keyword monitoring | 7.5/10 | Close to production-usable for read-only monitoring. |
| CDKey push-only | 7/10 | Functional and separated from keyword UI, but real detection evidence is still absent. |
| CDKey auto-claim | 4/10 | Implemented behind risk gates, but not production-proven. |
| UI/API operations | 7/10 | Usable for operations; CDKey observability is lighter than keyword monitoring. |
| Runtime and persistence | 7/10 | Shared runtime is solid, but CDKey cadence and claim telemetry need tightening. |

## Workflow Used

This assessment followed the requested Superpowers-style workflow:

- `using-superpowers` was loaded at session start.
- `zoom-out` was used to map the subsystem before evaluating details.
- Three read-only subagents evaluated independent slices:
  - Keyword monitoring internals.
  - CDKey detection and claim internals.
  - GUI, API, tests, and operational evidence.
- TDD was reviewed but not used to write implementation code because this task is an assessment. For the next implementation task, the required flow is red, green, refactor with one behavior test at a time.

## Current Functionality

### Keyword Monitoring

Implemented capabilities:

- Source collection through `CollectorDispatcher`, with API collector and GUI fallback wiring.
- First-pass filtering in `Scanner.scan()`: source scope, time window, title/author scoring, and candidate selection.
- Second-pass enrichment in `EnrichmentPipeline.enrich()`: full topic content, capped replies, body/reply scoring, and per-topic failure isolation.
- Semantic filtering through `ContentSemanticJudge.batch_judge()`, including LLM cache and token budget wiring from runtime builder.
- Deduplication through `Deduplicator`, with recent hit rehydration on runtime startup.
- Persistence through `WatchStore`: rules, rule versions, runs, items, hits, eval observations, and feedback.
- Push dispatch through `PushStrategy`: instant high-value dispatch and batch pending dispatch.
- Runtime assembly through `WatchRuntimeAssembly`: lazy store/runtime/service creation, shared GUI/Web Admin runtime, source profile support, schedule persistence, and hot runtime settings update.
- Observability: run records, hit status, source health, LLM telemetry aliases, push log, logs, eval observations, and tuning queue.
- GUI operations: watch tab status, rules, import/export, schedule controls, logs, rule statistics, debug title logging, and service lifecycle actions.
- Web Admin operations: watch rules, sources, schedule, lifecycle, runs, hits, evaluation feedback, summary, logs, and settings APIs.

Assessment:

Keyword monitoring is mature enough for continued production observation and regular use as a read-only monitor. Its strongest design choice is the two-stage scan: cheap candidate selection first, expensive content and semantic work second. Failure isolation is also strong: one source, topic, or LLM failure does not normally take the full loop down.

### CDKey Monitoring

Implemented capabilities:

- Pure receive-link parsing in `content_watch/cdkey.py`.
- Accepted URL shape: `https://cdk.linux.do/receive/<uuid>`.
- Canonical URL normalization, HTML href extraction, text extraction, and duplicate UUID suppression.
- Independent CDKey settings in SQLite: enabled flag, sources, scan interval, mode, delay range, daily limit, failure cooldown, dedup cooldown, and risk acknowledgement.
- CDKey persistence tables: detections, runs, and manual claim queue.
- CDKey scan tick in `watch_runtime/cdkey_tick.py`: reuse watch sources/dispatcher/collector, fetch topic content for candidate topics, detect receive links, upsert detections, and push new detections.
- CDKey claim tick: drain manual queue, evaluate auto-claim eligibility, apply delay and cooldown, call executor, persist claim status, and push claim results.
- Web Admin API:
  - `GET/PUT /watch/cdkey/settings`
  - `GET /watch/cdkey/history`
  - `GET /watch/cdkey/runs`
  - `POST /watch/cdkey/{detection_id}/claim`
- Web Admin `/cdkey` page for settings, history, recent runs, risk acknowledgement, and manual claim queueing.
- GUI watch tab has a CDKey button that opens the Web Admin CDKey surface.

Assessment:

CDKey push-only is implemented as a separate built-in monitor, not as a hidden keyword rule. This matches the intended product shape: common runtime and collectors, but independent settings and an independent page. The detection path is reasonably well tested and safe to observe in push-only mode.

CDKey auto-claim is not mature enough to treat as production-stable. It has risk gates and tests, but no live browser-exported HAR capture and no real production claim result evidence.

## Runtime and Scheduling

The runtime uses one shared `WatchService`. Its scan callback runs:

1. Keyword scan tick.
2. CDKey scan tick.
3. CDKey claim tick.

Keyword push remains a separate push tick.

This gives good component reuse and failure isolation. If keyword scan fails, CDKey scan and claim still get attempted in the same combined scan callback, and errors are surfaced after all attempts.

Important nuance: CDKey has an independent due check through `cdkey_settings.scan_interval_minutes`, but it is still invoked only when the global watch scan callback runs. Therefore its true minimum interval is bounded by the global watch scan interval. If global scan is 10 minutes and CDKey scan interval is 2 minutes, CDKey will not actually run every 2 minutes. To make CDKey truly independent, it needs either a global scan interval at or below the CDKey interval, or a separate CDKey service/timer.

## UI, API, and Operations

Keyword UI/API is operationally mature:

- GUI watch tab supports lifecycle, status, rules, schedule, import/export, debug logs, and stats.
- Web Admin exposes enough endpoints to run, inspect, and tune the monitor.
- Settings and runtime update behavior are covered by tests.

CDKey UI/API is functional but thinner:

- CDKey has its own Web Admin page and route, which is the correct product boundary.
- The GUI only links to the CDKey page; it does not provide a native CDKey panel.
- The CDKey page loads settings/history/runs and can enqueue manual claims.
- The page is not a full operational console yet: history only loads the first page, there is no live polling, and claim-run telemetry is limited.

## Tests and Evidence

Focused regression command run during this assessment:

```text
python3 scripts/check_web_monitor.py
```

Result:

```text
content_watch/tests: 539 passed
watch_runtime/tests: 84 passed
web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py: 123 passed, 20 warnings
```

The warnings are test-environment JWT key length warnings from `web_admin/tests/test_settings_api.py`, not Web monitoring failures.

Archived production observation evidence:

- Keyword latest run fetched 30 topics, produced 5 hits, and after a batch push tick produced 2 useful notifications.
- CDKey latest push-only run fetched 30 topics, found 1 candidate, detected 0 receive links, pushed 0, claimed 0.
- Natural status review showed no new CDKey detections and no manual claim queue rows.

Evidence assessment:

- Unit and API coverage are strong.
- Keyword has limited but useful production observation.
- CDKey push-only has only a successful no-detection scan, not a real receive-link detection.
- CDKey auto-claim has fixture-driven and unit evidence, not real site protocol evidence.

## Main Gaps

### Critical

No critical issue requires immediate implementation before continued push-only observation.

### Important

1. **CDKey real detection evidence is missing.**
   The parser and tick are implemented, but the local production observation has not seen a real `cdk.linux.do/receive/<uuid>` link yet. Do not tune recall or push behavior without real samples.

2. **CDKey auto-claim is not production-proven.**
   `docs/cdkey_claim_protocol.md` says the current claim contract is fixture-driven and there is no live browser-exported HAR. Auto-claim should stay disabled by default and gated behind explicit risk acknowledgement.

3. **CDKey interval is only partially independent.**
   CDKey has its own due interval, but it is called from the global watch scan loop. This is acceptable for now if the global interval is short enough, but it is not a truly independent scheduler.

4. **CDKey mode changes may require runtime rebuild.**
   The claim executor is built in `build_watch_runtime()` based on CDKey settings. The CDKey settings API saves settings, but the reviewed route does not rebuild the cached runtime. Switching from `push_only` to `auto_claim` may not create an executor until restart/rebuild; switching back may also need careful validation.

5. **CDKey claim telemetry is incomplete.**
   `cdkey_runs.claimed_count` is written by scan tick as zero, and claim tick does not record a claim run. The UI can show detection statuses, but it cannot yet show a complete claim-run operational history.

6. **CDKey candidate filtering may miss body-only links.**
   Scan tick only fetches topic content for candidates whose title or excerpt contains CDKey-like terms. A receive link present only in body/replies without title/excerpt hints can be missed.

7. **Keyword LLM-first rules still depend on scanner candidates.**
   The LLM-first path processes `scan_result.candidates`. Pure LLM-first rules without any first-pass signal may not reach the LLM.

8. **Keyword semantic verdicts are keyed by topic, not rule.**
   A topic that matches multiple rules can share one semantic verdict across rule contexts. This can become incorrect if rules carry different intent.

9. **Rule-level notification channels are not fully wired through scan dispatch.**
   Rule models and store preserve `notify_channels`, and push strategy can accept them, but scan tick dispatch does not clearly pass rule-specific channels through all paths.

10. **Old hit visibility can depend on current rule hash.**
    Since hits store rule hash and rule edits create new hashes, list/count joins against current rules can hide older hits from some views.

### Nice To Have

- CDKey page polling and pagination.
- A CDKey run details panel that separates scan, push, manual claim, auto-claim, and risk-control events.
- A documented operator runbook for when to adjust keyword rules versus continue observing.
- A small read-only status query command for natural observation, separate from live scan.
- Regular frontend CDKey page tests included in the focused regression command, if frontend churn increases.

## Recommended Next Tasks

1. **Continue natural CDKey push-only observation.**
   Keep `mode=push_only` and `risk_acknowledged=false`. Review only after the first real CDKey detection or repeated missed-link evidence.

2. **Document the CDKey scheduling caveat for operators.**
   Make clear that `scan_interval_minutes` is bounded by the global watch scan loop unless a separate CDKey timer is introduced.

3. **When there is real CDKey evidence, use TDD to harden the smallest failing slice.**
   Examples:
   - If a body-only receive link is missed, first write a failing runtime tick test that reproduces the missed link.
   - If a real claim response differs from fixture assumptions, update the HAR/fixture first and write the failing classifier/transport test before implementation.
   - If mode switching leaves a stale executor, write a failing API/runtime integration test before adding reload behavior.

4. **Only after CDKey detection evidence exists, improve CDKey UI operations.**
   Add polling, pagination, claim-run telemetry, and push retry controls based on actual operator needs.

5. **For keyword monitoring, fix only evidence-backed risks.**
   Good candidates are LLM-first candidate generation, per-rule semantic verdict keys, and rule-level notification channels, but only when the current usage actually needs them.

## Do Not Start Yet

- Do not enable CDKey auto-claim as a default or recommended mode.
- Do not expand Web Admin into a broader platform.
- Do not add more keyword rules without repeated unmatched relevant topics.
- Do not start another precision-hardening task without repeated false approvals.
- Do not run live browser/CloakBrowser validation without explicit approval.

## Bottom Line

The correct next posture is **observe, do not broadly refactor**. Keyword monitoring is strong enough to keep running and collecting feedback. CDKey push-only is safe enough to observe, but not proven enough to optimize. Auto-claim should stay off until real protocol evidence and production safety data justify a TDD implementation task.
