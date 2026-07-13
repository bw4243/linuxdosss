# Design: browser_worker collector enum compatibility

## Scope

Storage / model compatibility only. No fetch strategy changes.

## Changes

### 1. Model

- `content_watch/models.py`
  - `WatchCollectorKind = Literal["api", "gui", "browser_worker"]`
  - `_VALID_COLLECTOR_KINDS` 同步

### 2. Store validation

- `record_cdkey_run` allow-set 增加 `browser_worker`
- `_row_to_run` allow-set 增加 `browser_worker`
- bootstrap DDL for `watch_runs` / `cdkey_runs` CHECK 同步

### 3. Migration

- `028_allow_browser_worker_collector.sql`
  - rebuild `watch_runs` and `cdkey_runs` with CHECK including `browser_worker`
  - copy data, drop old, rename, recreate indexes
- matching rollback SQL

### 4. Tests

- `content_watch/tests/test_cdkey_store.py`: browser_worker record/list
- model/store tests for WatchRun browser_worker if present; otherwise extend existing store tests

## Compatibility

- Existing rows with `api`/`gui` remain valid.
- Read path must accept historical rows.
- Write path accepts new kind.

## Out of scope

- Changing `BrowserWorkerCollector` fetch behavior
- Socket / CF / cookie handling
