# watch pipeline LLM 批量筛选重构

## Goal

重构 watch pipeline 的 LLM semantic judge：所有匹配候选在去重后批量走一次 LLM 调用，
而非当前仅对弱标题命中做单帖判断。目标是最大化 LLM 筛选覆盖率，同时通过去重前置+批量
合并控制成本和延迟。

## What I already know

* 当前 `ContentSemanticJudge`（`content_watch/semantic.py:55`）在 `pipeline.enrich()` 内部
  调用，仅对 title-only、分数 < instant_push_score_threshold 的弱命中触发
  （`pipeline.py:263 _needs_semantic_judge`）
* 去重 `Deduplicator.evaluate()`（`dedup.py:200`）在 pipeline 之后、scan_tick 内执行，
  意味着 LLM 调用浪费在重复帖上
* `Deduplicator.evaluate(item, rules)` 需要 `item.matched_rules`，返回每个规则的
  DedupVerdict（NEW/REFRESH/SUPPRESS）
* `should_dispatch(verdict)` 对 NEW/REFRESH 返回 True
* 当前 fail-open 设计：LLM 超时/异常 → 默认放行，不打断 watch
* `relevance_threshold > 0` 才启用 judge，否则整段跳过
* scan_tick 流程：scan → enrich → dedup.evaluate → persist → dispatch → dedup.register

## Assumptions (temporary)

* 批量大小默认 5 帖/次（可在 WatchSettings 配置）
* 保持 fail-open 语义：LLM 故障 → 全部放行
* 保持 relevance_threshold 开关：= 0 时不走 LLM

## Open Questions

（无阻塞问题 — 所有技术决策已从代码分析得出）

## Requirements

1. 所有规则匹配的候选（非阻塞、非去重抑制）最后都经过 LLM 判断
2. 去重检查移至 LLM 之前，SUPPRESS 的帖不调 LLM
3. 多帖合并为单次 LLM 调用（批量）
4. 批量大小可配置（`WatchSettings.llm_batch_size`，默认 5）
5. 保持 fail-open：LLM 异常 → 该批全部放行
6. 保持 `relevance_threshold` 开关
7. 不改变 scanner、pipeline.enrich() 的核心打分逻辑
8. 不改变 dedup.register() 的调用时机（仍由 scan_tick 控制）

## Acceptance Criteria

* [ ] `_needs_semantic_judge` 门控移除（或简化为全放行）
* [ ] `ContentSemanticJudge.batch_judge()` 能处理 N 帖一次 JSON 调用
* [ ] scan_tick 中 dedup.evaluate() 在 LLM 之前执行
* [ ] 仅 NEW/REFRESH 帖进入 batch_judge，SUPPRESS 跳过
* [ ] 单帖异常不中断整批，fail-open 逐帖降级
* [ ] 现有 `test_pipeline.py` 和 `test_semantic.py` 测试更新通过
* [ ] 新增：dedup 前置测试、批量 judge 测试、部分失败降级测试
* [ ] `py_compile` 所有改动文件通过

## Definition of Done

* Tests added/updated (unit)
* py_compile green
* 现有 watch 功能回归：keyword 命中→dedup→LLM→dispatch 路径正常
* 批量 LLM 调用次数 = ceil(新帖数/batch_size)，而非新帖数

## Technical Approach

**当前流程：**
```
scan → enrich(含LLM门控) → dedup.evaluate → persist → dispatch
```

**重构后流程：**
```
scan → enrich(纯打分,不含LLM) → dedup.evaluate → batch_judge(NEW/REFRESH) → persist → dispatch
```

### 改动点

#### 1. `content_watch/semantic.py` — 新增 `batch_judge()`

```python
async def batch_judge(
    self,
    items: list[tuple[WatchItem, TopicContent | None, ItemScore]],
) -> dict[int, SemanticVerdict]:
    """批量判断，key=topic_id。"""
```

- prompt 包含 N 个帖子的 title/body/reply/matched_terms
- 要求 LLM 返回 JSON 数组 `[{topic_id, is_relevant, confidence, reason}, ...]`
- 逐帖解析，异常帖 fail-open（approved=True）
- 单帖解析失败不影响其他帖

#### 2. `content_watch/pipeline.py` — 移除 LLM 调用

- 删除 `enrich()` 中的 `_semantic_judge` 参数和调用
- 删除 `_needs_semantic_judge()` 方法
- pipeline 回归纯打分职责（IO + 规则评估）

#### 3. `linux_do_gui.py` scan_tick — 重组流程

```python
# 1. enrich（纯打分，无 LLM）
pipeline_result = await runtime["pipeline"].enrich(candidates, rules, collector=collector)

# 2. dedup 分组：SUPPRESS 的跳过
new_hits = []
for hit in pipeline_result.hits:
    verdicts = runtime["dedup"].evaluate(hit.item, rules)
    if any(should_dispatch(v) for v in verdicts):
        new_hits.append((hit, verdicts))
    else:
        # register suppress verdicts
        for v in verdicts: runtime["dedup"].register(v)

# 3. 批量 LLM 判断
if runtime["semantic_judge"] is not None and new_hits:
    batch_input = [(h.item, h.content, h.second_pass) for h, _ in new_hits]
    sem_verdicts = await runtime["semantic_judge"].batch_judge(batch_input)
    # 过滤被 LLM 拒绝的
    new_hits = [(h, v) for h, v in new_hits
                if sem_verdicts.get(h.item.topic_id, SemanticVerdict(True, 1.0, "")).approved]

# 4. persist + dispatch
for hit, verdicts in new_hits:
    # ... existing persist/dispatch logic
```

#### 4. `ai_comment_core/settings.py` — 新增 `llm_batch_size`

```python
llm_batch_size: int = 5  # 每次 LLM 调用最大帖子数
```

#### 5. GUI 初始化 — 移除 pipeline 中的 semantic_judge 传入

`EnrichmentPipeline(dispatcher, watch_settings)` 不再接收 `semantic_judge`

### 批量 Prompt 设计

```
system: 你是论坛帖子相关性审查器，只返回 JSON 数组。

user:
请判断以下 N 个帖子是否围绕命中关键词展开，而不是顺带提到。
对每个帖子返回: {"topic_id": ..., "is_relevant": true/false, "confidence": 0.0-1.0, "reason": "一句话原因"}

[帖子 1]
topic_id: 12345
标题: ...
命中关键词: GPT, API
规则分数: 3.50
命中规则: AI工具
正文: ...
回复样本:
- user1: ...

[帖子 2]
...

请只返回 JSON 数组：[{...}, ...]
```

## Decision (ADR-lite)

**Context**: 当前 LLM 语义判断门控太窄（仅弱标题命中），且位于去重之前，造成重复帖浪费 LLM 调用。

**Decision**: 采用方案 C — 将 LLM 移至去重之后，支持批量调用，所有非重复匹配候选都经过 LLM。

**Consequences**:
- 成本：每轮从 ~5 次 LLM 调用降至 ~1-3 次（批量），但覆盖面从 ~5 帖扩至 ~10-15 帖
- 延迟：单次 LLM 调用稍慢（多帖），但总调用次数减少
- 管线清晰度：pipeline 回归纯打分，scan_tick 负责编排
- 风险：批量 prompt 解析更复杂，需要处理部分失败

## Out of Scope

* 不做跨轮缓存（上一轮 LLM 结果不复用）
* 不改 scanner 第一遍打分逻辑
* 不改 dedup 持久化机制
* 不引入 embedding/向量检索（纯 LLM JSON 调用）
* 不改 notifier/push 逻辑

## Technical Notes

* 关键文件：`content_watch/semantic.py`, `content_watch/pipeline.py`,
  `linux_do_gui.py:4962-5125`, `ai_comment_core/settings.py`
* 测试文件：`content_watch/tests/test_semantic.py`, `content_watch/tests/test_pipeline.py`
* `AIService.generate_json()` 支持 system_prompt + user_prompt，temperature=0
* `TopicContent` 是 mutable dataclass，可安全传入 batch_judge
