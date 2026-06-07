# Rule Version History API

## Goal

把 GUI 已有的"规则版本史 + rollback + diff"能力暴露给 Web Admin，让 Web 用户也能浏览改动、回滚、对比。

## What I already know

* 父任务：`05-11-watch-admin-extensions-phase1`。
* store 已有完整 schema 与 API（`content_watch/store.py:444-525`）：
  * `list_rule_versions(name, limit) -> List[WatchRuleVersion]`
  * `list_rule_version_summaries(name, limit) -> List[WatchRuleVersionSummary]`
  * `rollback_rule_version(version_id) -> WatchRule`
* GUI 入口：`watch_tab_widgets.py::_on_history` + `watch_tab_history.py::show_rule_history_dialog`，已经在用。
* 已有 markdown / csv 渲染：`watch_tab_exports.py`（render_rule_version_history_markdown / render_rule_version_comparison_markdown / render_rule_version_diff）。
* PATCH rename 不破坏版本史（`rule_hash` 不含 name）。

## Requirements

### R1. 列表 API

* `GET /watch/rules/{name}/versions?limit=50`（viewer+）：返回 `[{id, event, created_at, summary}]`，summary 含 hits_total / pending_count 等遥测。

### R2. 详情 API

* `GET /watch/rules/{name}/versions/{id}`（viewer+）：返回完整 `WatchRule` 内容 + 版本元信息。

### R3. Diff API

* `GET /watch/rules/{name}/versions/{id}/diff?against=current`（viewer+）：返回结构化字段级 diff（变化的字段、增删的 keyword 等），不返回 markdown 字符串。
* 可选额外格式：`?format=markdown` 返回 GUI 那一套 markdown 渲染（复用 `watch_tab_exports`）。

### R4. Rollback API

* `POST /watch/rules/{name}/versions/{id}/rollback`（operator+）：复用 `store.rollback_rule_version`；返回新 current rule。
* 与 PATCH rename 协同：rollback 后规则名按版本中的 name 还原；如该名已被占用则 409。

### R5. 测试

* `web_admin/tests/test_rule_versions_api.py`：list / detail / diff / rollback 四套；权限矩阵；版本不存在 404；name 不存在 404。

## Acceptance Criteria

* [ ] AC1：`GET /watch/rules/foo/versions` 返回按 created_at desc 排序的版本数组。
* [ ] AC2：`GET .../versions/{id}` 含完整规则字段。
* [ ] AC3：`GET .../versions/{id}/diff` 结构化 diff，至少含 `{changed_fields, added_keywords, removed_keywords}`。
* [ ] AC4：rollback 之后 `GET /watch/rules/foo` 与目标版本一致。
* [ ] AC5：viewer 调 rollback → 403；operator+ 通过。
* [ ] AC6：rollback 到一个 name 已被别的规则占用的版本 → 409。
* [ ] AC7：`pytest web_admin/tests -q` 全绿。

## Definition of Done

* AC1–AC7 满足；README 接口表新增 4 行；与父任务 #4 (hit details) 在响应字段层面对齐（hit 详情可链到该 hit 当时的 rule version）。

## Technical Approach

* router 直接调 `assembly.store().list_rule_versions / list_rule_version_summaries / rollback_rule_version`，与现有 watch.py 规则 endpoint 同 RBAC 模式。
* diff 逻辑下沉到 `content_watch/rule_io.py` 或新增 `content_watch/rule_diff.py`，让 GUI 也能复用纯函数。
* markdown 渲染保持 `watch_tab_exports`，本任务在 router 里 import 它（GUI helper 不属于 Web→GUI 反向依赖，因为该模块本身已是中立工具）。

## Out of Scope

* 多版本对比（diff A vs B 而不只是 vs current）。
* 版本评论 / approval 工作流。
* 将 GUI 的 history dialog 移植成 Web 前端 UI（前端单独立项）。

## Technical Notes

* 关键文件：`web_admin/routers/watch.py`（新增 endpoint）、`content_watch/store.py`（已有不动）、`content_watch/rule_io.py` 或新增 `content_watch/rule_diff.py`。
* 与 dedup 的兼容：rollback 不重置 dedup（rule_hash 因字段不同自然变化，老 hash 的 dedup 状态作废，新 hash 走 NEW 路径）。
