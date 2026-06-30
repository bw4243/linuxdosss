# Author Allowlist Fast Lane Design

## Goal

Add a Web Admin managed author allowlist for watch scanning. When a scanned topic is authored by a verified allowlisted Linux.do user, the topic enters the existing watch hit and push lifecycle immediately.

Allowlist hits must not pass through keyword rules, exclude keywords, thresholds, experiments, enrichment scoring, or LLM review. The feature is a direct-push fast lane for trusted authors, not another normal watch rule matcher.

## Current Context

The watch runtime currently scans configured sources, scores fetched topic headers against enabled `WatchRule` rows, enriches first-pass candidates, optionally runs semantic review, records `watch_items` / `watch_hits`, and pushes via `PushStrategy`.

Important existing behavior:

- `run_scan_tick` reads enabled rules from the database on every tick, so persisted changes naturally apply on the next scan.
- `WatchRule.author_blacklist` is a blocking condition, not a positive author match.
- API topic-list collection usually carries the original poster user ID as `WatchItem.author`.
- Full topic content can expose `main_author_username` and `main_author_id`, but the allowlist must be checked before enrichment and LLM review.
- Existing `watch_hits` status, dedup cooldown, push retry, Hits page, and push log behavior should be reused.

## Non-Goals

- Do not implement this as `WatchRule.author_blacklist` or as an ordinary keyword rule.
- Do not route allowlist hits through LLM, marginal review, experiment variants, or final-stage rule scoring.
- Do not add automatic posting, replying, claiming, or other write behavior beyond existing notification push.
- Do not store forum cookies, tokens, raw API responses, or sensitive validation payloads in the allowlist table.

## Data Model

Create a new table `watch_author_allowlist`.

Fields:

- `id INTEGER PRIMARY KEY AUTOINCREMENT`
- `username TEXT NOT NULL`
- `username_normalized TEXT NOT NULL`
- `user_id INTEGER NOT NULL`
- `enabled INTEGER NOT NULL DEFAULT 1`
- `note TEXT NOT NULL DEFAULT ''`
- `created_at TEXT NOT NULL`
- `updated_at TEXT NOT NULL`
- `last_verified_at TEXT NOT NULL`

Constraints and indexes:

- Unique `user_id`.
- Unique `username_normalized`.
- Index enabled rows for scan-time lookup.

`username_normalized` is the trimmed, casefolded username. `user_id` is the primary scan-time identity because list API payloads already expose author IDs more reliably than usernames.

## User Resolution

Add a small user resolution service that reuses the existing Linux.do API client request stack and browser-like headers.

Supported inputs:

- `username`
- `user_id`
- `username + user_id`

Behavior:

- If only `username` is supplied, call the Linux.do user profile endpoint and resolve canonical `username` plus `user_id`.
- If `username + user_id` are supplied, resolve by username and require the returned ID to equal the supplied ID.
- If only `user_id` is supplied, resolve only if Linux.do has a stable API path for ID lookups. If not, reject with a validation error requiring username.
- If the user does not exist, return a 404-style validation failure.
- If validation is blocked by auth, Cloudflare, network failure, parse failure, or an unexpected response shape, fail closed and do not save.

Validation failures should return actionable messages but must not log cookies, auth tokens, or full response bodies.

## Backend API

Add endpoints under the existing watch router:

- `GET /watch/author-allowlist`
  - viewer/operator/admin can read.
  - Returns all rows ordered by enabled desc then username.

- `POST /watch/author-allowlist/resolve`
  - operator/admin only.
  - Validates the supplied identity without saving.
  - Returns canonical `username`, `user_id`, and verification timestamp.

- `POST /watch/author-allowlist`
  - operator/admin only.
  - Runs the same resolution logic before insert.
  - Rejects duplicates by `user_id` or normalized username.

- `PATCH /watch/author-allowlist/{id}`
  - operator/admin only.
  - Enable/disable and note-only changes do not require remote validation.
  - Changing `username` or `user_id` requires remote validation before save.

- `DELETE /watch/author-allowlist/{id}`
  - operator/admin only.
  - Deletes the row after existence check.

API schemas should keep the response shape explicit and avoid passing raw DB rows to FastAPI.

## Scan Fast Lane

Add a scan-time allowlist processor in the watch runtime. It should run after a source fetch succeeds and before ordinary keyword enrichment / semantic review has any effect on allowlist hits.

Flow per source:

1. Load enabled author allowlist entries.
2. Build indexes:
   - `user_id -> entry`
   - `username_normalized -> entry`
3. Iterate `scan_result.fetched`.
4. Match `WatchItem.author`:
   - If numeric, compare to allowlist `user_id`.
   - Otherwise compare casefolded username.
5. For each match, create an internal system rule shape for dedup and hit attribution.
6. Persist the item and hit through `watch_items` / `watch_hits`.
7. Set score to at least `instant_push_score_threshold` so `PushStrategy.dispatch_one` sends it immediately.
8. Use reason text `作者关注名单: {username}#{user_id}`.
9. Register dedup verdicts exactly as existing pushed hits do.

The system rule name should not appear raw in user-facing pages. Use a display label such as `关注作者: {username}` where rule names are rendered.

The dedup hash for allowlist hits should be stable for the same user. It should use `user_id` as the stable identity so username changes do not create duplicate notifications for the same already-seen topic.

## Bypass Rules

Allowlist fast lane must not call:

- `score_item`
- `EnrichmentPipeline.enrich`
- `semantic_judge.batch_judge`
- experiment variant scoring
- LLM-first rule processing

Ordinary watch rules should continue to run for non-allowlisted topics. If the same topic also matches a normal rule, existing dedup should prevent excessive duplicate push noise, but the allowlist hit must not wait for the normal rule path.

## Error Handling

- If allowlist loading fails, log a warning and skip the fast lane for that tick; ordinary watch scanning continues.
- If one allowlist row is malformed, skip that row and continue.
- If persisting one allowlist hit fails, log a warning for that topic and continue scanning the source.
- If push delivery fails, leave the hit pending through existing `PushStrategy` semantics.
- If user resolution is unavailable, fail closed on save/update rather than accepting unverified identities.

## Frontend

Add a Web Admin page at `/author-allowlist` and a sidebar item labeled `关注作者`.

Permissions:

- viewer: read-only list.
- operator/admin: add, edit, enable/disable, delete, and re-verify.

Page layout:

- Header with search, refresh, and add button.
- Table columns: status, username, user ID, note, last verified, updated, actions.
- Add/edit form fields: username, user ID, note, enabled.
- A `校验` action calls `POST /watch/author-allowlist/resolve`.
- Save still validates server-side even if the frontend already resolved the user.

Interaction rules:

- At least one of username or user ID is required.
- Username is recommended.
- Username-only validation auto-fills user ID.
- Username + user ID must resolve to the same user.
- Changing username or user ID invalidates prior resolution until saved.
- Delete uses the existing confirmation dialog pattern.
- Search matches username, user ID, and note.

## Testing

Backend tests:

- Migration creates `watch_author_allowlist` with required columns, indexes, and unique constraints.
- Store CRUD covers create, list, update, enable/disable, delete, and duplicate rejection.
- User resolver covers username success, username + ID mismatch, nonexistent user, Cloudflare/auth/network failure, and malformed response.
- API RBAC covers viewer read-only, operator/admin writes, and unauthenticated rejection.
- Fast lane records and dispatches allowlist hits without invoking LLM or rule scoring.
- Dedup suppresses repeated scans of the same source/topic/allowlist identity.
- Ordinary rule and LLM failures do not block allowlist hits.

Frontend tests:

- Page loads and renders allowlist rows.
- Operator can resolve username and see user ID filled.
- Validation failures display the returned error.
- Viewer cannot see edit/delete controls.
- Search and enable/disable controls behave correctly.

## Acceptance Criteria

- An operator can add an allowlist entry only after Linux.do identity validation succeeds.
- A topic by an enabled allowlisted author is pushed immediately on the next scan.
- The allowlist hit bypasses keyword filters, exclusion filters, thresholds, enrichment scoring, experiments, and LLM review.
- Repeated scans of the same topic do not repeatedly notify within the existing dedup cooldown.
- Viewer users can inspect the allowlist but cannot modify it.
- Failed remote validation cannot create or update a trusted allowlist identity.
