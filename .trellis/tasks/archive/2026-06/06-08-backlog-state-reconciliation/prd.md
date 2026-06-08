# Backlog 状态收敛与后续任务校准

## 背景

当前仓库没有 active Trellis task 之外的业务实现待办被用户明确指定，但历史计划和任务状态存在不一致：

- CDKey 监控已经完成、验收并记录 release notes，但 `docs/superpowers/plans/2026-06-08-cdkey-monitor.md` 仍留在活跃计划目录。
- Watch quality / precision 相关任务已有多个归档研究和执行结果，其中 `second-real-observation-report.md` 明确指出下一步不应继续 precision hardening。
- `docs/superpowers/plans/` 中有若干已完成或已被归档任务覆盖的计划仍处于活跃目录。
- `.trellis/tasks/05-15-hits-page-pagination` 和 `.trellis/tasks/05-15-watch-cookie-health` 的 `task.json` 已是 `status: done`，但仍留在活跃任务目录。

这会误导后续 agent 继续执行过期计划，或把已完成工作误判为当前待办。

## 目标

把项目管理状态收敛到当前事实：已完成任务归档，过期计划移入 archive，并留下当前真实后续任务建议。

## 范围

本任务只修改项目管理和文档文件：

- `.trellis/tasks/06-08-backlog-state-reconciliation/`
- `.trellis/tasks/` 中已完成任务的归档位置
- `docs/superpowers/plans/`
- 新增当前 backlog 状态说明文档

不修改业务代码、数据库迁移、前端页面或运行时逻辑。

## 验收标准

1. 当前任务有 PRD 和执行计划，符合 Superpowers / Trellis 流程。
2. 已完成但仍活跃的 Trellis 任务被归档：
   - `05-15-hits-page-pagination`
   - `05-15-watch-cookie-health`
3. 有明确完成证据的活跃 Superpowers 计划被移入 `docs/superpowers/plans/archive/2026-06/`：
   - `2026-06-08-cdkey-monitor.md`
   - `2026-06-08-watch-low-signal-precision-followup.md`
   - `2026-06-08-watch-semi-auto-tuning.md`
   - `2026-06-08-watch-next-week-quality-plan.md`
   - `2026-06-08-watch-final-stage-precision-hardening-plan.md`
   - `2026-06-08-watch-final-stage-precision-week.md`
4. 保留仍可能代表真实未来工作的计划：
   - `2026-05-25-cloakbrowser-migration.md`
   - `2026-06-07-ai-rule-regression.md`
   - `2026-06-07-watch-keyword-scoring-accuracy.md`
5. 新增一份当前状态说明，列出：
   - 当前已完成主线
   - 当前不建议继续的方向
   - 建议后续任务顺序
6. 验证命令证明：
   - active Trellis task 指向本任务或完成后为空
   - 活跃计划目录不再包含已归档的完成计划
   - 工作区变更只包含预期文档/任务状态文件

## 后续任务建议

清理完成后的建议顺序：

1. 观察型 Watch quality 报告：只读或 no-op，避免无证据规则改动。
2. CloakBrowser migration spike：只验证可行性，不做全面迁移。
3. CDKey 进入真实运行观察期：只基于真实失败或误检开后续任务。
