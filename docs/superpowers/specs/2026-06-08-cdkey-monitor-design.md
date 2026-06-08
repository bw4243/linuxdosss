# CDKey Monitor Design

Date: 2026-06-08

Status: Design approved for spec drafting. Implementation has not started.

## Problem

The current web watch feature primarily monitors keyword rules. The user wants a separate CDKey sharing monitor for Linux.do posts that contain receive links such as:

```text
https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e
```

The feature should ship in two stages:

1. Detect and push CDKey receive links.
2. Optionally auto-claim detected CDKeys through an explicit configuration switch.

The product surface should be independent from the generic watch rule page, but the code should reuse the existing watch collection, enrichment, dedup, status, and notification infrastructure where practical.

## Goals

- Add an independent CDKey monitor page/configuration surface.
- Reuse watch runtime collection and topic-content enrichment instead of creating a second scraping stack.
- Detect `cdk.linux.do/receive/<uuid>` links from topic title, excerpt, body, replies, HTML links, Markdown, and plain text.
- Let CDKey monitoring use a different scan interval from ordinary keyword watch, even when both scan the same source.
- Stage 1 must be read-only with respect to forum/CDKey behavior: detect, persist, and push only.
- Stage 2 must auto-claim only when explicitly enabled and risk-acknowledged.
- Record enough history to audit detected links, pushes, and claim attempts.

## Non-Goals

- Replace existing keyword watch rules.
- Expose CDKey detection as an ordinary keyword rule.
- Automatically claim CDKeys in stage 1.
- Circumvent Cloudflare, captcha, access control, or site rate limits.
- Add AI/LLM classification for CDKey detection.
- Build a new notification transport.

## Decision

Use an independent CDKey product surface backed by the existing watch runtime.

The CDKey monitor is not a normal `WatchRule` in the user interface. It is a built-in monitor task with its own settings, state, interval, and history. Internally it should reuse:

- source parsing;
- API collector and GUI fallback collector;
- full topic-content fetching;
- dedup and persistence patterns;
- push channels;
- watch service lifecycle/status plumbing where practical.

To support different intervals on the same source, scheduling must be tracked by monitor task key, not only by source key. For example:

- ordinary keyword watch can scan `latest` every 10 minutes;
- CDKey monitor can scan `latest` every 1 or 2 minutes;
- each task keeps an independent last-run marker.

## Architecture

### CDKey Settings

Add a CDKey monitor settings object with these fields:

- `enabled`: whether CDKey monitoring runs.
- `sources`: source expression string, using the existing monitor source syntax.
- `scan_interval_minutes`: CDKey scan cadence.
- `mode`: `push_only` or `auto_claim`.
- `claim_delay_seconds_min`: lower bound for randomized claim delay.
- `claim_delay_seconds_max`: upper bound for randomized claim delay.
- `daily_claim_limit`: maximum automatic claims per day.
- `dedup_cooldown_hours`: cooldown for repeated receive links.
- `risk_acknowledged`: required before auto-claim can run.

Stage 1 may implement only the fields needed for detection and push, but the stored shape should leave room for stage 2 without a migration surprise.

### Core Modules

Recommended module boundaries:

- `content_watch/cdkey.py`
  - Pure parsing and detection.
  - Extracts and normalizes receive links.
  - Does not perform IO.

- `watch_runtime/cdkey_tick.py`
  - Runs CDKey monitor ticks.
  - Reuses runtime collectors and settings.
  - Persists detections and dispatches push/claim work.

- `content_watch/cdkey_claim.py`
  - Stage 2 claim executor.
  - Uses existing authenticated session or browser path.
  - Applies limits, delays, and failure stops.

- `WatchStore` extension or `content_watch/cdkey_store.py`
  - Persists settings, detections, push status, claim status, and errors.

- GUI/Web Admin CDKey page
  - Independent page for configuration, status, and history.
  - Does not require users to edit generic watch keyword rules.

## Detection Rules

The detector accepts only canonical receive links:

- scheme: `https`
- host: `cdk.linux.do`
- path: `/receive/<uuid>`
- UUID: standard UUID shape, case-insensitive

The detector should normalize:

- host casing;
- trailing slash after UUID;
- query string and fragment removal;
- accidental whitespace after scheme in text, such as `https:// cdk.linux.do/receive/<uuid>`.

The detector must reject:

- non-CDKey domains;
- paths that are not `/receive/<uuid>`;
- malformed UUIDs;
- unrelated Linux.do topic URLs;
- arbitrary short links unless resolved by existing collector content, not by the detector itself.

Each detection should carry:

- normalized receive URL;
- receive UUID;
- source topic id;
- source topic URL;
- title;
- source key;
- text field where it was found: title, excerpt, body, reply, or href;
- first seen and last seen timestamps.

## Stage 1 Data Flow

1. CDKey tick checks whether the CDKey task is due based on its own interval.
2. If disabled, it exits without touching normal watch state.
3. It parses `cdkey.sources` with the existing source parser.
4. For each due source, it uses the existing collector dispatcher to fetch topics.
5. It performs a cheap first-pass candidate filter:
   - direct `cdk.linux.do` occurrence;
   - `cdkey`;
   - `cdk`;
   - `兑换码`;
   - `激活码`;
   - `key`.
6. It fetches full topic content for candidates.
7. It extracts receive links from title, excerpt, body, replies, href attributes, Markdown, and plain-text URLs.
8. It normalizes each receive link and upserts a CDKey detection row.
9. New or dispatchable detections are pushed through existing notification channels.
10. Push success/failure is recorded in CDKey history.
11. CDKey scan telemetry is updated independently from ordinary keyword watch telemetry.

Stage 1 is read-only outside local persistence and configured notification transports.

## Stage 2 Data Flow

1. Auto-claim is considered only when:
   - `mode == "auto_claim"`;
   - `enabled == true`;
   - `risk_acknowledged == true`.
2. The claim executor consumes persisted CDKey detections.
3. Before each claim attempt it verifies:
   - detection is unclaimed;
   - URL remains canonical `https://cdk.linux.do/receive/<uuid>`;
   - daily claim limit is not exceeded;
   - randomized delay and cooldown have elapsed;
   - no stop condition has been triggered in the current run.
4. It attempts the claim through an authenticated request or browser session.
5. It records the claim result.
6. It pushes a claim outcome notification when configured.

Claim statuses:

- `not_attempted`
- `claim_pending`
- `claimed`
- `claim_failed`
- `expired_or_unavailable`
- `duplicate_or_already_claimed`
- `blocked_by_risk_control`

Stage 2 must not start automatically after stage 1 deployment. It requires explicit configuration.

## Scheduling

The existing watch service has a global scan tick and some source-level interval handling. CDKey monitoring needs task-level interval handling because CDKey and ordinary keyword watch may scan the same source at different cadences.

Use a due key shape such as:

```text
cdkey::<source_key>
keyword::<source_key>
```

or store CDKey runs in a separate table. The important requirement is that a recent keyword run for `latest` must not suppress a due CDKey run for `latest`, and a recent CDKey run must not suppress ordinary keyword watch.

The global service tick can remain the driver. The CDKey task decides whether it is due inside the tick.

## Persistence

Add persistent history for CDKey detections and runs.

Suggested CDKey detection fields:

- `id`
- `receive_uuid`
- `receive_url`
- `topic_id`
- `topic_url`
- `topic_title`
- `source_key`
- `found_in`
- `first_seen_at`
- `last_seen_at`
- `push_status`
- `pushed_at`
- `claim_status`
- `claim_attempted_at`
- `claim_result_summary`
- `error`
- `created_at`
- `updated_at`

Suggested run fields:

- `run_at`
- `task_key`
- `source_key`
- `collector`
- `fetched_count`
- `candidate_count`
- `detected_count`
- `pushed_count`
- `claimed_count`
- `error`

The schema may be separate CDKey tables or extensions on watch tables, but the page should be able to query CDKey history without reverse-engineering generic watch hits.

## Notifications

Stage 1 detection push should include:

- topic title;
- topic URL;
- receive URL;
- source key;
- found timestamp;
- whether the link is new or seen again after cooldown.

Stage 2 claim outcome push should include:

- receive URL;
- topic title and URL;
- claim status;
- concise failure reason when available.

Notifications should reuse existing configured push channels. No new transport is required.

## Page Design

The page is independent from generic keyword watch.

Status area:

- enabled state;
- mode: push only or auto claim;
- scan interval;
- today claim count;
- last scan time;
- last error;
- service/running state.

Configuration area:

- enable CDKey monitor;
- scan sources;
- scan interval;
- mode selector;
- claim delay min/max;
- daily claim limit;
- risk acknowledgement toggle for auto-claim.

History list:

- discovered time;
- topic title;
- topic link;
- receive link;
- source;
- push status;
- claim status;
- error summary.

Actions:

- retry push;
- mark handled;
- stage 2: manually claim once;
- stage 2: pause auto-claim after a risk error.

## Error Handling

- Source fetch failure records a CDKey run error and does not affect ordinary watch scanning.
- Topic-content fetch failure records the topic failure and allows retry on a later run.
- Malformed URLs are ignored by the detector.
- Duplicate receive links update `last_seen_at` without duplicate push inside cooldown.
- Push failure records `push_failed` and leaves the detection retryable.
- Claim failure updates claim status without deleting the detection.
- Login expiry, Cloudflare challenge, captcha, or similar risk-control failures stop automatic claiming for the current run and record `blocked_by_risk_control`.
- Stage 2 must avoid tight retry loops by applying cooldowns after claim failures.

## Testing

Detector tests:

- plain-text receive link;
- Markdown link;
- HTML `href`;
- accidental `https:// cdk.linux.do/...` whitespace;
- multiple receive links in one post;
- query and fragment normalization;
- non-CDKey domain rejection;
- malformed UUID rejection;
- wrong path rejection.

Scheduling tests:

- CDKey and ordinary keyword watch can scan the same source on different intervals.
- A keyword run for `latest` does not suppress a due CDKey run for `latest`.
- A CDKey run for `latest` does not suppress a due keyword run for `latest`.

Stage 1 tick tests:

- new receive link is persisted and pushed;
- duplicate receive link is not pushed again inside cooldown;
- failed topic fetch does not abort other candidates;
- disabled CDKey monitor performs no scan;
- push failure is recorded and retryable.

Stage 2 claim tests:

- auto-claim is disabled by default;
- `risk_acknowledged=false` blocks auto-claim even when mode is `auto_claim`;
- daily claim limit is enforced;
- randomized delay bounds are respected;
- risk-control failure stops the current claim run;
- claim statuses are recorded accurately.

Page/API tests:

- settings load and save;
- mode switch validation;
- history query;
- retry push action;
- stage 2 manual claim action;
- readonly users cannot enable auto-claim.

## Acceptance Criteria

Stage 1 acceptance:

- CDKey monitor has an independent page/configuration surface.
- CDKey monitor can use a different scan interval from ordinary keyword watch.
- `https://cdk.linux.do/receive/<uuid>` links are extracted from full topic content.
- New receive links are pushed with topic and receive-link context.
- Duplicate links do not create repeated pushes inside cooldown.
- Stage 1 performs no automatic claim action.

Stage 2 acceptance:

- Auto-claim is off by default.
- Auto-claim requires explicit mode selection and risk acknowledgement.
- Auto-claim enforces daily limit, delay, cooldown, and risk-stop behavior.
- Claim results are persisted and visible on the independent CDKey page.
