# Watch Review Remediation

## Goal

修复 `05-10-web-admin-watch-platform` 这轮 Kiro 交付中暴露出的关键缺口，使 Web Admin 内容监控后台与共享 watch runtime 达到“可安装、可测试、可隔离、可远程管理”的最小可交付标准，同时补齐 GUI 侧遗留问题。

## What I already know

* `watch_runtime/` 的抽取方向正确，`linux_do_gui.py` 已改为通过 assembly/runtime 调用 shared watch core。
* `content_watch/push.py`、`content_watch/store.py`、`content_watch/rules.py` 的 stale hit / dedup / generic floor 修复已有测试覆盖，`watch_runtime/tests` 与 `content_watch/tests` 当前可通过。
* `web_admin/` 目前已经有 FastAPI 风格骨架、auth/RBAC、watch router 和测试文件，但在当前环境下因为依赖未声明而无法完成测试收集。
* `web_admin/routers/watch.py` 仍缺 `/watch/sources`、`/watch/logs`，`/watch/hits` 语义错误，`PUT /watch/schedule` 保存后不 restart。
* `web_admin/app.py` 仍默认读取 `user_data/watch_profile.json`，与桌面 GUI 的 `WATCH_PROFILE_PATH` 形成共享状态风险。
* `watch_tab_controller.py` 的保存路径还没有解决“编辑已有规则后改名”留下旧规则的问题。

## Assumptions (temporary)

* 本轮修复不推翻 `watch_runtime/` 共享装配层设计，而是在现有方向上补齐启动契约、隔离边界和 API 完整性。
* Web Admin 首版继续采用 KISS/YAGNI：最小后端能力优先，不引入完整前端 SPA、复杂多租户或日志平台。
* 监控源配置在 v1 里优先以“单个 raw source expression”建模，而不是提前设计复杂 source object CRUD。
* 允许通过独立配置文件或 Web Admin 自有表来持久化服务端 watch 配置，但不得继续共享 GUI 的 profile 路径。

## Requirements

* 补齐 Web Admin 依赖声明，使 `web_admin/tests/` 能在干净环境中实际运行。
* 移除不安全的弱默认 secret/admin password，并让 DB 初始化失败显式暴露。
* 隔离 Web Admin 的 watch profile/source 配置，禁止默认共享 GUI 状态文件。
* 补齐 `/watch/sources`、`/watch/logs`，修正 `/watch/hits` 与 schedule restart 行为。
* 校正高风险操作的 RBAC，并保证 README 与实现一致。
* 修复 GUI 规则重命名残留与 shared runtime 抽取后的死代码。
* 形成覆盖上述回归点的测试与文档收口方案。

## Subtasks

* `05-10-web-admin-bootstrap-hardening` — Web Admin 启动与安全加固
* `05-10-web-admin-watch-runtime-isolation` — Web Admin 监控运行时隔离
* `05-10-web-admin-watch-api-parity` — Web Admin Watch API 补全与语义修复
* `05-10-watch-gui-editor-hardening` — GUI 规则编辑器加固
* `05-10-watch-repair-verification-wrapup` — 修复回归验证与文档收口

## Acceptance Criteria

* [ ] `web_admin/tests/` 在声明依赖已安装的干净环境中可以收集并运行。
* [ ] Web Admin 默认不再共享 GUI 的 `watch_profile.json` 或其它 watch 状态文件。
* [ ] `/watch/sources`、`/watch/logs`、`/watch/hits` 满足最小后台管理需求并通过自动化测试。
* [ ] 运行中的 watch service 在 schedule/source 变更后具有明确的 reload/restart 契约。
* [ ] 弱默认 secret/admin password 被移除或被显式开发开关隔离。
* [ ] GUI 规则改名不会残留旧规则，且共享 runtime 路径没有重复 helper 漂移。
* [ ] README/运行说明与实际接口、权限、依赖、默认路径一致。

## Definition of Done

* 修复项有对应回归测试。
* `watch_runtime/tests`、`content_watch/tests`、`web_admin/tests` 有可复现的通过路径。
* 文档与接口/默认值一致。
* 提交计划明确排除无关 dirty files。
* 如本轮修复沉淀出新约束，补充 `.trellis/spec/` 或相关任务研究笔记。

## Technical Approach

按“先让服务可启动，再隔离状态，再补 API，再修 GUI，最后统一验证”顺序推进：

1. **Bootstrap hardening**：先补齐 Web Admin 依赖、启动失败契约和安全默认值，解决“代码存在但跑不起来”的问题。
2. **Runtime isolation**：为 Web Admin 引入独立的 watch profile/source 持久化边界，保留 shared `watch_runtime`，但不再共享 GUI 文件路径。
3. **API parity**：基于隔离后的 runtime/config，补 `/watch/sources`、`/watch/logs`、正确的 `/watch/hits`，并修复 schedule restart 与 RBAC 语义。
4. **GUI hardening**：补齐规则 rename 语义和 dead code cleanup，确保桌面端不会因本轮抽取而留下功能裂缝。
5. **Verification wrapup**：统一跑测试、对齐 README、整理 dirty files 与提交边界。

## Decision (ADR-lite)

**Context**: 现有 Kiro 交付“架子基本在，但启动/隔离/API/GUI 收口都没闭环”，不能直接视为完成。  
**Decision**: 不重写架构；基于现有 shared watch runtime + Web Admin 骨架做一轮 remediation，优先修复可运行性、状态边界和 API 语义。  
**Consequences**: 可以最大化复用已有改动，缩小 diff；代价是需要明确一套服务器端最小配置持久化方案，并补齐之前漏掉的集成测试。  

## Research References

* [`research/review-findings.md`](research/review-findings.md) — 本轮 review 的代码/测试证据与修复范围摘要。

## Out of Scope

* 重做整套 Web Admin 架构或换框架。
* 将刷帖/点赞/AI 评论也并入 Web Admin。
* 引入完整前端 SPA、复杂审计后台或 observability 平台。
* 清理所有历史 task 状态/工作区脏文件（除非它们阻塞本轮修复）。

## Technical Notes

* 本任务用于修复并收口 `05-10-web-admin-watch-platform` 的未完成交付，不应把旧任务直接标记为完成的依据建立在“代码目录存在”之上。
* 重点代码路径：`web_admin/`、`watch_runtime/`、`content_watch/`、`watch_tab_controller.py`、`watch_tab_widgets.py`、`linux_do_gui.py`。
* 当前确认可通过的测试：`venv312\Scripts\python.exe -m pytest watch_runtime/tests/ -q`、`venv312\Scripts\python.exe -m pytest watch_runtime/tests/ content_watch/tests/ -q`。
* 当前失败点：`venv312\Scripts\python.exe -m pytest web_admin/tests/ -q` 因 `fastapi` 缺失在收集阶段失败。
* 无关 dirty files 需单独确认 include/exclude：`AGENTS.md`、`.kiro/`、`content_watch/tests/test_eval_harness.py`、`content_watch/tests/test_regression_0508.py`、`scripts/check_watch_eval.py`。
