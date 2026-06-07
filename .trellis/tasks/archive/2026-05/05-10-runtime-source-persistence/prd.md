# Runtime Source Persistence

## Goal

让 Web Admin 修改 `WEB_ADMIN_WATCH_SOURCES` 后，重启进程仍能读回最新值；同步修正 `WatchRuntimeAssembly.update_sources` docstring 撒谎的问题。

## What I already know

* 父任务：`05-10-watch-review-remediation-followup`，背景见 `../05-10-watch-review-remediation-followup/prd.md`。
* 关键决策（D1）：使用独立 `user_data/web_admin_watch_sources.json`；启动时优先于 env；损坏/不可读时 `logger.warning` + 回落 env，**不**fail-fast。
* 当前 bug 出处：
  * `watch_runtime/assembly.py` 268–278 `update_sources()` docstring 写"Persists ... so it survives restarts"，实际只改内存。
  * `web_admin/routers/watch.py` 247–267 `update_sources()` 手抄 `__dataclass_fields__` 重建 dataclass，仅活在内存。
  * `web_admin/config.py` 没有 `watch_sources_path` 字段。

## Requirements

* `WatchRuntimeConfig` 新增 `watch_sources_path: Path | None = None` 字段（None 时不持久化，保持向后兼容；GUI 可继续传 None）。
* 新增 `load_sources_config(path: Path | None) -> str | None` 与 `save_sources_config(path: Path, raw: str) -> None`（原子 tmp + replace）。位置建议：`watch_runtime/builder.py` 末尾或新文件 `watch_runtime/sources_store.py`。
* `WatchRuntimeAssembly.__init__` 启动时：若 `watch_sources_path` 提供且文件可解析 → 用其值覆盖 `sources_raw_override`；否则保持当前 `sources_raw_override`（即 env override）。
* `WatchRuntimeAssembly.update_sources(raw)` 必须先 `save_sources_config(self._config.watch_sources_path, raw)` 再 `_rebuild_runtime()`。docstring 改写真实行为。
* `WebAdminConfig` 新增 `watch_sources_path: str` 默认 `user_data/web_admin_watch_sources.json`，`app.py::lifespan` 把它传给 `WatchRuntimeConfig`。
* `web_admin/routers/watch.py::update_sources` 删除手抄重建 dataclass 的代码，单走 `assembly.update_sources(raw)`。
* `WEB_ADMIN_WATCH_SOURCES` env 仅作初始默认值（仅当 sources.json 不存在时生效）。

## Acceptance Criteria

* [ ] AC1：单元测试 — `save_sources_config(p, "tag:x")` 后 `load_sources_config(p) == "tag:x"`；不存在文件返回 None；JSON 损坏返回 None 且不抛。
* [ ] AC2：集成测试 — `WatchRuntimeAssembly` 启动时若 sources.json 存在 → `runtime["sources_raw"]` 使用文件值，env 被忽略。
* [ ] AC3：集成测试 — `assembly.update_sources("foo")` 后磁盘文件被更新，下一个 `WatchRuntimeAssembly` 实例读到 "foo"。
* [ ] AC4：API 测试 — `PUT /watch/sources` 通过 `assembly.update_sources` 调用一次（不再手抄 dataclass）；`GET /watch/sources` 走 `assembly.config.sources_raw_override`（非 `_config`）。
* [ ] AC5：`pytest watch_runtime/tests web_admin/tests -q` 全绿。
* [ ] AC6：`grep -n "Persists the new value" watch_runtime/assembly.py` 与实现一致；docstring 不再撒谎。

## Definition of Done

* AC1–AC6 全部满足。
* 父任务 prd 中 R1 标记完成；如发现新缺陷，回写父 prd 而非自行扩范围。

## Technical Approach

* 实现顺序：sources_store helper → WebAdminConfig 字段 → app.py lifespan 接线 → WatchRuntimeAssembly 接入 → router 简化 → 测试。
* 原子写：`tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(json.dumps({"raw": raw}, ensure_ascii=False, indent=2)); tmp.replace(path)`。
* 文件 schema 故意简单：`{"raw": "<source-expr>"}`；不引入 schema_version（YAGNI）。

## Out of Scope

* GUI 也接入新文件（GUI 仍走 env override 或其它路径）。
* 多 source 对象建模（仍只持久化 raw 字符串）。
* sources.json 损坏时 fail-fast。

## Technical Notes

* 关键文件：`watch_runtime/assembly.py`、`watch_runtime/builder.py` 或新增 `watch_runtime/sources_store.py`、`web_admin/config.py`、`web_admin/app.py`、`web_admin/routers/watch.py`、`web_admin/tests/test_watch_api.py`、`watch_runtime/tests/`。
* 测试基线：现有 `watch_runtime/tests` 15 passed；本任务预计新增 3–5 条测试。
