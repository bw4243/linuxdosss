# Phase 3 · Wave A · Feedback-driven Auto-tune

## Goal

基于用户反馈（`good` / `bad` / `skip`）与历史命中统计，为每条规则自动建议"阈值调整"与"增加 exclude keywords"；产出改动候选 + 预估影响，交由人工审核（一键接受 / 拒绝）。不自动改线上规则。

**反馈语义约定**（与 `web_admin_hit_feedback.label` 一致）：
* `good` —— 强正样本（用户明确认可命中）。
* `bad` —— 强负样本（用户明确否定命中）。
* `skip` —— **弱负样本**：用户略过未评分，仅作为辅助信号（权重远低于 `bad`），不与 `bad` 混合计入 precision 的分母。

## 现状

* `web_admin/routers/watch.py` 已有 `POST /watch/hits/{hit_id}/feedback`；表 `web_admin_hit_feedback(hit_id, user, label, note, created_at)`，`label CHECK IN ('good', 'bad')`（见 migration 010）。
* `POST /watch/hits/{hit_id}/skip` 是**独立端点**，更新 `watch_hits.status = 'skipped'`（非 `web_admin_hit_feedback.label`）。skip 语义存在 hit 行上，而非 feedback 表上。
* `content_watch/store.py::list_recent_hits_with_details` 返回命中 + 规则 + 分数。
* 规则版本历史：`list_rule_versions`、`rollback_rule_version`。
* `watch_tab_exports.py::suggest_exclude_keywords_from_titles` 已有朴素启发式（按词频），可复用。
* 当前没有"反馈分析"管道；反馈只在 hit detail 单点展示。

## 现状澄清（Phase 1 补）

PRD 最初写的 "与 `web_admin_hit_feedback.label` schema 一致（good/bad/skip）" 与实际代码不符：

1. **表名**：实际表是 `web_admin_hit_feedback`（非 `watch_hit_feedback`），列名是 `label`（非 `verdict`）。
2. **三值去向**：`good` / `bad` 存在 `web_admin_hit_feedback.label`（CHECK 约束只允许这两个值）；`skip` 存在 `watch_hits.status = 'skipped'`，由独立端点 `POST /watch/hits/{hit_id}/skip` → `store.mark_hit_skipped()` 写入。
3. **autotune 服务实现方向**：不新增 migration 改 CHECK 约束；改为在查询时 JOIN `watch_hits.status` 得出 skip 计数：
   ```sql
   SELECT
     SUM(CASE WHEN f.label = 'good' THEN 1 ELSE 0 END) AS good_count,
     SUM(CASE WHEN f.label = 'bad'  THEN 1 ELSE 0 END) AS bad_count,
     SUM(CASE WHEN h.status = 'skipped' AND f.label IS NULL THEN 1 ELSE 0 END) AS skip_count
   FROM watch_hits h
   LEFT JOIN web_admin_hit_feedback f ON f.hit_id = h.id
   WHERE h.rule_id IN (<versions of rule>)
   ```
   skip 与 good/bad 互斥（同一 hit 若已 feedback，不重复计为 skip），避免双重计数。
4. **权重**：`precision = good / (good + bad)` 严格只看 feedback 表；`weak_negative_signal = bad + WATCH_AUTOTUNE_SKIP_WEIGHT * skip_count`，skip_count 来自 watch_hits.status。

## 问题 / 触发点

1. 规则初次配置时的阈值通常不准，需要几天观察后手动调优。
2. 热门词汇（如"抽奖"）命中后有大量伪正例，需要不断补 exclude_keywords；手动低效。
3. 用户反馈数据目前只在 hit detail 展示，没有转化为行动建议。

## Requirements

### 1. 反馈聚合管道
* 新服务 `web_admin/services/autotune.py`；读取 hit + feedback + rule version。
* 以规则为单位计算：
  - `recent_hits_total`、`recent_good`（label=good）、`recent_bad`（label=bad）、`recent_skip`（label=skip）。
  - `precision = good / (good + bad)`；**skip 不进入主 precision 的分母**，仅作弱负信号参与"次级置信度"计算。
  - `weak_negative_signal = bad + α * skip`（默认 α=0.25，由 setting `WATCH_AUTOTUNE_SKIP_WEIGHT` 控制）。
  - `score_distribution`：命中分数与反馈的关系（低分 + good → 阈值偏高；高分 + bad → 需要 exclude）。

### 2. 建议生成
* 两类建议：
  - **阈值调整**：若 precision < `WATCH_AUTOTUNE_PRECISION_LO`（默认 0.5），建议提升阈值到能让 precision ≥ 0.7 的水平；若 precision > `WATCH_AUTOTUNE_PRECISION_HI`（默认 0.9）且近 30 天命中数 < X，建议降低阈值。
  - **Exclude keywords**：复用 `suggest_exclude_keywords_from_titles`，从被标 `bad` 的命中标题中提取高频非核心词；`skip` 的标题作为弱信号参与排序但不直接驱动 exclude 提议。
* 每条建议返回 `{rule_name, action, current_value, suggested_value, estimated_impact, evidence: [hit_ids]}`。
* `estimated_impact`：基于历史数据 simulate（若阈值改为 X，预计丢掉 N 个已 up 的命中 / 过滤掉 M 个已 down 的命中）。

### 3. API
* `GET /admin/autotune/suggestions?rule=...` — 列出建议。
* `POST /admin/autotune/apply` — body `{suggestion_id / rule_name + action + suggested_value}`；实际写入 `upsert_rule`，产生新 rule version。
* `POST /admin/autotune/reject` — 记录拒绝，短期内不再推相同建议。
* RBAC：read = viewer+，apply/reject = operator+。

### 4. Dashboard 集成
* Dashboard 增加 "autotune_pending_suggestions: N" 指标。
* 可选：定时生成建议（settings `WATCH_AUTOTUNE_AUTO_RUN`）。

## Acceptance Criteria

- [ ] 反馈数据转化为每规则 precision / support 指标。
- [ ] 阈值建议有明确的估算影响；applied 后产生新 rule version。
- [ ] Exclude keyword 建议来自 negative 反馈集合，非普通词频。
- [ ] Reject 的建议在冷却期内不再重复推。
- [ ] 测试覆盖：feedback → suggestion → apply → rule version + impact simulation。

## Technical Approach

### 算法方案

| 策略 | 复杂度 | 可解释性 | 推荐 |
|------|--------|----------|------|
| 规则级统计 + 阈值 bisect | 低 | 高 | ✅ MVP |
| Logistic regression on features | 中 | 中 | 可作为 Wave B+ |
| Bandit / RL | 高 | 低 | 长期 out-of-scope |

MVP 用规则级统计 + 简单阈值搜索：按已有命中分数 + 反馈，二分查找让 precision 达到目标的最小阈值。

### 数据
* Feedback 按规则聚合时直接 JOIN `watch_hits.rule_id → watch_rules.rule_hash`。
* 注意 rule_hash 会随 rule 变动；建议按规则名聚合（跨 version），并在 UI 标注"仅包含最近 N 版本的命中"。

### Dependencies
* 独立。为 `rule-recommendation` 提供共享的 feature 提取 utility。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| 建议错得离谱（反馈样本太少） | 只在 support >= `WATCH_AUTOTUNE_MIN_SUPPORT`（默认 20）时才出建议 |
| 用户盲目接受导致规则漂移 | 每次 apply 都走 rule version history；可回滚 |
| 估算影响偏差 | 明确说明估算基于历史；显示置信区间 |

回滚：`WATCH_AUTOTUNE_ENABLED=false` + drop 建议生成任务。

## 测试矩阵

* 单测：阈值 bisect 在给定分数集合上返回正确值；exclude keyword 提取排除现有 include keywords。
* 集成：人工造 50 个命中 + 反馈，生成建议并 apply，检查 rule version 变化与 dashboard 计数。
* 边界：support 不足时不出建议；reject 冷却期生效。

## Out of Scope

* 自动 apply（不审核直接改规则）。
* 基于 embedding 的 exclude keyword 建议（等 semantic-dedup 完成后再做）。
* Per-user / per-workspace 反馈（等 multi-user 后再做）。

## ADR-lite

**Context**：反馈数据已持续积累，但未转化为行动；阈值和 exclude keywords 需要大量手动调。

**Decision**：做"建议 + 人工 apply"流程，MVP 用规则级统计；不引入 ML 模型。

**Consequences**：
* 好处：可解释、可回滚、零 ML 依赖。
* 代价：对冷启动规则（反馈少）无帮助；留待后续改进。
