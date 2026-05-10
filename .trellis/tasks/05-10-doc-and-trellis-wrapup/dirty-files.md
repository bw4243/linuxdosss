# Dirty Files Disposition (本任务范围外)

记录本轮 `05-10-watch-review-remediation-followup` 提交时**未纳入**的文件，
以及它们的处置建议。原则（见父 prd D4）：本轮提交不混入未检评代码，
保持仓库 dirty 状态，待另起任务决策。

| 文件 | git 状态 | 处置 | 备注 |
|------|----------|------|------|
| `AGENTS.md` | M | **不在本任务提交** | 22 行 insertions，疑似 harness 同步残留；另起 harness 配置任务决策。 |
| `.kiro/` | ?? | **不在本任务提交** | Kiro 流程产物；需评审是否进仓库。 |
| `content_watch/tests/test_eval_harness.py` | ?? | **不在本任务提交** | 上一轮 watch eval 任务遗留，需复审。 |
| `content_watch/tests/test_regression_0508.py` | ?? | **不在本任务提交** | 同上。 |
| `scripts/check_watch_eval.py` | ?? | **不在本任务提交** | 同上；scripts/ 目录是否进仓库需独立决策。 |

## 验收方式

最终 commit 之后 `git status` 仍应显示这 5 个文件未变更/未跟踪：

```
 M AGENTS.md
?? .kiro/
?? content_watch/tests/test_eval_harness.py
?? content_watch/tests/test_regression_0508.py
?? scripts/check_watch_eval.py
```

## 跟进任务建议

- `harness-agents-md-sync`：评审 `AGENTS.md` 22 行是否符合最新 harness 同步规则。
- `kiro-output-policy`：定 `.kiro/` 是否纳入 git 跟踪 + .gitignore 决策。
- `watch-eval-harness-finalize`：复审 `content_watch/tests/test_eval_harness.py` /
  `content_watch/tests/test_regression_0508.py` / `scripts/check_watch_eval.py`
  是否进仓库或归档。
