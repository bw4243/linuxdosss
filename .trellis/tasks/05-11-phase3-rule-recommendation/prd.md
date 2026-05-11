# Phase 3 · Wave A · Rule Recommendation

## Goal

从历史命中 + 反馈数据中，自动挖掘出"还没被任何规则覆盖但用户可能感兴趣"的主题，生成候选新规则（name、include_keywords、source、threshold 建议），交用户审核后一键创建。

## 现状

* 用户目前主要靠手写 include_keywords 创建规则。
* Phase 2 已有内置模板（`web_admin/templates.py`），但都是静态的。
* 系统已有：
  - 每条命中 + 用户反馈（`watch_hits` + `watch_hit_feedback`）。
  - 规则 = keyword / regex / author / threshold。
  - `watch_items` 当前 **只保存"已命中"**（store.upsert_item 在 hit 成立时才写入）；**未命中的候选 item 并未持久化**。这是 MVP 设计——uncovered trend 类候选需要先扩展候选观测路径才能基于持久化数据做。

## 问题 / 触发点

1. 用户对新话题的敏感度高，但写规则有学习成本。
2. 现有内置模板只覆盖头部场景（抽奖 / 限免），长尾场景靠用户自己。
3. 用户 up 一个命中的同时也暗示了"这类主题我还想看更多"。

## Requirements

### 1. 两类候选来源（MVP 默认 seed-only）

* **Positive-feedback seed**（默认开启）：用户标 `good` 的命中，其标题中的高频 2–4 gram、tag、category 作为候选 keyword 来源。该来源仅依赖现有 `watch_hits + watch_hit_feedback`，无需新表。
* **Uncovered trend**（默认 **关闭**）：最近 N 天抓取到但未被任何规则命中的 items，按标题关键词聚类后的 top clusters。
  - **前置依赖**：必须先实现"候选观测"路径——在 fetch → candidate filter 阶段把丢弃的 candidate 写入新表 `watch_uncovered_items(id, source_key, title, author, fetched_at, signature_hash)`，带 24h–7d 滚动 retention。
  - 在前置依赖完成前，本来源不可用；setting `WATCH_RECOMMENDATION_UNCOVERED_ENABLED` 默认 `false`，强制开启会抛 `NotImplementedError`。
  - 若用户接受"MVP 简化路线"，可永久降级为 seed-only，把 uncovered trend 移到 Phase 3 后续迭代。

### 2. 候选生成
* 新服务 `web_admin/services/rule_recommender.py`。
* 输出：候选规则 list，每条 `{suggested_name, source_expr, include_keywords, threshold, rationale, evidence_topic_ids}`。
* 每条候选附带"预估命中数 / 周"与"预估 precision"（基于 seed 反馈）。

### 3. API
* `GET /admin/recommendations` — 列出候选（按预估分数排序，可分页）。
* `POST /admin/recommendations/accept` — body `{recommendation_id, overrides?}`；写入 `upsert_rule`，标记该候选已被接受。
* `POST /admin/recommendations/dismiss` — 冷却期内不再推。
* `POST /admin/recommendations/refresh` — 强制重算候选（admin only）。
* RBAC：read = viewer+，accept/dismiss = operator+。

### 4. 候选持久化
* 新表 `web_admin_rule_recommendations(id, created_at, suggested_name, payload_json, rationale, status, evidence_json)` — status: `pending` / `accepted` / `dismissed` / `expired`。
* Retention：status != pending 的行走统一 retention job（expired 默认 30 天）。

### 5. Dashboard 集成
* KPI：pending_recommendations、accepted_last_30_days、dismiss_rate。

## Acceptance Criteria

- [ ] 给定 100 条含反馈的 item，`rule_recommender.generate()` 返回有意义的候选（非随机）。
- [ ] Accept 候选后生成的规则与候选字段一致；支持 overrides。
- [ ] Dismissed 候选在冷却期（默认 14 天）不再出现。
- [ ] 评估指标 estimated_hits_per_week / estimated_precision 可复现。
- [ ] 测试覆盖：候选生成 / accept / dismiss / evidence 链接到实际 topic。

## Technical Approach

### 算法
MVP 采用朴素 NLP：
1. 中文分词可选：若项目已有 `jieba` 或类似则用；否则 fallback 到 N-gram 字符级。
2. TF-IDF on titles / excerpts，取每个候选 cluster 的代表词。
3. Clustering：简单 K-means on TF-IDF 向量，或直接用 top N-gram 作 seed。

> 这是 3+ 月长期项，允许引入一个小依赖（如 scikit-learn）；但 MVP 能不引入就不引入，先用 `collections.Counter` + 停用词表。

### Feature 提取复用 `feedback-auto-tune` 管道
* `autotune.py` 已有规则级 precision / feedback 统计；
* `rule_recommender` 再加：
  - `positive_seed_ngrams(user_goods)` —— 从标 `good` 的命中标题里抽 n-gram（MVP 唯一可用来源）。
  - `uncovered_items_recent(days)` —— **依赖前述 `watch_uncovered_items` 表**；表未启用前调用直接返回空列表 + 警告，不要"靠从 `watch_items` 反推"，因为后者只含已命中项。

### Dependencies
* 依赖 `feedback-auto-tune` 的 feature utility（两者共享 `autotune/features.py` 或类似）。
* 不依赖其他 Wave 项。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| 中文分词质量差导致候选无意义 | 先用停用词 + N-gram，人工审核把关；质量明显低时拉回算法 |
| 候选太多导致审阅疲劳 | `GET /admin/recommendations?limit=...`；默认按预估收益排序；可选阈值过滤 |
| 依赖增加 | MVP 不引入外部依赖；若后续需要再评估 |

回滚：`WATCH_RECOMMENDATION_ENABLED=false` + drop 候选表。

## 测试矩阵

* 单测：n-gram 提取 / TF-IDF / cluster；停用词过滤。
* 集成：假数据跑一次 refresh，检查候选包含预期 keywords；accept 后生成规则。
* 边界：无数据时 refresh 返回空；dismissed cooldown 生效。

## Out of Scope

* LLM 生成规则（用 prompt 让 LLM 写 include_keywords）—— 放到 LLM-first 之后再评估。
* 基于 embedding 的语义聚类 —— 依赖 semantic-dedup。
* 跨 workspace 推荐 —— 依赖 multi-user。

## ADR-lite

**Context**：用户写规则的学习曲线陡；长尾场景难覆盖。

**Decision**：用朴素 NLP（TF-IDF + n-gram）生成候选，走"建议 + 人工 accept"流程，与 auto-tune 共享 feature 管道。

**Consequences**：
* 好处：零 ML 依赖；候选人工审核避免乱改规则。
* 代价：对专业名词、专有名词识别差；需要后续用 embedding 升级（Wave C 后）。
