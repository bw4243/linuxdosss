# Phase 3 · Wave C · Semantic Deduplication

## Goal

把当前基于 `source_key + topic_id + rule_hash` 的 keyword dedup 升级为支持"语义重复"的 dedup：用 text embedding 计算命中标题 / 摘要的相似度，相似度高于阈值视为重复，避免同一话题不同帖反复推。

## 现状

* `content_watch/dedup.py::Deduplicator` 用 `compute_dedup_key(item, rule)` 生成字符串 key：source + (topic_id | normalized_url) + rule_hash。
* 完全不能识别"同一话题由不同用户发的另一个帖"——它们 topic_id 不同，key 不同，各推一次。
* 示例：3 个用户连续发"限免游戏 XXX"，当前会推 3 次。

## 问题 / 触发点

1. 热门话题短时间内有多个相似帖，用户会被重复推送打扰。
2. Keyword dedup 完全无法捕获同义表述。
3. 现代 embedding 模型（OpenAI text-embedding、sentence-transformers、cohere）已非常成熟，成本可控。

## Requirements

### 1. Embedding pipeline（**只对候选命中算，不对所有 fetched item 全量算**）

* Embedding 计算的触发点是**已通过 keyword/regex/threshold 的候选命中**，不是 fetch 阶段的所有 item；这条是硬约束，避免对未命中的全量 item 跑 embedding 造成成本失控。
* 流程：
  1. 候选命中通过 keyword dedup 后进入 `SemanticDeduplicator.maybe_skip(item, rule)`。
  2. 命中 item 计算（或从 cache 取）embedding。
  3. 与窗口内同规则历史命中的 embedding 做余弦比较，超过阈值则跳过本次推送。
* Embedding 缓存表 `watch_item_embeddings(item_id, model, vector_blob, created_at)`：只为"曾经成为候选命中"的 item 保留。
* Embedding 来源优先级：
  1. 本地模型（`sentence-transformers` 或 `fastembed`）—— 零额外 API 成本，但首次引入依赖。
  2. OpenAI embedding（复用现有 AI service 配置）。
* 选择通过 setting `WATCH_EMBEDDING_BACKEND`。

### 2. 向量存储与相似度
* MVP：纯 SQLite BLOB，线性扫描最近 N 条（N <= 2000）。
* 可选增强（独立 settings 开关）：`sqlite-vec` 扩展（轻量、同库）；不装扩展时 fallback 到 Python。
* Embedding 计算用 `numpy`（引入最小依赖）；余弦相似度。

### 3. Dedup 决策
* 现有 keyword dedup 保留；在其之后增加 `SemanticDeduplicator`：
  - 计算当前 item 的 embedding；
  - 查询最近 `WATCH_SEMANTIC_DEDUP_WINDOW_HOURS`（默认 24）内该规则的所有命中 embedding；
  - 若最大余弦相似度 >= `WATCH_SEMANTIC_DEDUP_THRESHOLD`（默认 0.92），标为重复 → 不推。
* 两个 dedup 结果是"或"（任一判定重复 → 跳过推送）。
* 失败 fail-open：embedding 计算失败 → 跳过语义 dedup，走 keyword。

### 4. Settings
* `WATCH_SEMANTIC_DEDUP_ENABLED`（默认 false）。
* `WATCH_SEMANTIC_DEDUP_BACKEND`（"local" / "openai"）。
* `WATCH_SEMANTIC_DEDUP_THRESHOLD`（0.92）。
* `WATCH_SEMANTIC_DEDUP_WINDOW_HOURS`（24）。
* `WATCH_SEMANTIC_DEDUP_MAX_COMPARE`（2000，线性扫描上限）。

### 5. API / Observability
* `GET /admin/semantic-dedup/stats` — 命中次数、嫁接成功率、avg similarity。
* Dashboard 增加 "semantic_dedup_hits_today"、"embedding_calls_today"。

## Acceptance Criteria

- [ ] Embedding 仅对候选命中计算，全量 fetched item 不触发 embedding 调用（用 telemetry 验证 embedding_calls_today ≈ candidate_hits_today，而不是 fetched_items_today）。
- [ ] 启用 semantic dedup 后，三条相似帖只推一次（通过真实 embedding 或 mock 验证）。
- [ ] Fail-open：embedding 服务挂掉 → 老 keyword dedup 继续工作。
- [ ] 统计端点返回合理指标。
- [ ] 禁用 flag 时行为与当前完全一致。
- [ ] 测试覆盖：cosine 相似度 / 窗口过滤 / fail-open / enable/disable hot reload。

## Technical Approach

### 依赖管理

| 依赖 | 用途 | 是否可选 |
|------|------|----------|
| numpy | 向量运算 | 基本必须（也可手写） |
| sentence-transformers | 本地 embedding | 可选，包很大（~1GB model） |
| fastembed | 轻量本地 embedding | 可选（~50MB），推荐 |
| sqlite-vec | 高效向量索引 | 可选，MVP 不用 |
| openai SDK | API embedding | 可选（已有 AI service 可复用） |

MVP：`numpy` + OpenAI embedding via 现有 AI service；`fastembed` / `sqlite-vec` 作为后续可选。

### 性能
* 线性扫描 2000 条 × 768 维 cosine ≈ 几毫秒（numpy BLAS）；写死上限保证 worst case。
* Embedding 计算：本地模型 ~50ms/item；OpenAI API ~200ms。可用 queue 异步化（非 critical path）。

### Dependencies
* 独立模块；不依赖其他 Phase 3 项。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| Embedding 成本（OpenAI）高 | 只对 candidate hit 计算（不是每个 item）；cache 7 天；budget 护栏复用 |
| 本地模型包太大 | 默认后端 = OpenAI；本地作为可选 |
| 相似度阈值难调 | 提供 `/admin/semantic-dedup/preview?topic_id=...` 看相似度分布 |
| 误判（相似但不应去重的不同事件） | 阈值默认保守（0.92）；窗口短（24h） |

回滚：`WATCH_SEMANTIC_DEDUP_ENABLED=false`；drop embedding 表（已有 keyword dedup 继续）。

## 测试矩阵

* 单测：cosine 实现；窗口截断；fail-open 路径。
* 集成：mock embedding 服务，注入 3 条相似 item → 只一次推送。
* 配置：禁用时老路径不变；hot reload 阈值。
* 压测：2000 条 embedding × 768 维 cosine P99 延迟。

## Out of Scope

* Cross-rule 语义去重（只在同规则内做）。
* 跨 workspace（依赖 multi-user）。
* 自定义向量维度 / 模型 fine-tune。
* ANN 索引（FAISS / HNSW）—— 2000 条规模线性足够。

## ADR-lite

**Context**：keyword dedup 捕不到同义重复；用户抱怨"重复推送"。

**Decision**：在现有 keyword dedup 之后接一层 semantic dedup；默认 embedding 用 OpenAI（复用 AI service），sqlite-vec 可选；阈值保守 + 窗口短 + fail-open。

**Consequences**：
* 好处：显著降低相似重复打扰率。
* 代价：每个候选命中多 1 次 embedding 调用；需要额外的 budget 预算；debug 相似度需要工具。
