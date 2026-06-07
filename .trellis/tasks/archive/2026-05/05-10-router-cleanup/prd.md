# Router Cleanup

## Goal

修掉 `web_admin/routers/watch.py` 三个非功能性缺陷：私有属性穿透、`PUT /watch/schedule` restart 失败被静默吞、`/watch/status` 在 runtime 出错时冒 500；同时解除 Web Admin 对 GUI 模块的反向依赖。

## What I already know

* 父任务：`05-10-watch-review-remediation-followup`，背景见 `../05-10-watch-review-remediation-followup/prd.md`。
* 关键决策：`/watch/status` 错误处理走 router 层捕 `WatchRuntimeError` 转 503（D3）；不重写 assembly。
* 当前 bug 出处：
  * `watch.py` 237 / 244：`assembly._config.sources_raw_override`（应 `assembly.config`）。
  * `watch.py` 255–260：手抄 `__dataclass_fields__` 重建 dataclass。
  * `watch.py` 300–306：`except Exception: logger.debug(...)` 把 running + restart 失败也吞掉。
  * `watch.py` 316–327：`get_status` 不捕 `WatchRuntimeError`。
  * `watch.py` 149–168 `_validate_rule_data`：`from watch_tab_controller import WatchRuleFormDraft` + `from watch_tab_exports import format_csv` —— Web Admin 反向依赖 GUI 模块。

## Requirements

* `get_sources` / `update_sources` 改用 `assembly.config`（公有），用 `dataclasses.replace`；`update_sources` 持久化交给 `assembly.update_sources()`（依赖 Subtask 1）。
* `PUT /watch/schedule` response model 增 `restart_status: Literal["not_running", "restarted", "failed"]`；router 区分三态：
  * service 不存在或 `is_running()` False → `not_running`。
  * `is_running()` True 且 `restart()` 不抛 → `restarted`。
  * `is_running()` True 且 `restart()` 抛 → `failed` + `logger.warning(exc)`，不抛 5xx（schedule_save 已成功）。
* `GET /watch/status` 捕 `WatchRuntimeError` → `HTTPException(503, detail={"state": "error", "last_error": assembly.last_error})`；其它路由（start/stop/restart）按需要也加同等保护。
* `_validate_rule_data` 不再 import `watch_tab_*`：
  * 校验逻辑下沉到 `content_watch/models.py` 的 `WatchRule.__post_init__` 或新增 `content_watch/rule_validator.py`。
  * `WatchRuleFormDraft.to_rule()` 复用同一校验入口。
  * router 直接构造 `WatchRule(...)`，让校验在 dataclass 层抛 `ValueError`；router 接到 ValueError 转 422。
* 验证：`grep -nE "assembly\._config|from watch_tab_(controller|exports)" web_admin/` 必须无命中。

## Acceptance Criteria

* [ ] AC1：`grep -nE "assembly\._config|from watch_tab_(controller|exports)" web_admin/` 0 命中。
* [ ] AC2：API 测试 — schedule update + service 不在运行 → response.restart_status == "not_running"。
* [ ] AC3：API 测试 — schedule update + service running 且 restart 成功 → response.restart_status == "restarted"。
* [ ] AC4：API 测试 — schedule update + service running 且 restart raise → response.restart_status == "failed"，HTTP 200（schedule_save 成功），日志含 warning。
* [ ] AC5：API 测试 — `assembly.service()` mock 抛 WatchRuntimeError → `GET /watch/status` 返回 503，body 含 last_error。
* [ ] AC6：API 测试 — POST /watch/rules 传入空 name → 422（来自 WatchRule 校验）。
* [ ] AC7：GUI 测试 `test_save_rename_*` 仍然通过（说明校验下沉没破坏 GUI 路径）。
* [ ] AC8：`pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 全绿。

## Definition of Done

* AC1–AC8 满足；父 prd 中 R3 + R4 + R5 标记完成。
* 校验下沉时保留中文错误文案（`"规则名称不能为空"` / `"源表达式不能为空"` / `"阈值必须填写"` 等）。

## Technical Approach

* 推荐分阶段：
  1. 把 `_parse_non_negative_float` 与 name/source 校验从 `watch_tab_controller.py` 提到 `content_watch/rule_validator.py`，在 `WatchRule.__post_init__` 调用，保持现有 ValueError 文案。
  2. `WatchRuleFormDraft.to_rule()` 改为调用新校验 + 构造 `WatchRule`。
  3. router 的 `_validate_rule_data` 简化为 dict → WatchRule 转换，try/except ValueError → 422。
  4. 私有访问 + restart_status + 503 fallback 同一 PR 内提交。

## Out of Scope

* 改 `WebAdminConfig` 的 frozen 设计。
* 重新设计 `WatchService.snapshot()`（保持现接口）。
* 给所有路由都补 503 fallback（仅 status + 关键路径）。

## Technical Notes

* 关键文件：`web_admin/routers/watch.py`、`watch_runtime/assembly.py`（last_error 已存在）、`content_watch/models.py`（或新 `rule_validator.py`）、`watch_tab_controller.py`、`web_admin/tests/test_watch_api.py`、`content_watch/tests/test_watch_tab.py`。
* 校验下沉风险：现有 GUI tests 强依赖 `_parse_non_negative_float` 文案，迁移要保持文本一致。
