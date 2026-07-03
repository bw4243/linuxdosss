# Web Admin Alert Rule Optimization Design

## Context

Web Admin receives system alerts from `watch_runtime.system_alerts.SystemAlertDispatcher`. Source scan failures are recorded in `watch_runtime.ticks.run_scan_tick()`, converted to `SystemAlertEvent`, and delivered through `web_admin.app._system_alert_message()`.

The current assembly hard-codes:

```python
SystemAlertDispatcher(threshold=3, cooldown_seconds=3600, ...)
```

This ignores `SITE_HEALTH_ALERT_THRESHOLD` and causes repeated degraded messages every cooldown period while a source remains unhealthy.

## Design

Add `site_health_alert_cooldown_seconds` to `ai_comment_core.config.Config`, parsed from `SITE_HEALTH_ALERT_COOLDOWN_SECONDS` with a default of `3600` seconds and minimum of `60`.

Update `WatchRuntimeAssembly.runtime()` to read:

- `cfg.site_health_alert_threshold`
- `cfg.site_health_alert_cooldown_seconds`

when constructing `SystemAlertDispatcher`.

Update `SystemAlertDispatcher` semantics:

- A degraded alert is sent when `consecutive_failures >= threshold`.
- If the same `component:key` is already in a degraded state, suppress further degraded alerts until an `ok` event is seen.
- `ok` events only send recovery alerts when the key was previously degraded.
- On recovery, remove the open degraded state so a future degraded period can alert again.

The existing cooldown storage remains as defense-in-depth for category/status transitions, but repeated same-source degraded alerts are suppressed by open-state tracking.

## Testing

- Unit-test dispatcher behavior: no repeated degraded alert before recovery even after cooldown.
- Unit-test dispatcher behavior: degraded → ok → degraded sends two degraded alerts and one recovery alert.
- Unit-test config parsing for `SITE_HEALTH_ALERT_COOLDOWN_SECONDS`.
- Unit-test assembly wiring uses configured threshold and cooldown values.

## Out of Scope

- Browser/cookie recovery.
- Web Admin frontend changes.
- Historical message cleanup or read-state migration.
