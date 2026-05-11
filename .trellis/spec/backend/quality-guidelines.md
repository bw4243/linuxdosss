# Quality Guidelines

> Code quality standards for backend development.

---

## Overview

<!--
Document your project's quality standards here.

Questions to answer:
- What patterns are forbidden?
- What linting rules do you enforce?
- What are your testing requirements?
- What code review standards apply?
-->

(To be filled by the team)

---

## Forbidden Patterns

<!-- Patterns that should never be used and why -->

(To be filled by the team)

---

## Required Patterns

<!-- Patterns that must always be used -->

(To be filled by the team)

---

## Testing Requirements

<!-- What level of testing is expected -->

(To be filled by the team)

---

## Code Review Checklist

<!-- What reviewers should check -->

(To be filled by the team)

## Scenario: Runtime hot-reload and async audit writes

### 1. Scope / Trigger
- Trigger: Web Admin settings can mutate long-lived watch runtime objects, and operator audit rows are written on every non-read request.
- Use code-spec depth whenever a change touches `SettingsService.subscribe(...)`, `WatchRuntimeAssembly`, `watch_runtime.ticks`, or `web_admin_audit_log` write paths.

### 2. Signatures
- `SettingsService.subscribe(callback: Callable[[str, Any], None]) -> None` registers post-write listeners.
- `WatchRuntimeAssembly.update_runtime_settings(settings: Any) -> bool` mutates cached runtime components in place and returns `False` when no runtime has been built yet.
- Hot-reload components expose narrow seams: `update_settings(watch_settings)`, `update_notifier(notifier)`, `update_channels(channels)`, or `reconfigure(...)`.
- `AuditLogQueue.record(**audit_fields) -> None` enqueues immutable audit records; `drain(timeout=...)` and `shutdown(timeout=...)` flush best-effort.

### 3. Contracts
- Runtime setting changes must use a fresh `AppSettings` snapshot from the settings service (`DB > env > default`). Do not read stale `ai_comment_core.settings.get_settings()` directly in Web Admin hot paths.
- Schedule/source changes may rebuild or restart the watch service; ordinary watch/LLM/publisher knobs should update cached components without stopping the service.
- Audit middleware captures `method`, `path`, `payload`, `status_code`, `target_*`, `request_id`, and best-effort user/role. It intentionally does not require `before`/`after` snapshots.
- Audit queue is in-process only. It reduces request latency but is not a durable cross-process broker.

### 4. Validation & Error Matrix
- Unknown setting key -> settings API returns validation error before subscriber dispatch.
- Subscriber raises -> log exception, keep the DB write successful.
- Runtime not yet constructed -> `update_runtime_settings` returns `False`; next construction uses the latest settings snapshot.
- Semantic judge / judge-status persistence fails -> fail open and continue scan/push flow.
- Audit queue full or closed -> log and drop the audit record; never fail the user request.

### 5. Good/Base/Bad Cases
- Good: `WATCH_DEDUP_COOLDOWN_HOURS` changes and the existing `Deduplicator` keeps state while using the new cooldown.
- Base: runtime has not been created; setting write persists, subscriber no-ops, next `runtime()` build sees the new value.
- Bad: setting write calls `assembly.reload_runtime()` for every knob, stopping the running watch service and losing in-memory component state.

### 6. Tests Required
- Unit tests for every new hot-reload seam proving old instances use new values after update.
- Assembly tests proving runtime setting updates do not stop an already constructed service.
- Tick tests proving `judge_status` is persisted after `batch_judge` and fail-open paths do not block dispatch.
- Audit tests proving enqueue-before-drain behavior, mask/request_id retention, query drain, and shutdown flush.

### 7. Wrong vs Correct

#### Wrong
```python
# Rebuilds everything for a simple threshold change and can interrupt scans.
settings_service.subscribe(lambda _key, _value: assembly.reload_runtime())
```

#### Correct
```python
settings_service.subscribe(
    lambda key, _value: assembly.update_runtime_settings(
        build_runtime_settings(settings_service)
    )
)
```

Use explicit rebuild only for settings whose contract requires it (for example schedule/source lifecycle changes).

## Scenario: Schema-v2 watch source profiles

### 1. Scope / Trigger
- Trigger: Web Admin watch sources moved from a raw string to a persisted schema-v2 object array with per-source enable/interval flags.
- Use code-spec depth whenever a change touches `watch_runtime.sources_store`, `/watch/sources`, `/watch/sources/{source_key}`, or source health rendering.

### 2. Signatures
- Persisted file shape: `{"schema_version": 2, "sources": [{"raw": str, "enabled": bool, "interval_minutes": int | null}]}`.
- Compatibility load helpers:
  - `load_sources_profile(path) -> WatchSourcesProfile | None`
  - `load_sources_config(path) -> str | None`
  - `save_sources_profile(path, profile) -> None`
  - `save_sources_config(path, raw) -> None`
- Web API:
  - `GET /watch/sources`
  - `PUT /watch/sources`
  - `PATCH /watch/sources/{source_key}`
  - `GET /watch/sources/health`
- Runtime hook: `WatchRuntimeAssembly.update_sources_profile(profile) -> None`.

### 3. Contracts
- `raw` input remains backward compatible; if a file contains only `{raw: "latest,tag:x"}`, the loader converts it into a v2 view.
- `enabled_raw()` returns only enabled entries joined by comma; disabled entries stay persisted but are excluded from runtime scanning.
- `interval_minutes` is optional and only enforced when present. Legacy raw-only sources keep existing scan cadence.
- Health rows must report `health_status` from runtime store history: `disabled`, `never_run`, `error`, or `ok`.

### 4. Validation & Error Matrix
- Missing/invalid JSON -> loader returns `None`, caller falls back to raw/env defaults.
- `sources` field not a list -> HTTP 422 on PUT/PATCH.
- Source entry raw resolves to zero or multiple parsed sources -> HTTP 422.
- PATCH without `enabled` or `interval_minutes` -> HTTP 422.
- Source key not found -> HTTP 404.

### 5. Good/Base/Bad Cases
- Good: `[{raw: "latest", enabled: true, interval_minutes: 5}, {raw: "tag:deals", enabled: false}]` persists and reloads with the disabled entry intact.
- Base: old `{raw: "latest,tag:deals"}` file loads as a v2 view and `GET /watch/sources` still shows enabled sources.
- Bad: writing only the enabled raw string back to disk and discarding disabled/interval metadata; this breaks round-trip edits and health rendering.

### 6. Tests Required
- Round-trip tests for `load_sources_profile` / `save_sources_profile` and legacy raw compatibility.
- API tests for `GET`, `PUT`, and `PATCH` source management.
- Runtime tests proving explicit per-source intervals skip not-yet-due sources.
- Health tests proving `ok` / `error` / `disabled` / `never_run` mapping.

### 7. Wrong vs Correct
#### Wrong
```python
# Loses disabled/interval metadata and keeps only the joined raw string.
save_sources_config(path, enabled_raw)
```

#### Correct
```python
save_sources_profile(path, profile)
```

Use `save_sources_config()` only as the compatibility shim for legacy raw-only callers.
