# Prompt For Krio

你是本仓库的实现 agent。请按 Trellis 任务 `.trellis/tasks/05-12-phase3-ab-experiment-db-hardening/prd.md` 执行。

## 任务目标

完成 Phase 3 A/B experiment 的真实数据库集成硬化：

1. 新增真实 SQLite 文件 DB 集成测试，使用真实 `WatchStore` + `ExperimentService`。
2. 验证 running experiment 经 `run_scan_tick()` 能真实写入 exposure、hit、hit variant，并正确计算 metrics。
3. 修复 `ExperimentService.adopt()`：采纳 variant 时必须强制使用 experiment 的 `rule_name`，不能相信 payload 内的 `name`。
4. 收紧 `ExperimentService._variant_metrics()`：feedback 表不存在可以兼容；表存在但 schema/SQL 错误不能静默吞掉。
5. 保持上一轮 Phase 3 定向测试全绿。

## 必读文件

- `.trellis/tasks/05-12-phase3-ab-experiment-db-hardening/prd.md`
- `.trellis/spec/backend/index.md`
- `.trellis/spec/guides/cross-layer-thinking-guide.md`
- `.trellis/spec/guides/code-reuse-thinking-guide.md`
- `docs/phase3_review_fix_plan.md`
- `.trellis/tasks/archive/2026-05/05-11-phase3-ab-testing/prd.md`

## 当前已知状态

上一轮已修好：

- `llm_first` fail-closed parse fallback。
- A/B experiment pre-scoring split，且基于 fetched topics 记录 exposure。
- experiment feedback 使用 `label`。
- autotune precision 不含 skip。
- refresh disabled 后拒绝并清 cookie。
- 中文标题 CJK char n-gram。

不要重做这些修复，只在其上继续硬化。

## 实现要求

请优先从测试驱动开始：

1. 新增 `watch_runtime/tests/test_ticks_experiments_db.py`。
2. 测试必须使用真实 `WatchStore(db_path)` 和真实 `ExperimentService(db_path, settings_service)`。
3. 可以 fake scanner / dispatcher / pipeline / push strategy，但 fake pipeline 必须使用 `score_item()`，不要硬编码固定 hit。
4. 覆盖：
   - variant B 命中 live rule 漏掉的 topic；
   - unrelated topic 也记录 exposure，但不生成 hit；
   - hit 写入 `watch_hits_experiment`；
   - `metrics()` 正确返回 exposure/hits/hit_rate/good/bad/precision；
   - 重复 tick 不重复 exposure。
5. 修 `ExperimentService.adopt()`，新增 payload wrong name 的测试。
6. 修 `_variant_metrics()` 的 `OperationalError` 静默吞错问题，新增错误 schema 测试。

## 验证命令

至少运行：

```bash
pytest watch_runtime/tests/test_ticks_experiments_db.py web_admin/tests/test_experiments.py
pytest content_watch/tests/test_semantic.py content_watch/tests/test_llm_first.py watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py web_admin/tests/test_experiments.py web_admin/tests/test_autotune.py web_admin/tests/test_auth_refresh.py web_admin/tests/test_rule_recommender.py
```

如果时间允许，再运行：

```bash
pytest content_watch/tests watch_runtime/tests web_admin/tests
```

## 注意事项

- 不要回滚用户或其他 agent 的无关改动。
- 不要引入前端 UI、新 dashboard、shadow experiment、自动 winner 选择。
- 不要把 `llm_first` experiment runtime 支持扩进去；本任务只硬化 keyword variant。
- 如果测试 fixture 还使用旧的 `rating` schema，请改成真实的 `label` schema。
- 最终回复要逐项说明 AC1–AC10 是否完成，并贴出 pytest 结果。

