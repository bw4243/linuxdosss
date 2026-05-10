# 修复回归验证与文档收口

## Goal

在前序修复完成后，统一补测试、校验 README/运行说明，并形成可交付的收尾标准。

## What I already know

* 本子任务属于 `05-10-web-admin-watch-review-remediation` remediation 计划的一部分。
* 直接背景见父任务研究文件：`../05-10-web-admin-watch-review-remediation/research/review-findings.md`。
* 目标是补齐已识别缺口，而不是推翻现有 shared watch runtime / Web Admin 骨架。

## Requirements

* 补齐 Web Admin、watch runtime、GUI 规则编辑相关测试，覆盖本轮修复的关键回归点。
* 验证推荐测试矩阵与实际依赖安装方式一致。
* 更新 `web_admin/README.md` 以及必要的根文档，反映真实接口、权限、默认路径和启动方式。
* 明确哪些 dirty files 属于本任务，哪些应保持排除，避免混入之前任务残留。

## Acceptance Criteria

* [ ] 至少完成 `pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 的可复现通过路径。
* [ ] README / 接口说明与实际代码一致。
* [ ] 本任务提交计划能清楚区分 remediation 代码与无关脏文件。

## Definition of Done

* 该子任务相关测试已新增/更新并通过。
* 子任务 PRD 中列出的缺口都已在代码与测试层面闭环。
* 如发现父任务范围需要修订，先回写父任务 PRD / research 再继续。

## Technical Approach

收口任务只做验证、文档与提交流水整理，不引入新功能。若前面发现 PRD 缺口，应回滚到对应父/子任务修订范围。

## Out of Scope

* 不修与本子任务无关的历史脏文件。
* 不借机引入超出 remediation 范围的大型重构。

## Technical Notes

* 当前无关/待确认脏文件包括：`AGENTS.md`、`.kiro/`、`content_watch/tests/test_eval_harness.py`、`content_watch/tests/test_regression_0508.py`、`scripts/check_watch_eval.py`。
* 若修复过程中形成新约束，应在 Phase 3.3 考虑补 `.trellis/spec/`。
