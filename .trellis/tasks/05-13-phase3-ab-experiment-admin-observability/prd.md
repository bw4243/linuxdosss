# A/B Experiment Admin Observability

## Goal

在 Phase 3 A/B experiment 底层运行时与真实 DB 路径已可信的基础上，补齐管理端可观测性：让 Web Admin 能直接读取 running experiments 的卡片级摘要、variant 指标、样本量提示、adopt/discard 前确认信息，并把相关 API / metrics / README 测试化。

本任务优先做 **backend/API observability**，不做大型前端 SPA。若当前项目没有独立前端页面，本任务输出应足以支持后续 UI 直接渲染。

## Background / Current Baseline

上一任务已提交：

- Commit: `592b76a fix: harden phase3 experiment and llm paths`
- Trellis task: `.trellis/tasks/05-12-phase3-ab-experiment-db-hardening`

已完成能力：

- A/B experiment runtime 使用 pre-scoring split。
- exposure 覆盖所有分流 topic。
- hit variant 写入真实 DB。
- `ExperimentService.metrics()` 在真实 `label` schema 下可信。
- `ExperimentService.adopt()` 使用共享 `parse_variant_payload()`，继承 live rule stable fields。
- Backend regression baseline:
  - `20 passed`: `watch_runtime/tests/test_ticks_experiments_db.py web_admin/tests/test_experiments.py`
  - `128 passed`: Phase 3 directed tests
  - `754 passed`: `content_watch/tests watch_runtime/tests web_admin/tests` excluding two Tkinter GUI tests

当前已有 API：

- `GET /admin/experiments`
- `GET /admin/experiments/{id}`
- `GET /admin/experiments/{id}/metrics`
- `POST /admin/experiments`
- `POST /admin/experiments/{id}/start`
- `POST /admin/experiments/{id}/stop`
- `POST /admin/experiments/{id}/adopt`
- `POST /admin/experiments/{id}/discard`
- `/metrics` 已有 experiment counters。
- `/admin/dashboard` 已有 `running_experiments` 和 `pending_experiments_drafts` 计数。

## Problem Statement

底层实验数据已可信，但管理端仍缺“可决策”的观测聚合：

- 列表页只返回 experiment record，不包含 variant metrics，UI 需要 N+1 调 metrics。
- `metrics()` 只给 raw numbers，缺少用户可读的 summary / warning。
- adopt/discard 前没有确认摘要，管理员无法一眼看到将采纳哪个 variant、当前样本是否足够、precision/hit_rate 差异如何。
- `/admin/dashboard` 只有 running/draft 计数，没有 running experiment cards。
- README 只描述基础 endpoints，没有说明推荐的管理端展示字段和确认流程。

## Requirements

### R1. Add Experiment Summary DTO

新增服务层聚合方法，建议在 `web_admin/services/experiments.py`：

```python
ExperimentService.summary(exp_id: int) -> ExperimentSummary
ExperimentService.list_summaries(status: Optional[str] = None, rule_name: Optional[str] = None, limit: int = 100) -> list[ExperimentSummary]
```

Summary 至少包含：

- experiment record 基本字段：
  - `id`
  - `name`
  - `rule_name`
  - `status`
  - `traffic_split`
  - `started_at`
  - `ended_at`
  - `winner`
  - `notes`
- variant metrics：
  - `variant_a`
  - `variant_b`
  - `sample_size_sufficient`
- derived fields：
  - `leading_variant`: `"a" | "b" | null`
  - `lead_reason`: 简短机器可读字符串，如 `"precision"`, `"hit_rate"`, `"insufficient_sample"`, `"tie"`, `"no_feedback"`
  - `precision_delta`: `variant_a.precision - variant_b.precision`
  - `hit_rate_delta`: `variant_a.hit_rate - variant_b.hit_rate`
  - `warnings`: list[str]，例如：
    - `"insufficient_sample"`
    - `"no_feedback"`
    - `"zero_exposure"`
    - `"imbalanced_exposure"`

排序建议：

- running first
- then draft
- then stopped
- then adopted/discarded
- within same status: newest id first

### R2. Extend API For Card-Level Observability

新增或扩展 endpoints：

1. `GET /admin/experiments/summary?status=&rule_name=`
   - viewer+
   - feature flag off 时返回 `{"items": []}`，与现有 list 行为一致。
   - 返回 `{"items": [summary...]}`。

2. `GET /admin/experiments/{id}/summary`
   - viewer+
   - 404 when not found。

3. `GET /admin/experiments/{id}/adopt-preview?variant=a|b`
   - admin only 或 viewer+ 均可，但如果只作为确认信息，建议 viewer+ 也可读；真正 adopt 仍 admin only。
   - 返回：
     - summary
     - selected variant
     - selected variant payload parsed outcome summary
     - live rule name
     - fields that will change:
       - include_keywords
       - exclude_keywords
       - regex_patterns
       - author_blacklist
       - threshold
       - weight
       - notify_channels
       - matching_mode
     - warnings
   - 不执行写入。

如果实现 `adopt-preview` 成本偏高，至少实现 `summary` endpoints；但 PRD 首选包含 preview。

### R3. Dashboard Should Expose Running Experiment Cards

扩展 `/admin/dashboard` 或新增 `/admin/dashboard/experiments`：

推荐做法：新增 `experiments` 字段到 dashboard payload：

```json
{
  "running_experiments": 2,
  "pending_experiments_drafts": 1,
  "experiments": {
    "running": [
      {
        "id": 1,
        "name": "...",
        "rule_name": "...",
        "variant_a": {...},
        "variant_b": {...},
        "sample_size_sufficient": false,
        "leading_variant": null,
        "warnings": ["insufficient_sample"]
      }
    ]
  }
}
```

约束：

- Dashboard 只返回 running summaries，最多 10 条，避免响应过大。
- Feature flag off 时 `experiments.running = []`。
- 不能因为某个 experiment metrics schema 异常导致整个 dashboard 500；记录 warning，返回该 experiment 的 `warnings=["metrics_unavailable"]` 或跳过，并保持 dashboard 可用。

### R4. Prometheus Metrics Enhancement

当前 `/metrics` 已有 experiment counters。补充有用但低基数的 metrics：

- `web_admin_experiment_variant_exposures_total{variant="a|b"}`
- `web_admin_experiment_variant_hits_total{variant="a|b"}`
- `web_admin_experiment_variant_feedback_total{variant="a|b",label="good|bad|skip"}`

注意：

- 不要把 `experiment_id` / `rule_name` 作为 Prometheus label，避免高基数。
- 如 DB/schema 缺失，保留现有 fail-soft 输出 0。

### R5. Tests

新增/更新测试：

- `web_admin/tests/test_experiments.py`
  - service summary derived fields
  - no feedback warning
  - insufficient sample warning
  - leading variant tie / precision winner
  - adopt-preview does not write DB
- `web_admin/tests/test_dashboard.py`
  - dashboard includes running experiment summaries
  - feature flag off returns empty running experiment cards
  - metrics unavailable does not break whole dashboard
- `web_admin/tests/test_dashboard.py` or `test_metrics`
  - `/metrics` includes new aggregate variant metrics and does not expose high-cardinality labels.

Existing tests must remain green.

### R6. Documentation

Update `web_admin/README.md` A/B Testing section:

- Document summary endpoints.
- Document adopt-preview endpoint.
- Document dashboard experiment cards.
- Document warning meanings:
  - `insufficient_sample`
  - `no_feedback`
  - `zero_exposure`
  - `imbalanced_exposure`
  - `metrics_unavailable`
- Clarify that `leading_variant` is advisory only; admin must still explicitly call adopt.

## Acceptance Criteria

- [ ] AC1: `GET /admin/experiments/summary` returns card-ready summaries with metrics and derived fields.
- [ ] AC2: `GET /admin/experiments/{id}/summary` returns one summary or 404.
- [ ] AC3: `GET /admin/experiments/{id}/adopt-preview?variant=a|b` returns no-write confirmation data including selected variant and field-level changes.
- [ ] AC4: Dashboard includes up to 10 running experiment summary cards and remains available if one experiment metrics calculation fails.
- [ ] AC5: Prometheus `/metrics` includes aggregate variant exposures/hits/feedback metrics without high-cardinality experiment_id/rule_name labels.
- [ ] AC6: Feature flag off behavior remains consistent: list/summary GETs return empty data, mutating endpoints return 503.
- [ ] AC7: RBAC is correct: summary readable by viewer+, adopt remains admin-only; adopt-preview read access is documented and tested.
- [ ] AC8: README documents new summary/preview/dashboard observability semantics.
- [ ] AC9: Existing Phase 3 regression tests remain green.
- [ ] AC10: No frontend SPA rewrite, no shadow experiment, no automatic winner adoption.

## Suggested Implementation Plan

1. Add summary DTO/dataclass and pure helper methods in `ExperimentService`.
2. Add service unit tests for summary derived fields.
3. Add router endpoints:
   - `/summary`
   - `/{id}/summary`
   - `/{id}/adopt-preview`
4. Add router tests for RBAC, feature flag, 404/422.
5. Extend dashboard service and tests.
6. Extend Prometheus metrics and tests.
7. Update README.
8. Run targeted and backend regression tests.

## Files Likely To Change

- `web_admin/services/experiments.py`
- `web_admin/routers/experiments.py`
- `web_admin/services/dashboard.py`
- `web_admin/routers/admin.py`
- `web_admin/routers/metrics.py`
- `web_admin/tests/test_experiments.py`
- `web_admin/tests/test_dashboard.py`
- `web_admin/README.md`

## Out of Scope

- No frontend SPA / visual charts.
- No automatic winner selection.
- No statistical significance calculation beyond existing `sample_size_sufficient`.
- No shadow mode.
- No multi-variant experiments.
- No llm_first experiment runtime expansion.

## Quality Gates

Minimum:

```bash
pytest web_admin/tests/test_experiments.py web_admin/tests/test_dashboard.py
pytest content_watch/tests/test_semantic.py content_watch/tests/test_llm_first.py watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py watch_runtime/tests/test_ticks_experiments_db.py web_admin/tests/test_experiments.py web_admin/tests/test_autotune.py web_admin/tests/test_auth_refresh.py web_admin/tests/test_rule_recommender.py
```

If time allows:

```bash
pytest content_watch/tests watch_runtime/tests web_admin/tests --ignore=content_watch/tests/test_watch_tab.py --ignore=content_watch/tests/test_watch_tab_status.py
```

## Definition of Done

- AC1–AC10 completed.
- Tests above pass locally.
- README updated.
- Trellis task status remains `planning` until implementation is reviewed; implementation agent should mark completed only after verification.

