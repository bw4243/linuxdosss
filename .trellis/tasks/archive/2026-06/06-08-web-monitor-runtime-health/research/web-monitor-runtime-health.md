# Web Monitor Runtime Health

## Runtime Order

`watch_runtime.assembly.WatchRuntimeAssembly.service()` wires:

```text
combined scan callback:
  1. keyword scan: watch_runtime.ticks.run_scan_tick
  2. CDKey scan: watch_runtime.cdkey_tick.run_cdkey_scan_tick
  3. CDKey claim: watch_runtime.cdkey_tick.run_cdkey_claim_tick

separate push callback:
  4. keyword/watch batch push: watch_runtime.ticks.run_push_tick
```

The plan originally described push as part of one service scan tick. The implementation keeps push in `WatchService` as an independent push tick loop scheduled by `batch_push_interval_seconds`.

## Cadence Independence

- keyword interval source: `content_watch.service.WatchService` loads the watch profile schedule and runs the scan loop at `scan_interval_seconds`; per-source keyword intervals come from `runtime["source_intervals"]` and are enforced by `watch_runtime.ticks._source_due`.
- CDKey interval source: `watch_runtime.cdkey_tick.run_cdkey_scan_tick` reads `store.get_cdkey_settings()["scan_interval_minutes"]` and calls `store.is_cdkey_source_due(source_key, interval_minutes=interval, now=anchor)`.
- push interval source: `content_watch.service.WatchService` schedules the push loop at `batch_push_interval_seconds`.

## Failure Isolation

- `WatchRuntimeAssembly._combined_scan_tick` catches keyword scan exceptions, records them, and still attempts CDKey scan.
- It catches CDKey scan exceptions and still attempts CDKey claim.
- It raises one combined `RuntimeError` only after all three scan/claim attempts finish, so service telemetry can show the error without preventing later ticks.
- `WatchService._tick_loop` catches callback exceptions, stores `last_error`, and continues the loop.
- CDKey claim stops the current claim run after `blocked_by_risk_control`, but that is local to the claim pass.

## Test Result

```text
pytest watch_runtime/tests/test_assembly.py watch_runtime/tests/test_cdkey_tick.py watch_runtime/tests/test_ticks.py -q
53 passed in 9.93s
```

## Decision

No runtime implementation is needed. The current runtime already keeps keyword and CDKey monitor lanes separate enough for scheduling and failure isolation, while sharing the same service/runtime surface.
