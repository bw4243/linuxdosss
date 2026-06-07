# Phase 3 A/B Experiment DB Hardening

## Goal

把 Phase 3 A/B 实验从“fake runtime 单元测试通过”推进到“真实 SQLite schema + `WatchStore` + `ExperimentService` 集成路径可信”：确保 running experiment 在真实数据库中可以被 tick 正确读取、曝光、命中、打 variant 标签、计算 metrics，并修掉同一链路里仍可能导致真实数据失真的收口问题。

本任务是 Phase 3 review remediation 的后续硬化任务，不重新实现已修复的 7 个 review 点。

## Background / What Is Already Done

上一轮已完成以下修复，Krio 不要重做：

- `content_watch/semantic.py`
  - `llm_first` 的 `batch_judge(..., fail_closed=True)` 已拒绝非数组、malformed entry、missing item。
- `watch_runtime/ticks.py`
  - A/B 实验已经从 post-hoc hit tagging 改为 pre-scoring split。
  - 实验分流基于 `scan_result.fetched`，不是只基于 live rule 的 `scan_result.candidates`。
  - exposure 覆盖所有分流 topic，包括最终不命中的 topic。
  - dedup 使用实际参与评分的 variant rule。
  - 旧的 `_record_experiment_hit()` post-hoc 逻辑已删除。
- `web_admin/services/experiments.py`
  - feedback 统计已从 `f.rating` 改为真实 schema 的 `f.label`。
- `web_admin/services/autotune.py`
  - precision 已改为 `good / (good + bad)`。
  - `apply_suggestion()` 已用 `dataclasses.replace()` 保留 `llm_first` 字段。
- `web_admin/routers/auth.py`
  - `/auth/refresh` 已尊重 refresh feature flag；关闭后拒绝旧 cookie 并清理 cookie。
- `web_admin/services/rule_recommender.py`
  - 中文 CJK token 已生成字符级 n-gram。

当前已有定向测试基线：

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_llm_first.py watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py web_admin/tests/test_experiments.py web_admin/tests/test_autotune.py web_admin/tests/test_auth_refresh.py web_admin/tests/test_rule_recommender.py
```

最近一次结果：`124 passed, 26 warnings`。warnings 是测试密钥长度提示，不是功能失败。

## Problem Statement

现有测试仍有一个缺口：`watch_runtime/tests/test_ticks_experiments.py` 使用 fake store / fake experiment service。它可以证明 tick 的算法语义，但不能证明真实数据库路径完整正确。

真实生产路径还需要确认：

- `ExperimentService.snapshot_running_rules()` 能从真实 `web_admin_experiments` 表读到 running experiment。
- `run_scan_tick()` 使用真实 `WatchStore` 写入 `watch_items` / `watch_hits`。
- `ExperimentService.record_exposure()` 写入真实 `web_admin_experiment_exposures`。
- `ExperimentService.record_hit_variant()` 写入真实 `watch_hits_experiment`。
- `ExperimentService.metrics()` 在真实 feedback schema 上正确计算 exposure / hit / hit_rate / good / bad / precision。
- `ExperimentService.adopt()` 采纳 variant 时不能因为 payload 内的 `name` 与 live rule 不一致而创建新规则或写错版本历史。
- schema 错误不能被过度 `except sqlite3.OperationalError: pass` 静默吞掉，导致 metrics 看似 0。

## Requirements

### R1. Add Real DB Runtime Integration Tests

新增一组真实 DB 级测试，建议放在：

- `watch_runtime/tests/test_ticks_experiments_db.py`

测试必须使用：

- 真实 `WatchStore(db_path)`，让迁移创建/更新 watch 表。
- 真实 `ExperimentService(db_path, settings_service)`。
- 真实 SQLite 临时文件数据库，不使用 `:memory:`。
- 可继续使用 fake scanner / fake pipeline / fake dispatcher / fake push strategy，但 fake pipeline 应使用 `score_item()` 来模拟真实 first-pass / second-pass 规则评分，不要硬编码固定 hit。

必须覆盖：

1. `running experiment` 从真实 DB snapshot 被 tick 读取。
2. variant B 可以命中 live rule 漏掉的 topic。
3. 不命中的分流 topic 仍写入 exposure。
4. 命中的 topic 写入：
   - `watch_items`
   - `watch_hits`
   - `watch_hits_experiment`
   - `web_admin_experiment_exposures`
5. `ExperimentService.metrics(exp_id)` 返回：
   - exposure 数正确；
   - hits 数正确；
   - hit_rate = hits / exposures；
   - feedback_good / feedback_bad / precision 在 `web_admin_hit_feedback.label` schema 下正确。
6. 同一 topic 多次 tick 不重复 exposure（依赖 `INSERT OR IGNORE`）。

### R2. Harden Experiment Variant Payload Parsing

当前 runtime 和 adopt 都会从 `variant_a_payload` / `variant_b_payload` 反序列化 `WatchRule`。需要统一或至少对齐以下规则：

- 运行时评分时，variant rule 的稳定身份字段必须继承 live rule：
  - `name = live_rule.name`
  - `enabled`、`source_expr`、`notify_channels` 如果 payload 缺失则继承 live rule。
- adopt variant 时，也必须强制 `name = rule_name`，不能相信 payload 内的 `name`。
- list 字段必须从 JSON list 转成 tuple：
  - `include_keywords`
  - `exclude_keywords`
  - `regex_patterns`
  - `author_blacklist`
  - `notify_channels`
- 如果 payload 声明 `matching_mode != "keyword"`，本任务内不支持运行时实验评分，必须明确 fail-open 回落 live rule 或抛出可见错误；不要半支持。

建议做法：

- 增加一个小 helper，例如 `watch_runtime/ticks.py::_rule_from_experiment_payload(...)`，或放到 `web_admin/services/experiments.py` 中作为纯函数。
- runtime `_build_experiment_plan()` 和 `ExperimentService.adopt()` 复用同一解析逻辑，减少两处行为漂移。

### R3. Fix Adopt Variant Rule Identity

`ExperimentService.adopt(exp_id, variant, user)` 当前直接用 payload 构造 `WatchRule`。如果 payload 内 `name` 是 `"test_rule"`，而 experiment 的 `rule_name` 是 `"r1"`，采纳时会 upsert `"test_rule"`，而不是覆盖 `"r1"`。

必须修复：

- adopt 时强制 adopted rule 的 `name` 等于 experiment 的 `rule_name`。
- adopt 后 `WatchStore.get_rule_by_name(rule_name)` 能读到采纳后的 variant 字段。
- 不应创建 payload 中错误名字的新规则。
- rule version history 应记录在 live rule name 下。

新增测试建议放在：

- `web_admin/tests/test_experiments.py`

测试场景：

- 创建 live rule `r1`。
- 创建 experiment，payload 内故意写 `"name": "wrong_payload_name"`。
- start / adopt variant B。
- 断言：
  - `store.get_rule_by_name("r1")` 已变成 variant B 配置；
  - `store.get_rule_by_name("wrong_payload_name") is None`；
  - latest rule version 的 `rule_name == "r1"`。

### R4. Reduce Silent Metrics Failure

`ExperimentService._variant_metrics()` 目前对 feedback 查询包了 `except sqlite3.OperationalError: pass`。这曾经掩盖 `f.rating` 列名错误。

本任务要收紧这个行为：

- 如果 `web_admin_hit_feedback` 表不存在，可以兼容返回 0 并记录 debug/warning。
- 如果表存在但查询出错，例如列名错误、SQL 拼错，应记录 warning 并重新抛出，避免生产 metrics 静默变 0。

建议实现：

```python
def _table_exists(conn, table_name: str) -> bool:
    ...
```

然后在 `_variant_metrics()` 中：

- 表不存在：跳过 feedback 统计。
- 表存在：执行查询；`OperationalError` 不吞。

新增测试：

- 使用真实 schema 时 good/bad/precision 正确。
- 构造一个错误 schema（例如 feedback 表缺 `label` 列）时，`metrics()` 不应静默返回 0；应抛出 `sqlite3.OperationalError` 或项目内明确异常。

### R5. Keep Existing Phase 3 Fixes Green

不得破坏上一轮 7 项修复。完成后至少运行：

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_llm_first.py watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py web_admin/tests/test_experiments.py web_admin/tests/test_autotune.py web_admin/tests/test_auth_refresh.py web_admin/tests/test_rule_recommender.py
```

并新增运行：

```bash
pytest watch_runtime/tests/test_ticks_experiments_db.py web_admin/tests/test_experiments.py
```

如时间允许，运行：

```bash
pytest content_watch/tests watch_runtime/tests web_admin/tests
```

## Acceptance Criteria

- [ ] AC1：新增真实 DB 集成测试，使用真实 `WatchStore` + `ExperimentService` + SQLite 文件 DB。
- [ ] AC2：真实 DB tick 测试证明 variant 可以命中 live rule 漏掉的 topic。
- [ ] AC3：真实 DB tick 测试证明未命中 topic 仍记录 exposure。
- [ ] AC4：真实 DB tick 测试证明 hit 写入 `watch_hits_experiment`，且 variant 与 pre-scoring assignment 一致。
- [ ] AC5：真实 DB metrics 测试证明 `label` schema 下 good/bad/precision/hit_rate 正确。
- [ ] AC6：重复 tick 不重复 exposure。
- [ ] AC7：`ExperimentService.adopt()` 强制使用 experiment `rule_name`，不会因 payload name 创建错误规则。
- [ ] AC8：`_variant_metrics()` 不再吞掉真实 schema 错误；feedback 表缺失可以兼容，表存在但列错必须可见。
- [ ] AC9：上一轮定向测试矩阵保持通过。
- [ ] AC10：代码范围集中在 A/B experiment runtime/service/tests；不引入前端 UI、大型重构或新功能。

## Suggested Implementation Plan

1. 先加失败测试：
   - real DB tick integration；
   - adopt payload wrong name；
   - malformed feedback schema should not silently return 0。
2. 抽出 variant payload parser，统一 runtime/adopt 行为。
3. 修 `ExperimentService.adopt()` 的 rule identity。
4. 收紧 `_variant_metrics()` 的 `OperationalError` 行为。
5. 跑定向测试矩阵，必要时补小范围修复。

## Files Likely To Change

- `watch_runtime/ticks.py`
- `watch_runtime/tests/test_ticks_experiments_db.py`（新增）
- `watch_runtime/tests/test_ticks_experiments.py`（如 helper 需要轻微调整）
- `web_admin/services/experiments.py`
- `web_admin/tests/test_experiments.py`

可能需要参考但不一定修改：

- `content_watch/store.py`
- `content_watch/models.py`
- `content_watch/rules.py`
- `content_watch/scanner.py`

## Out of Scope

- 不做实验 dashboard / 前端卡片。
- 不做自动选择 winner / 自动 adopt。
- 不做 shadow experiment。
- 不支持 `llm_first` experiment runtime 执行；遇到 `matching_mode != "keyword"` 继续 fail-open 或显式拒绝。
- 不改 migrations，除非真实 DB 测试证明现有 migration 缺字段。
- 不重构整个 watch pipeline。

## Risks

- 真实 DB 集成测试如果直接使用完整 `EnrichmentPipeline`，会牵涉 collector content fetch，测试会变慢且脆。允许使用 fake pipeline，但必须用真实 `score_item()` 和真实 DB store/service。
- `WatchStore` 的迁移和 `ExperimentService` schema 初始化路径可能不同。测试应尽量走生产 app/store 初始化方式，避免手写一套假的 schema。
- 收紧 `OperationalError` 可能暴露已有测试 fixture 的旧 schema，需要同步修 fixture，而不是重新吞异常。

## Definition of Done

- 所有 AC1–AC10 完成。
- 新增/更新测试能够在本地稳定通过。
- 最终回复中贴出实际运行过的 pytest 命令和结果。
- 不回滚用户或其他 agent 的无关改动。

