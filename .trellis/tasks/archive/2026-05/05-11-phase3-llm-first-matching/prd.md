# Phase 3 · Wave B · LLM-first Matching Mode

## Goal

新增 `matching_mode = llm_first` 规则类型，让 LLM 直接在全文级做主观判定（如"是否值得买"、"是否真有 deal 价值"），不再强依赖 keyword 命中。在成本控制已就绪的基础上安全落地。

## 现状

* 当前规则是 keyword / regex / author + 分数阈值；语义判定是 post-filter（keyword 命中后 LLM 审核）。
* 基础设施已就绪：
  - `content_watch/llm_cache.py` — 响应缓存。
  - `WATCH_LLM_DAILY_TOKEN_BUDGET`、`WATCH_LLM_MARGINAL_*` — 成本护栏。
  - `WATCH_JUDGE_SYSTEM_PROMPT` / `WATCH_JUDGE_USER_PROMPT_TEMPLATE` — prompt 可热更新。

## 问题 / 触发点

1. 许多有价值的规则无法用 keyword 表达（"值得买"、"干货"、"真免费不钓鱼"）。
2. Keyword 规则误报率高，LLM 审核只是救火；让 LLM 直接决定可以一次到位。
3. 现有 prompt 针对"相关性"判定，不适用于主观规则；需要 per-rule prompt。

## Requirements

### 1. Rule schema 扩展
* `WatchRule` 新增字段：
  - `matching_mode: Literal["keyword", "llm_first"]`（默认 `"keyword"`，保持向后兼容）。
  - `llm_prompt: str | None` —— 该规则专属 prompt 模板（可 override 全局模板）。
  - `llm_must_match_keywords: bool` —— llm_first 时是否仍要求命中至少一个 include keyword（默认 false）。
* 数据库迁移：`ALTER TABLE watch_rules ADD COLUMN matching_mode ...` + `ALTER TABLE watch_rules ADD COLUMN llm_prompt_template ...`。

### 2. Pipeline
* `watch_runtime/ticks.py`：
  - keyword 模式保持不变。
  - llm_first 模式：不做 keyword/regex 打分，直接进入 LLM judge 阶段；item 进入 `batch_judge` 时携带 per-rule prompt。
  - 若 `llm_must_match_keywords=true`，先过 keyword 过滤再进 LLM（半 llm_first）。
* `content_watch/semantic.py::ContentSemanticJudge` 允许 per-item prompt override；内部 cache key 包含 prompt hash。

### 3. 成本与降级（**fail-closed**）

* Budget 命中 → llm_first 规则**统一 skip**：当天预算耗尽后，该规则的剩余候选不再调 LLM，也**不**走 keyword 兜底、**禁止 approve all**。
* 设计原则：llm_first 是"主观判定"规则，没有 LLM 的判定无法做出可信结论，宁可漏推也不能因为预算耗尽而把所有候选推出去（fail-closed）。
* 不再提供 `fallback_to_keyword` / `approve_all` 选项；setting `WATCH_LLM_FIRST_BUDGET_FALLBACK` **删除**。预算耗尽路径在代码中是固定的 `skip + 记 audit + dashboard 指标 +1`。
* Dashboard 增加 "llm_first_rules_active"、"llm_first_hits_today"、"llm_first_skipped_due_to_budget_today"。

### 4. UI / API
* Rule CRUD 接受 `matching_mode` 与 `llm_prompt` 字段；对 llm_first 必填 prompt。
* `POST /watch/rules/preview` —— body 包含 candidate topic_id；返回 llm_first 规则的判定结果（不落库）。用于规则调试。

## Acceptance Criteria

- [ ] 创建 llm_first 规则后，tick 不再用 keyword 打分而是直接调 LLM。
- [ ] Per-rule prompt override 生效；cache 按 prompt hash 分桶。
- [ ] Budget 命中后 llm_first 规则一律 skip，绝不退化到 keyword、绝不 approve all；skip 计入 dashboard 指标与 audit log。
- [ ] Rule preview 端点返回判定结果 + 依据。
- [ ] 测试覆盖：keyword 模式不受影响 / llm_first 模式命中 / budget 降级 / prompt 缓存 hit 率。

## Technical Approach

### 关键决策

| 决策点 | 选项 | 推荐 |
|--------|------|------|
| Per-rule prompt 存储 | 独立字段 / 引用全局模板 | 字段（可空时 fallback 全局） |
| LLM 调用粒度 | per-item / batch | batch（保留现有 batch_judge 架构） |
| Threshold 意义 | LLM confidence 下限 / 丢弃 | 作为 confidence 下限；threshold 默认 0.6 |
| Keyword 完全绕过 | 是 / 混合 | 支持混合（`llm_must_match_keywords`） |

### Cache
* 关键：全局 prompt 与 per-rule prompt 要分别 cache；cache key 包含 `prompt_hash`。
* 现有 `LLMCache` 已用 `sha256(model|system|user)`；per-rule prompt 改 system 部分即可自然分桶。

### Dependencies
* cost control、prompt templates、cache 都已完成（Phase 2）。
* 与 ab-testing 自然配合：llm_first 规则可在 experiment 中对比 keyword 版本。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| LLM 成本失控 | 默认 budget 上限严格；llm_first 必须配 budget（设置校验） |
| LLM 延迟导致 scan tick 变慢 | 保留 marginal-only 不适用；改用 batch + cache；设 timeout |
| Prompt 写不好 → 高假阳 | 在 `/watch/rules/preview` 里打磨；rule-recommendation 里也可用 ab-testing 对比 |
| 用户滥用 llm_first（全站扫描） | 规则创建时，若 source_expr 覆盖 latest 且 matching_mode=llm_first，加警示或额外确认 |

回滚：`ALTER TABLE ... DROP COLUMN matching_mode`；已存在的 llm_first 规则降级为 keyword 模式（兼容性需要 migration 做"如果是 llm_first 则 disable"）。

## 测试矩阵

* 单测：`batch_judge` per-item prompt override；budget fallback 策略。
* 集成：创建 llm_first 规则 → 扫描 → LLM mock → 检查命中；budget 耗尽后走 skip 路径，验证"绝不 approve all、绝不退化到 keyword"。
* 性能：llm_first 规则数量大时 cache hit 率（通过 telemetry）。

## Out of Scope

* LLM-assisted 规则生成（用 LLM 直接生成 include_keywords） —— rule-recommendation Wave 后评估。
* 多 LLM provider 路由（OpenAI / Claude / Gemini per rule）。
* 流式 LLM 响应（streaming token）。

## ADR-lite

**Context**：主观规则写不成 keyword；LLM 当 post-filter 浪费 keyword 误报资源。

**Decision**：新增 `matching_mode`，llm_first 直接让 LLM 判；per-rule prompt；严格 budget + fallback。

**Consequences**：
* 好处：支持主观场景；与现有 keyword 模式并存。
* 代价：LLM 成本上升；需要严格 budget 与 ab-testing 验证。
