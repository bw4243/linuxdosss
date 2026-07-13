# Acceptance notes (2026-07-13)

## Child A — collector enum
- Code + tests in production tree
- Migration `028_allow_browser_worker_collector.sql` applied to live DB
- CHECK now includes `browser_worker`
- pytest: `test_cdkey_store` + `test_models` green

## Child B — session fetch
- `session.py`: cookie-name readiness, page-first JSON fetch, classify 401/403 with/without forum auth cookies
- `service.py`: map launch/runtime failures to `internal` / timeout to `worker_unavailable` (not `invalid_request`)
- browser_worker tests green
- Live worker under `DISPLAY=:99`:
  - health ok
  - fetch_source latest.json → 30 topics
  - fetch_source c/36.json → 30 topics

## Integration
One-shot `run_scan_tick` + `run_cdkey_scan_tick` wrote:

- watch_runs id 5729/5730 collector=`browser_worker` fetched=30
- cdkey_runs id 5554/5555 collector=`browser_worker` fetched=30
- source_state healthy

## Operational findings beyond code
1. “异常停止” was not process death; run history froze while process/ticks could still move source_state.
2. Web Admin does **not** auto-start WatchService on boot; UI/API `POST /watch/start` is required after restart.
3. Worker headed mode requires live Xvfb (`DISPLAY=:99`); missing DISPLAY collapses to internal/TargetClosedError.
4. Notifier channels may still fail independently (observed during acceptance push attempt); separate from collector recovery.
