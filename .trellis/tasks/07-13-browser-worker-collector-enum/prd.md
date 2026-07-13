# PRD: 允许 browser_worker collector 落库

## Background

生产代码已把 `BrowserWorkerCollector` 设为 primary collector，但模型 / store / SQLite CHECK 仍只允许 `api` 与 `gui`。

## Evidence

- `BrowserWorkerCollector.KIND = "browser_worker"`
- `WatchCollectorKind = Literal["api", "gui"]`
- `record_cdkey_run` 拒绝非 `api`/`gui`
- `watch_runs` / `cdkey_runs` CHECK `(collector IN ('api','gui'))`
- 线上库最近成功 run 停在 `2026-07-11T12:08Z`，collector 仍是 `api`；之后几乎无新 run
- `watch_source_state` 显示两源 `worker_unavailable` cooldown，说明 tick 仍在尝试，但 run 落库链路已断

## Requirements

1. `WatchCollectorKind` 与所有 collector 校验支持 `browser_worker`。
2. `record_run` / `record_cdkey_run` / `_row_to_run` 支持读写 `browser_worker`。
3. 新增迁移扩展 `watch_runs` 与 `cdkey_runs` CHECK（含 rollback）。
4. 内联 bootstrap DDL（`WatchStore` 新建库）同步更新。
5. 回归测试覆盖：
   - `record_cdkey_run(collector="browser_worker")` 成功并可读回
   - `WatchRun(collector="browser_worker")` 可构造并 `record_run`
   - 非法 collector 仍拒绝

## Acceptance Criteria

- 相关 pytest 通过。
- 迁移可在空库与现有生产 schema 上安全应用。
- 不再出现 `invalid cdkey collector: 'browser_worker'` 或 `WatchRun.collector must be one of ...`。
