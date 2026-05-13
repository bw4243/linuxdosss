# Prompt For Kiro

请执行 Trellis 任务：

`.trellis/tasks/05-13-phase3-ab-experiment-admin-observability/prd.md`

## 目标

为 Phase 3 A/B experiment 增加 Web Admin 可观测性。底层 runtime/DB 已可信，不要重做底层修复。重点是 summary API、dashboard running experiment cards、adopt-preview、Prometheus aggregate metrics 和 README。

## 必读

- `.trellis/tasks/05-13-phase3-ab-experiment-admin-observability/prd.md`
- `.trellis/tasks/05-13-phase3-ab-experiment-admin-observability/plan.md`
- `.trellis/spec/backend/index.md`
- `.trellis/spec/guides/cross-layer-thinking-guide.md`
- `.trellis/spec/guides/code-reuse-thinking-guide.md`
- `.trellis/tasks/05-12-phase3-ab-experiment-db-hardening/prd.md`
- `.trellis/tasks/archive/2026-05/05-11-phase3-ab-testing/prd.md`

## 当前基线

上一任务已提交：

`592b76a fix: harden phase3 experiment and llm paths`

已知测试基线：

- `20 passed`: `watch_runtime/tests/test_ticks_experiments_db.py web_admin/tests/test_experiments.py`
- `128 passed`: Phase 3 directed tests
- `754 passed`: backend tests excluding `content_watch/tests/test_watch_tab.py` and `content_watch/tests/test_watch_tab_status.py`

## 实现范围

请实现：

1. `ExperimentService.summary()` / `list_summaries()`。
2. `GET /admin/experiments/summary`。
3. `GET /admin/experiments/{id}/summary`。
4. `GET /admin/experiments/{id}/adopt-preview?variant=a|b`，只读不写 DB。
5. `/admin/dashboard` 增加 running experiment cards，最多 10 条。
6. `/metrics` 增加低基数 aggregate variant metrics，不要加入 experiment_id/rule_name label。
7. README 更新。
8. 测试覆盖 PRD AC1–AC10。

## 不要做

- 不要做前端 SPA 或图表。
- 不要自动选择 winner 或自动 adopt。
- 不要做 shadow experiment。
- 不要扩展 llm_first experiment runtime。
- 不要回滚已通过的 Phase 3 修复。

## 验证命令

至少运行：

```bash
pytest web_admin/tests/test_experiments.py web_admin/tests/test_dashboard.py
pytest content_watch/tests/test_semantic.py content_watch/tests/test_llm_first.py watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py watch_runtime/tests/test_ticks_experiments_db.py web_admin/tests/test_experiments.py web_admin/tests/test_autotune.py web_admin/tests/test_auth_refresh.py web_admin/tests/test_rule_recommender.py
```

如时间允许：

```bash
pytest content_watch/tests watch_runtime/tests web_admin/tests --ignore=content_watch/tests/test_watch_tab.py --ignore=content_watch/tests/test_watch_tab_status.py
```

最终回复请逐项汇报 AC1–AC10，并贴出 pytest 结果。

