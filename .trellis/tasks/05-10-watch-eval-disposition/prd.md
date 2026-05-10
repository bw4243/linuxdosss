# Watch Eval Disposition

## Goal

裁定 5 月 8 日那轮 watch evaluation harness 工作的处置：3 个 task 目录（`05-08-watch-eval-readonly-contract` / `05-08-watch-eval-review-fixes` / `05-08-watch-eval-source-scoping`）+ 3 个代码文件（`content_watch/tests/test_eval_harness.py`、`content_watch/tests/test_regression_0508.py`、`scripts/check_watch_eval.py`）从未进过仓库，需要决定 commit / 归档 / 删除。

## What I already know

* 三个 05-08 task 的状态都是 `planning`、`commit=None`、parent 为 `05-08-watch-eval-harness`（祖父任务在仓库中**不存在**）。说明上层 task 链断裂。
* `scripts/check_watch_eval.py`（353 行）：离线 watch evaluation harness，evaluate per-rule + per-source 质量；contracts 文档说"read-only"。
* `content_watch/tests/test_eval_harness.py`（427 行）+ `content_watch/tests/test_regression_0508.py`（306 行）= 28 tests **passing**。文件 mtime 5 月 8 日。
* 三个 task prd 描述的需求：
  * `readonly-contract`: harness 不能在打开已有 DB 时建表/跑 migration；DB 不存在时要 fail-fast。
  * `review-fixes`: 关闭 `check_watch_eval.py` 中两个 P1 review gap，让评估报告"trustworthy and truly read-only"。
  * `source-scoping`: 让评估器按 rule 的 `source_expr` 过滤 items，保留 `topic_id` 在不同 `source_key` 下的差异。
* 在 review-findings.md / 父任务 prd 里这 6 个文件已经被多次标记为"另起任务复审"。
* `b9a9295` 之前的 dirty-files.md 已经把 `watch-eval-harness-finalize` 列为建议任务。

## Assumptions (temporary)

* 这 6 个文件代表一项 "watch eval offline harness" 工作，逻辑上是同一组产物。
* 28 个测试都过 + script 可导入意味着代码本身可工作，但**未必符合三个 prd 描述的最终需求**（review-fixes 是否落地、readonly-contract 是否真的 fail-fast、source-scoping 是否生效都要逐项核查）。
* 离线评估 harness 不在 web_admin / GUI 运行时调用链上，commit 它不会影响生产。

## Open Questions

* **Q1**：6 个文件直接 commit、还是先做内容审查（有可能要修复才 land）？
* **Q2**：3 个 05-08 task 父链断裂（祖父 `05-08-watch-eval-harness` 不存在），是新建祖父任务补全链，还是把 parent 字段直接抹掉？
* **Q3**：`scripts/` 是否在仓库管理范围内？（目前只有这一个文件，过往没有 `scripts/` 目录约定）

## Requirements (evolving)

* 决定 6 个文件最终归宿：commit / archive / delete。
* 修复 3 个 05-08 task 的状态字段（status/commit/parent），与最终归宿一致。
* 如选 commit：评估代码是否真的满足三个 prd 描述的 AC（readonly contract、review fixes、source scoping）。
* 如选 archive：把 task dir 移到 `.trellis/tasks/_archived/` 或类似位置；代码文件 `git rm` 或挪到 attic。
* 如选 delete：清理 dirty-files.md 中所有引用，更新 review-findings.md / 父任务 prd 标注"已 abandoned"。

## Acceptance Criteria (evolving)

* [ ] 6 个文件均有明确 status 决策，并落地（在仓库 / 已归档 / 已删除）。
* [ ] 3 个 05-08 task 的 task.json 与最终决策一致（status / commit / parent 都修复）。
* [ ] `git status` 不再显示这 6 个文件为 dirty/untracked。
* [ ] dirty-files.md / review-findings.md 中所有引用都对齐最终决策。
* [ ] 若选 commit 路径：测试矩阵 `pytest content_watch/tests/test_eval_harness.py content_watch/tests/test_regression_0508.py -q` 全绿（已知 28 passed）；script smoke `python3 -c "import scripts.check_watch_eval"` 不抛。

## Definition of Done

* 决策与执行落实；仓库 dirty 列表清零（仅本组）。
* 跨任务引用 (`05-10-doc-and-trellis-wrapup/dirty-files.md` 等) 同步更新或加 footnote 标"已收口"。

## Technical Approach

按"先调查、再决策"两步走：

1. **调查阶段**：核对三个 prd 的 AC 是否在 `scripts/check_watch_eval.py` + 两个 test 文件中真的满足；列出已实现 / 部分实现 / 未实现项。
2. **决策阶段**：基于调查结果在三条路径里选一条：
   * **A. Commit-as-is**：3 个 prd 的 AC 已实质满足 → 整组 commit + task.json 标 completed。
   * **B. Commit-with-fixes**：实现有缺口但工作量小 → 先补齐再 commit。
   * **C. Archive**：评估 harness 暂不需要、但代码有价值 → 移到 archive 区，task 标 archived。
   * **D. Delete**：harness 已被新方案替代或不再需要 → `git rm` + task 标 deleted。

## Out of Scope

* 重写 watch eval harness 架构。
* 把 watch eval 集成到 web_admin / GUI 的运行时（仍是离线工具）。
* 给 `scripts/` 目录加新文件（除非决策结果要求）。
* 修复其它非 watch-eval 的 05-08 task。

## Technical Notes

* 关键文件：
  * `scripts/check_watch_eval.py`（353 行）
  * `content_watch/tests/test_eval_harness.py`（427 行，14+ tests）
  * `content_watch/tests/test_regression_0508.py`（306 行，14 tests）
  * `.trellis/tasks/05-08-watch-eval-readonly-contract/`（含 prd / jsonl）
  * `.trellis/tasks/05-08-watch-eval-review-fixes/`（含 prd / jsonl）
  * `.trellis/tasks/05-08-watch-eval-source-scoping/`（含 prd / jsonl）
* 当前测试基线：28 passed（仅 watch-eval 相关）。
* 父任务上下文：祖父 `05-08-watch-eval-harness` 在仓库中不存在；可能是当时建任务时未走 `task.py create`。
