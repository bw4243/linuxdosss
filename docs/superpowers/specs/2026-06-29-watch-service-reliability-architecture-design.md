# Watch Service Reliability Architecture Design

Date: 2026-06-29

Status: Written spec for user review. Implementation has not started.

## Summary

The watch system should evolve from a script-like monitor into a long-running, unattended service. The priority is not a broad rewrite. The priority is to make the existing Web Admin watch runtime observable, self-healing where practical, and easier to maintain.

The chosen direction is:

- optimize for long-term unattended stability;
- optimize for architecture maintainability;
- keep the current module split intact while cleaning the boundaries;
- preserve current keyword monitoring, CDKey push-only monitoring, and Web Admin workflows;
- make future service extraction possible without forcing it now.

This design responds to the 2026-06-29 production symptom where Web Admin kept running, scheduling continued, and the push queue was empty, but source scans failed after Cloudflare/cookie invalidation. The fix must not only address that single case. It should give the system a general way to detect, report, and recover from source, cookie, scheduler, notifier, and runtime degradation.

## Current Context

Relevant runtime map:

```text
web_admin
  -> WatchRuntimeAssembly
  -> WatchService
  -> watch_runtime.ticks.run_scan_tick
  -> content_watch.scanner / collectors
  -> ai_comment_core.api_scraper.LinuxDoAPIClient
  -> content_watch.store watch_runs / watch_items / watch_hits
  -> watch_runtime.ticks.run_push_tick
  -> content_watch.push.PushStrategy
  -> content_watch.notifier.Notifier
```

Current useful properties:

- The Web Admin process can run the watch loop continuously.
- `watch_runs`, `watch_hits`, `web_admin_push_log`, and CDKey tables already provide useful evidence.
- `scripts/watch_monitor_status.py` can inspect state read-only.
- The scanner and push strategy already have separate tick loops.
- The existing code has clear enough package boundaries to improve incrementally.

Current weak points:

- Source fetch failures can repeat for hours without an operator-facing system alert.
- Cookie refresh and cookie consumption are disconnected from the long-running Web Admin process.
- The API client does not expose enough typed failure information to distinguish Cloudflare, auth expiry, rate limit, network errors, parse errors, and empty sources.
- Web UI status can make "no push" look like one problem even when the root cause is scan failure, no hits, pending backlog, or notifier failure.
- Some configuration changes require restart, but the operator does not always see which ones.
- Runtime health is distributed across logs and tables rather than represented as a first-class domain model.

## Goals

- Make scan failures visible and actionable within one or two failed intervals.
- Detect cookie and Cloudflare failures explicitly.
- Allow the running API client to pick up refreshed cookies without restarting Web Admin.
- Separate business notifications from system health alerts.
- Make Web Admin explain why no push happened.
- Add a durable health model for sources, notifiers, cookie state, scheduler state, and database state.
- Improve module boundaries without a big-bang rewrite.
- Build test coverage around the reliability contracts before behavior changes.

## Non-Goals

- No full rewrite of the watch subsystem.
- No immediate split into a separate daemon process.
- No new multi-site architecture.
- No change to the default read-only nature of keyword monitoring.
- No CDKey auto-claim expansion.
- No broad rule-quality or LLM accuracy optimization in this project.
- No replacement of existing notification providers.

## Architecture Principles

1. **Health is a product surface.** If the system cannot fetch, push, or reload configuration, Web Admin should show that clearly.
2. **Typed failures beat string matching.** Runtime decisions should use structured error categories, while logs keep human-readable detail.
3. **Self-heal before alerting when cheap.** Reload cookies and retry probes automatically; alert when recovery fails or degradation persists.
4. **Alerts are not business pushes.** A watch hit and a system failure are different events with different rate limits.
5. **Runtime reload should be explicit.** Safe reloads should not require process restart; unsafe config changes should be marked as pending restart.
6. **Keep ownership boundaries stable.** Improve the current modules instead of spreading business logic into Web Admin endpoints.

## Target Module Boundaries

### `ai_comment_core`

Owns forum API access and low-level browser/session concerns.

Responsibilities:

- `LinuxDoAPIClient`
- request headers
- cookie loading and reload
- Cloudflare/auth/rate-limit detection
- typed fetch exceptions or result metadata
- cookie health probing

It should not own watch rule logic, watch health aggregation, notifier policy, or Web Admin presentation.

### `content_watch`

Owns watch domain behavior.

Responsibilities:

- source scanning
- rule evaluation
- dedup
- hit persistence
- push strategy
- notifier adapter
- health event model for source and notifier outcomes

It should not own Web Admin routing or UI state.

### `watch_runtime`

Owns orchestration and lifecycle.

Responsibilities:

- scan/push/CDKey tick scheduling
- runtime reload coordination
- consecutive failure tracking
- conversion of scan/push outcomes into health state
- system alert dispatch policy

It should not own HTTP route handlers, UI formatting, or low-level forum request construction.

### `web_admin`

Owns operator interface.

Responsibilities:

- status API
- health dashboard
- settings APIs
- user-triggered reload/start/stop actions
- audit and in-app messages

It should not duplicate scanner, dedup, notifier, or cookie parsing logic.

## Health Model

Introduce a first-class health summary with these dimensions:

- runtime process health
- scheduler health
- source health, per source
- cookie/session health
- Cloudflare/challenge health
- notifier health, per channel
- database health
- push backlog health

Recommended status levels:

- `ok`: normal operation.
- `warning`: degraded but still useful, or nearing a threshold.
- `degraded`: repeated failures or partial outage.
- `blocked`: no useful progress until operator or external state changes.
- `unknown`: insufficient data.

Source health should track:

- `source_key`
- `last_success_at`
- `last_failure_at`
- `consecutive_failures`
- `last_error_category`
- `last_error_detail`
- `last_fetched_count`
- `last_hit_count`
- `collector`
- `recommended_action`

Cookie health should track:

- cookie file path
- cookie file modified time
- whether auth cookies are present
- whether `cf_clearance` is present
- `cf_clearance` known age when available
- last live probe status
- last live probe error category

Notifier health should track:

- channel name
- availability
- last success time
- last failure time
- consecutive failures
- last error

## Failure Classification

`LinuxDoAPIClient` should return or raise typed failure categories that scan code can persist and act on:

- `cloudflare_challenge`
- `auth_expired`
- `rate_limited`
- `network_error`
- `http_error`
- `parse_error`
- `empty_response`
- `source_not_found`
- `unknown`

The scan tick should record both:

- a stable category for decisions and UI filters;
- human-readable detail for troubleshooting.

The current generic message `source fetch failed ... possible cookie expiry or Cloudflare challenge` should become a fallback, not the only signal.

## Cookie Reload and Probe Design

The long-running API client should not assume cookies are static.

Required behavior:

1. The client records the cookie file path and last loaded mtime.
2. Before source fetch, it checks whether the file mtime changed.
3. If changed, it reloads cookies in-process and records a reload event.
4. If a Cloudflare/auth failure occurs, it performs a bounded live probe or marks cookie health as failed.
5. If an external refresh updates cookies, the next scan can recover without restarting Web Admin.

The refresh script should remain separate, but its outcome should become observable:

- refresh started
- refresh succeeded
- refresh failed
- cookie contains `cf_clearance`
- cookie contains auth/session indicators
- post-refresh probe result

## Alerting Design

Business pushes and system alerts must be separate concepts.

Business push examples:

- keyword hit notification
- batch hit summary
- CDKey detection

System alert examples:

- all configured sources fail repeatedly
- a source enters degraded/blocked state
- cookie probe returns Cloudflare challenge
- notifier channel cannot deliver
- scan loop is stale
- database write fails

System alerts should use the existing notifier transports where possible, but with independent rate limiting.

Alert policy:

- first alert after a source reaches the configured consecutive failure threshold;
- recovery alert when the source becomes healthy again;
- repeated degradation reminders only after a cooldown;
- group multiple source failures into one alert when they happen in the same tick;
- always create in-app messages for system alerts, even when external channels are unavailable.

## Runtime Reload Design

Add explicit reload semantics to avoid unnecessary process restarts.

Safe to reload at runtime:

- cookies
- source list
- schedule
- notifier settings
- watch thresholds
- health alert thresholds

Potentially restart-required:

- Python dependencies
- database path
- migrations directory
- Web Admin auth settings
- major LLM backend provider changes, unless already supported by existing factories

Web Admin should show:

- active config version or load timestamp;
- pending config changes;
- whether a restart is required;
- last reload result.

The first implementation does not need a full config versioning system. It only needs enough state to make reload behavior explicit and testable.

## Web Admin Observability

The operator UI should answer one question quickly: "Why did nothing get pushed?"

It should distinguish:

- scan ran and found no relevant hits;
- scan did not run recently;
- scan ran but source fetch failed;
- scan found hits but LLM/rules skipped them;
- scan found pending hits but push failed;
- push succeeded.

Recommended status sections:

- Overall health badge.
- Sources table with last success, last failure, consecutive failures, fetched count, and error category.
- Cookie/session panel with file age and probe result.
- Notifier channel table.
- Recent system alerts.
- Recent scan timeline.
- Pending/notified/skipped counts.

The UI should not require users to inspect raw SQLite tables for normal diagnosis.

## Data Persistence

Use existing tables first.

Near-term:

- continue writing `watch_runs`;
- continue writing `web_admin_push_log`;
- create in-app messages for system alerts;
- extend status APIs to derive health from recent rows and runtime counters.

Add new tables only when derived state is not enough.

Possible later table:

- `watch_health_events`

Candidate columns:

- `id`
- `event_at`
- `component`
- `source_key`
- `channel`
- `status`
- `category`
- `detail`
- `dedup_key`
- `resolved_at`

This table should be added only if in-memory counters plus existing tables cannot support alert rate limiting and recovery reporting cleanly.

## Testing Strategy

All implementation slices should start with behavior tests.

Required test coverage:

- cookie file mtime change causes the API client to reload cookies;
- Cloudflare 403 is classified as `cloudflare_challenge`;
- auth failure is classified separately from Cloudflare;
- source consecutive failures transition source health to degraded;
- source recovery resets consecutive failure count and emits recovery state;
- system alert is emitted after threshold and rate-limited afterward;
- notifier failure does not mark business hits as notified;
- Web Admin status API distinguishes scan failure from no hits;
- runtime reload updates sources/schedule/notifier without restarting when supported;
- restart-required config is surfaced as pending restart.

Test seams:

- unit tests for `LinuxDoAPIClient` classification using fake responses;
- unit tests for cookie manager/client reload behavior;
- runtime tick tests using fake scanner/notifier/store;
- store tests for any new health persistence;
- Web Admin API tests for health payload shape;
- frontend tests only after the API payload is stable.

## Rollout Plan

### Phase 1: Health Model and Error Classification

Deliver:

- typed source fetch error categories;
- source health summary in runtime/status APIs;
- tests for Cloudflare, auth, rate-limit, and parse failures.

Success:

- operators can tell why a source failed without reading logs;
- current generic fetch-failed text is replaced or supplemented by stable categories.

### Phase 2: Cookie Reload and Live Probe

Deliver:

- API client detects cookie file mtime changes;
- cookies reload without Web Admin restart;
- live probe records cookie/Cloudflare health;
- tests for reload and failed probe.

Success:

- external cookie refresh can restore scans automatically on the next tick.

### Phase 3: System Alerts

Deliver:

- system alert model separate from business hits;
- failure threshold and cooldown;
- in-app alert creation;
- optional external alert delivery through existing notifier transports.

Success:

- repeated source failure alerts the operator once, then rate-limits;
- recovery is visible.

### Phase 4: Web Admin Health Dashboard

Deliver:

- status API exposing overall/source/cookie/notifier health;
- operator UI showing the important distinctions;
- tests for API and UI rendering.

Success:

- "no push" can be diagnosed from the dashboard.

### Phase 5: Runtime Reload and Boundary Cleanup

Deliver:

- explicit runtime reload API or internal action;
- active vs pending config state;
- documented restart-required settings;
- boundary cleanup where implementation touched the wrong layer.

Success:

- common operational changes do not require full Web Admin restart;
- remaining restart cases are clear.

Implementation plan note:

- Runtime reload is delivered as `/watch/reload` plus assembly-level reload timestamp.
- Config versioning remains out of scope for the first implementation.

## Acceptance Criteria

The optimization is acceptable when:

- a Cloudflare/cookie failure is visible as source/cookie degradation;
- the operator receives a system alert after repeated source failures;
- refreshed cookies are picked up without restarting Web Admin;
- Web Admin distinguishes scan failure, no hits, pending backlog, and notifier failure;
- no existing keyword or CDKey push-only behavior is intentionally removed;
- tests cover the reliability contracts introduced by each phase;
- code ownership remains aligned with the module boundaries in this design.

## Risks and Mitigations

Risk: Alert noise during external outages.

Mitigation: threshold, cooldown, grouping, and recovery alerts.

Risk: Runtime reload introduces races.

Mitigation: start with cookie reload, then notifier/source reload; protect shared runtime swaps with existing assembly/service locks.

Risk: Health model becomes another inconsistent state store.

Mitigation: derive from existing persisted rows where practical; add a health event table only when rate limiting and recovery tracking need durable state.

Risk: Web Admin accumulates business logic.

Mitigation: expose health through runtime/service APIs; keep Web Admin as presentation and control.

Risk: Improving reliability changes scan cadence or push timing unexpectedly.

Mitigation: preserve current cadence defaults and add tests around existing schedule behavior before reload changes.

## Open Decisions

No blocking decisions remain for design approval.

Implementation planning still needs to choose:

- whether Phase 1 health summary is derived only from existing tables or starts with a small `watch_health_events` table;
- exact alert threshold and cooldown defaults;
- whether `/watch/reload` is an HTTP API, an internal service action first, or both.

These decisions should be resolved in the implementation plan before code changes.
