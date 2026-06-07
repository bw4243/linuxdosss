# Web Admin Watch API 补全与语义修复

## Goal

补齐缺失 API，并修正现有 watch API 的语义与权限问题，使其达到父任务定义的最小可用后台能力。

## What I already know

* 本子任务属于 `05-10-web-admin-watch-review-remediation` remediation 计划的一部分。
* 直接背景见父任务研究文件：`../05-10-web-admin-watch-review-remediation/research/review-findings.md`。
* 目标是补齐已识别缺口，而不是推翻现有 shared watch runtime / Web Admin 骨架。

## Requirements

* 补齐监控源配置接口（推荐 `GET/PUT /watch/sources` 最小模型，而非提前设计复杂 CRUD）。
* 补齐 `/watch/logs` 或等价的最近 watch 日志视图，并明确日志来源/保留策略。
* 修正 `/watch/hits` 为真实命中历史接口，返回正确的规则名、状态、分数和分页/limit 语义。
* `PUT /watch/schedule` 在服务运行中修改后应触发受控 restart / reload。
* 校正删除规则等高风险操作的 RBAC，使实现与 README/产品约束一致。

## Acceptance Criteria

* [ ] `/watch/sources`、`/watch/logs`、`/watch/hits` 能通过自动化测试验证。
* [ ] `/watch/hits` 不再只读取 pending hits，也不再把 rule_hash 当作 rule_name 暴露。
* [ ] schedule 改动在 watch 运行中生效，并有回归测试。
* [ ] 删除规则等高权限操作仅允许预期角色执行。

## Definition of Done

* 该子任务相关测试已新增/更新并通过。
* 子任务 PRD 中列出的缺口都已在代码与测试层面闭环。
* 如发现父任务范围需要修订，先回写父任务 PRD / research 再继续。

## Technical Approach

坚持 YAGNI：监控源接口优先暴露单个 raw source expression + normalized preview；日志优先做 bounded recent logs，不立即引入完整 observability 平台。

## Out of Scope

* 不修与本子任务无关的历史脏文件。
* 不借机引入超出 remediation 范围的大型重构。

## Technical Notes

* 关键问题来源：`web_admin/routers/watch.py` 与 `web_admin/tests/test_watch_api.py`。
* 命中历史所需数据若 store 缺少查询方法，可在 `content_watch/store.py` 增加只读查询接口，但避免破坏现有 push 契约。
