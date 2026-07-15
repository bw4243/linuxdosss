# Research: deeper failure chain (2026-07-13)

## Not process death

- PIDs alive: `web_admin.main`, `browser_worker.main`, Xvfb :99, CloakBrowser chrome.
- `WatchService._tick_loop` catches tick exceptions and continues.
- Therefore “经常异常停止” is an **operator experience**, not necessarily process exit.

## Observable freeze pattern

| Signal | Value |
|--------|-------|
| last watch_runs | 2026-07-11T12:08Z collector=api success |
| last cdkey_runs | same timestamp collector=api |
| watch_source_state latest | cooldown worker_unavailable failure_count=12 |
| watch_source_state category:36 | cooldown worker_unavailable failure_count=12 |
| schema CHECK | collector IN ('api','gui') still |
| profile cookie names | cf_clearance, _cfuvid, __stripe_mid, g_state only |

Interpretation:

1. Before browser_worker primary cutover, API path still wrote runs.
2. After Worker became primary, either:
   - runs failed to persist when collector_kind became `browser_worker` (enum/CHECK), and/or
   - fetch failed as unavailable/challenge and source_state kept updating without durable run history.
3. Missing Discourse auth cookies means even a fixed enum will not restore useful fetches until session is fixed.

## Failure class matrix

| Layer | Failure | Category today | Problem |
|-------|---------|----------------|---------|
| client socket/timeout | OSError/Timeout | worker_unavailable | hides warmup stall / GPU thrash |
| request 401/403 | FetchFailure | challenge_required | conflates unauthenticated forum with CF challenge |
| profile cookies | no _t / session | not checked | warmup can claim success with only cf_clearance |
| store enum | browser_worker | ValueError/WatchStoreError | breaks run telemetry |

## Keyword path explosion (beyond GPT)

GPT focused on `record_cdkey_run`. Keyword path is equally broken:

```
scanner.scan -> collector_kind=browser_worker
ticks.record_run(WatchRun(collector=...))
WatchRun.__post_init__ rejects collector
exception path tries record_run again with same kind -> fails again
source_state.record_failure still works
```

So keyword monitoring can look “dead” in run history while cooldown state advances.

## Session path specifics

`BrowserSession.fetch_json` uses `context.request.get` only.
`PersistentBrowserSession` uncommitted patch:
- CloakBrowser persistent context
- warmup page to linux.do
- success heuristic: url contains linux.do, title not bare, no turnstile iframe
- does **not** verify forum auth cookies or JSON endpoint

## Recommended fix order

1. Enum/DB (restore observability)
2. Session readiness + fetch (restore data)
3. Optionally split timeout category and reduce GPU/headless issues
