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


## Scenario: LLM-first matching mode and fail-closed audit wiring

### 1. Scope / Trigger
- Trigger: Rules where subjective judgment (not keyword overlap) decides approval — `WatchRule.matching_mode = "llm_first"`.
- Use code-spec depth whenever a change touches `WatchRule.matching_mode` / `llm_prompt`, `ContentSemanticJudge.batch_judge(fail_closed=...)`, the `_process_llm_first_rules` branch in `watch_runtime.ticks`, the `audit_hook` runtime key, or the `llm_first_*` dashboard metrics.

### 2. Signatures
- `WatchRule(matching_mode: Literal["keyword","llm_first"]="keyword", llm_prompt: str | None = None, llm_must_match_keywords: bool = False)`. `matching_mode="llm_first"` requires a non-empty `llm_prompt` (validated in `__post_init__`).
- `ContentSemanticJudge.batch_judge(items, *, prompt_override: str | None = None, fail_closed: bool = False) -> Dict[topic_id, SemanticVerdict]`.
- `WatchRuntimeConfig(audit_hook: Callable[..., None] | None = None)` → `build_watch_runtime(..., audit_hook=...)` → `runtime["audit_hook"]`.
- Audit payload shape for budget skip: `action="llm_first_budget_skip"`, `target_kind="watch_rule"`, `target_id=<rule_name>`, `status_code=200`, `payload=JSON string with rule + skipped_count`.

### 3. Contracts
- **Rule split in scan tick**: `ticks.run_scan_tick` partitions enabled rules by `matching_mode`. Keyword rules keep the keyword→pipeline→dedup→LLM-post-filter path. llm_first rules bypass keyword scoring and call `sem_judge.batch_judge(..., prompt_override=rule.llm_prompt, fail_closed=True)`. If `rule.llm_must_match_keywords` is true, the tick keyword-pre-filters candidates before calling the LLM.
- **Fail-closed contract**: `batch_judge(fail_closed=True)` must reject every non-approved branch — budget exhaustion, parse failures, missing content, items missing from the LLM response. Never flip to fail-open under `fail_closed=True`.
- **audit_hook wiring**: The Web Admin app lifespan constructs an `audit_hook` lambda that wraps `AuditLogQueue.record`, filling in `user=None`, `role=None` for system events. The GUI and other entry points leave `audit_hook=None`; `_record_llm_first_budget_skip` guards with `if audit_hook is not None` so the tick is safe without the Web Admin surface.
- **Cache partitioning for per-rule prompts**: `LLMCache._key(model, system, user_prompt)` hashes the rendered user prompt. A rule with `llm_prompt` populates a distinct bucket from the global `WATCH_JUDGE_USER_PROMPT_TEMPLATE`. Do not add side-channel caches that bypass this key.
- **Dashboard metrics**: three metrics must stay in sync with the tick behavior — `llm_first_rules_active`, `llm_first_hits_today`, `llm_first_skipped_due_to_budget_today`. `skipped_due_to_budget_today` is derived by counting `action='llm_first_budget_skip'` rows in `web_admin_audit_log` within the day, so the audit write and the dashboard query must agree on the action string.

### 4. Validation & Error Matrix
- `matching_mode="llm_first"` with empty `llm_prompt` → `WatchRule.__post_init__` raises `ValueError`; API `_validate_rule_data` also rejects.
- Unknown `matching_mode` value → `ValueError` at model level.
- Budget exhausted during llm_first scan → every candidate's verdict is `approved=False, reason="budget exhausted; fail-closed"`; `_record_llm_first_budget_skip` emits one audit row per rule, aggregated by `skipped_count`.
- LLM API failure during llm_first scan → the outer `try/except` falls back to per-item `_auto_verdict(False, ...)`; still counted toward `budget_skipped` only when the reason string contains `"budget exhausted"`.
- `runtime["audit_hook"]` missing or raises → log at debug level and continue; never propagate to the scan loop.

### 5. Good/Base/Bad Cases
- Good: `llm_first` rule with `llm_prompt="判断是否值得买\n{count}\n{items_text}"`, normal budget. Each tick feeds candidates to the LLM with the per-rule prompt; approved items are persisted as hits with `matched_rules=(rule.name,)` and dispatched.
- Base: Same rule after daily budget exhaustion. No hits persisted, no pushes dispatched, one audit row per rule per tick with `action="llm_first_budget_skip"`.
- Bad: Returning approved verdicts when the LLM response is empty under `fail_closed=True`, or falling back to keyword scoring when the budget is exhausted. Both violate the fail-closed principle and silently flood users with unreviewed pushes.

### 6. Tests Required
- Model tests: `matching_mode` default, `llm_first` requires prompt, `llm_must_match_keywords` flag round-trips through store + rule_io export/import.
- Semantic judge tests: `batch_judge(fail_closed=True)` rejects budget-exhausted and missing-content paths; `prompt_override` propagates to `_batch_request_json` and partitions the cache key.
- Tick tests: `_process_llm_first_rules` invokes `audit_hook` with the expected action/target on budget skip; no hits or dispatches occur on fail-closed; keyword rules in the same tick are unaffected.
- Dashboard/metrics tests: payload includes the three `llm_first_*` keys; Prometheus text contains the matching gauges.

### 7. Wrong vs Correct

#### Wrong
```python
# Fail-open on budget or parse error even when the caller asked for fail-closed.
verdict = SemanticVerdict(approved=True, confidence=1.0, reason="fail-open")
return verdict

# Or: introducing a setting to opt back into keyword approval on budget exhaustion.
if budget_exhausted and settings.watch.llm_first_budget_fallback == "keyword":
    return approve_via_keyword(rule, items)
```

#### Correct
```python
if fail_closed:
    return SemanticVerdict(
        approved=False,
        confidence=0.0,
        reason="budget exhausted; fail-closed",
    )

# Audit the skip so the dashboard metric surfaces it.
audit_hook = runtime.get("audit_hook")
if audit_hook is not None:
    audit_hook(
        method="SYSTEM",
        path="/watch/scan/llm_first_budget_skip",
        target_kind="watch_rule",
        target_id=rule.name,
        action="llm_first_budget_skip",
        status_code=200,
        payload=json.dumps({"rule": rule.name, "skipped_count": n}),
    )
```

Runtime hooks (`audit_hook`, `telemetry_hook`, `push_log_hook`) are optional by contract; every consumer guards with `if hook is not None` before calling so GUI / smoke-test entry points do not have to wire them.

## Scenario: Worker-first session health, CF recovery, and cookie snapshots

### 1. Scope / Trigger
- Trigger: Any change to `browser_worker`, `web_admin.services.session_*`,
  `watch_runtime.session_guard`, or a Web Admin path that configures the
  Browser Worker.
- This is cross-layer infrastructure: the Worker process, Web Admin Session
  API, Watch collector, health guard, and on-disk API cookie snapshot must all
  point at the same configured Worker and preserve a recoverable session.

### 2. Signatures
- `resolve_browser_worker_paths(environ: Mapping[str, str] | None = None) -> BrowserWorkerPaths`
  returns `data_dir`, `socket_path`, and `profile_path`.
- `BrowserWorkerConfig.from_environment(...) -> BrowserWorkerConfig` is the
  Worker entrypoint configuration; `WebAdminConfig.browser_worker_socket_path`
  and `.browser_worker_profile_path` expose the same resolved paths.
- `SessionHealthService.build(include_online=...) -> SessionHealth` and
  `.probe_online() -> OnlineHealth` are synchronous public boundaries.
- `export_from_worker_async(...)`, `export_cf_via_worker_async(...)`, and
  `run_cf_recovery(...)` own async Worker RPC. Their synchronous wrappers
  return a failed `SyncResult` when called inside an active event loop.
- `atomic_write_cookies(path, cookies) -> list[str]` in
  `web_admin.services.cookie_store` is the only shared API cookie snapshot
  writer.

### 3. Contracts
- Path precedence is: `WEB_ADMIN_BROWSER_WORKER_*`, then
  `BROWSER_WORKER_*`, then `user_data/{browser_worker.sock,browser_profile}`.
  Supported explicit fields are data dir, socket path, and profile path.
- `create_app()` passes the configured socket/profile into
  `WatchRuntimeConfig`; Session routes obtain the same values from
  `request.app.state.config`, not import-time fallback globals. `default_paths`
  must honor `USER_DATA_DIR_PATH` for the API cookie file.
- A socket inode is only presence metadata. A Worker RPC failure is
  `online.category="worker_unavailable"`, and the health model/guard must
  alert the Worker rather than enqueue CF warmup.
- Watch scan callbacks schedule at most one background Session Health probe;
  the blocking probe runs via `asyncio.to_thread` and must not delay scan or
  CDKey callbacks.
- Cookie values may cross only the local Unix-socket RPC and the private
  cookie writer. The writer uses unique same-directory temporary files,
  serializes in-process writers, atomically replaces both snapshot and meta,
  and enforces mode `0600`. Logs and HTTP results contain names/counts/flags,
  never values.
- `run_cf_recovery` writes a new snapshot only when exported cookies include
  non-empty `cf_clearance`; a partial export preserves the old snapshot.
  With FlareSolverr explicitly enabled, an available Worker is tried before
  FlareSolverr unless `FLARESOLVERR_FALLBACK_WORKER=false` requests FS-only.

### 4. Validation & Error Matrix

| Condition | Required result |
| --- | --- |
| Worker socket absent | API/curl may be used as secondary probe; no Worker recovery RPC is attempted. |
| Socket exists but RPC refuses/times out | `worker_unavailable`; `WorkerHealth.socket_ok=False` after full build; guard returns `alert_worker`. |
| Sync Worker helper called in active event loop | Return `SyncResult(success=False)` with guidance to use the async helper; never create/run a nested loop. |
| Nested-loop bridge exceeds its total bounded RPC budget | Return `worker_unavailable` without waiting for executor shutdown. |
| Worker `ensure_cf` succeeds but export lacks `cf_clearance` | Return `challenge_required`, do not overwrite existing cookies. |
| Multiple in-process refresh writers | Final JSON/meta are parseable and describe the same complete snapshot; both files are `0600`. |

### 5. Good/Base/Bad Cases
- Good: a systemd Worker with an explicit data dir is used by the collector,
  `/session/verify`, and the guard; the API cookie location follows
  `USER_DATA_DIR_PATH`.
- Base: no Worker socket exists; health falls back to API only and reports the
  missing socket without corrupting cookie files.
- Bad: deriving Session Health's socket separately from the Worker entrypoint,
  treating a stale socket file as healthy, or replacing a valid cookie snapshot
  with an auth-only/CF-missing export.

### 6. Tests Required
- Resolver tests: defaults plus explicit data/socket/profile environment paths;
  Web Admin config and `default_paths` agree.
- Session tests: app-configured Worker path reaches the Session API; stale
  socket maps to `worker_unavailable`; active-loop timeout returns promptly.
- Recovery tests: missing `cf_clearance` leaves a pre-existing snapshot intact;
  threaded writes keep cookie/meta consistent and `0600`.
- Assembly tests: a blocked Session Health build does not block scan, CDKey,
  or claim callbacks, and uses configured Worker paths.

### 7. Wrong vs Correct

#### Wrong
```python
# Different fallback roots silently point the Worker and Session API at
# different profiles/sockets; a predictable .tmp can collide on refresh.
socket = Path.home() / ".local/share/linuxdo-web-admin/browser_worker.sock"
path.with_suffix(".tmp").write_text(json.dumps(cookies))
```

#### Correct
```python
worker_paths = resolve_browser_worker_paths()
session_paths = default_paths(project_root)
health = SessionHealthService(
    api_cookie_path=session_paths["api_cookie_path"],
    browser_cookie_path=session_paths["browser_cookie_path"],
    worker_socket_path=worker_paths.socket_path,
    worker_profile_path=worker_paths.profile_path,
)
# All durable writes go through cookie_store.atomic_write_cookies(...).
```


## Scenario: Watch semantic low-signal final-stage guardrails

### 1. Scope / Trigger
- Trigger: Keyword watch rules have acceptable recall, but approved false positives cluster around account resources, login verification, subscription/payment help, or relay procurement.
- Use code-spec depth whenever a change touches `content_watch.semantic.ContentSemanticJudge`, low-signal watch fixtures, or watch tuning suggestion generation.

### 2. Contracts
- Keep keyword scoring unchanged. Low-signal filtering belongs in final-stage semantic approval before push, not in `WatchRule` keyword matching.
- `content_watch` must not import `web_admin`. If admin tuning has similar classification logic, preserve the one-way dependency and keep semantic guardrails local or extract to a lower shared package first.
- Apply deterministic low-signal guardrails only after the LLM response would otherwise approve the item. Existing fail-open/fail-closed error paths must keep their documented behavior.
- Broad terms such as `team`, `plus`, `sso`, `额度`, or `中转` are weak evidence. They require account/procurement context before they can force rejection.

### 3. Good/Base/Bad Cases
- Good: `500个codex team来蹬` and `低价英国手机卡，可过codex` are rejected at final stage even if the LLM returns `is_relevant=true`.
- Base: `Codex++ 增强你的Codex，支持删除、导出、移动会话` stays eligible when the LLM approves it.
- Base: `GPT TEAM BUG潮？背后的动机与隐患` is not rejected by the word `team` alone.
- Base: `AI中转站存在数据安全风险` is not rejected by the word `中转` alone when the LLM judges it as a substantive risk discussion.
- Bad: Adding broad exclude keywords or lowering keyword scores for `team`, `中转`, or `手机卡`. That hides evidence from the feedback loop and can reduce recall instead of repairing approved precision.

### 4. Tests Required
- Semantic batch tests must cover both sides of every new low-signal term: a rejection sample and a positive-control sample that remains eligible.
- No-op validation scans must be reviewed with hit `status`, eval `stage`, and `semantic_reason`; `new_hit_titles` alone is not enough to distinguish pending hits from LLM-skipped hits.
- If no-op validation exposes a new account-resource false positive, first add a failing semantic test for that title class, then make the smallest guardrail change.
