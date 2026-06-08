# 后续工作深度研究

## 背景

上一轮 backlog 清理后，活跃 Superpowers 计划只剩三份：

- `docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md`
- `docs/superpowers/plans/2026-06-07-ai-rule-regression.md`
- `docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md`

用户要求进一步研究后续应该做什么。研究必须基于当前工作区和归档证据，而不是只读计划 checkbox。

## 目标

判断剩余活跃计划是否仍代表真实待办，并给出下一阶段任务顺序。

## 范围

本任务只做研究和文档记录：

- 检查剩余三份活跃计划与当前代码/测试的重叠程度。
- 检查归档 Watch 观察报告中的最新决策。
- 运行聚焦测试验证关键能力是否真实存在。
- 输出研究报告到 `research/next-work-deep-research.md`。

不修改业务代码、不启动真实生产扫描、不访问 Linux.do、不做 CloakBrowser 真实浏览器 spike。

## 验收标准

1. 研究报告落盘。
2. 报告包含测试证据。
3. 报告明确区分：
   - 已完成但计划仍活跃的工作。
   - 仍需验证的工作。
   - 不建议现在启动的工作。
4. 报告给出后续任务顺序。
