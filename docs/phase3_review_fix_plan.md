# Phase 3 审查问题具体修复方案

本文档针对 Phase 3 审查中提出的 7 个功能正确性问题给出可执行修复方案。优先级按审查结论排序：先修 P1 核心链路，再修 P2 数据准确性、配置回滚和推荐质量问题。

## 修复范围

- `content_watch/semantic.py`
- `watch_runtime/ticks.py`
- `web_admin/services/experiments.py`
- `web_admin/services/autotune.py`
- `web_admin/routers/auth.py`
- `web_admin/services/rule_recommender.py`
- 相关测试：
  - `content_watch/tests/test_semantic.py`
  - `content_watch/tests/test_llm_first.py`
  - `watch_runtime/tests/test_ticks_experiments.py`
  - `web_admin/tests/test_experiments.py`
  - `web_admin/tests/test_autotune.py`
  - `web_admin/tests/test_auth_refresh.py`
  - `web_admin/tests/test_rule_recommender.py`

## 1. P1: llm_first fail-closed 必须拒绝非数组/解析失败响应

### 当前问题

`SemanticJudge.batch_judge(..., fail_closed=True)` 在 `llm_first` 路径使用。当前 `_parse_batch_response()` 遇到非数组 JSON 时返回：

```python
SemanticVerdict(True, 1.0, "batch judge returned non-array")
```

外层 fail-closed 转换只匹配 reason 中含 `"fail-open"` 的结果，因此非数组响应会被错误批准。

### 修复方案

推荐将 fail-open/fail-closed 语义下沉到解析函数，避免依赖 reason 字符串匹配。

修改 `content_watch/semantic.py`：

```python
def _fallback_verdict(self, *, approved: bool, reason: str) -> SemanticVerdict:
    return SemanticVerdict(
        approved=approved,
        confidence=1.0 if approved else 0.0,
        reason=reason,
    )

def _parse_batch_response(
    self,
    data: object,
    items: list[tuple[WatchItem, TopicContent, ItemScore]],
    *,
    fail_closed: bool = False,
) -> dict[int, SemanticVerdict]:
    ...
```

具体规则：

- 非数组响应：
  - fail-open: `approved=True`, reason=`batch judge returned non-array; fail-open`
  - fail-closed: `approved=False`, reason=`batch judge returned non-array; fail-closed`
- malformed entry：
  - fail-open: 批准
  - fail-closed: 拒绝
- missing item：
  - fail-open: 批准
  - fail-closed: 拒绝

`batch_judge()` 调用改为：

```python
parsed = self._parse_batch_response(data, to_judge, fail_closed=fail_closed)
```

随后删除当前基于 `"fail-open"` 字符串的二次转换逻辑。

### 测试方案

新增或更新 `content_watch/tests/test_semantic.py`：

- `fail_closed=True` 且 LLM 返回 dict/object 时，所有待判定 topic 均 `approved is False`。
- `fail_closed=True` 且数组中某项 malformed 时，该项 `approved is False`。
- `fail_closed=True` 且返回数组缺少某个 topic 时，缺失项 `approved is False`。
- 保留 fail-open 现有行为，避免影响 keyword-mode 语义过滤。

更新 `content_watch/tests/test_llm_first.py`：

- llm_first 批量响应非数组时不会产生可派发 hit。

### 验收标准

- llm_first 路径下任何解析失败、非数组响应、缺失响应都不会批准候选。
- keyword-mode 默认 fail-open 行为不变。

## 2. P1: A/B 实验必须在评分前分流并使用 variant rule 评分

### 当前问题

`watch_runtime/ticks.py` 目前在 hit 已经用 live rule 评分、落库之后才调用 `_record_experiment_hit()`。这会导致：

- `variant_a_payload` / `variant_b_payload` 没有参与本次评分。
- 未命中候选不会记录 exposure。
- metrics 只是在既有 hit 上打标签，无法比较两个 variant 的真实命中率和质量。

### 修复方案

将实验分流移动到 pipeline enrich 之前。整体思路是：对同一批候选按实验 variant 分桶，用 variant rule 替换 live rule 进行评分；所有被分流候选先记录 exposure，命中的 hit 再记录 hit variant。

#### 2.1 增加实验计划构建函数

在 `watch_runtime/ticks.py` 中新增 helper：

```python
def _build_experiment_plan(
    *,
    exp_service: Any,
    exp_map: dict,
    seed: int,
    source: Any,
    candidates: list[WatchItem],
    keyword_rules: list,
) -> tuple[list, dict[tuple[int, str], tuple[int, str]]]:
    ...
```

返回值建议：

- `effective_rules`: 本 tick 实际参与 keyword pipeline 的规则列表。
- `assignment_by_topic_rule`: key 为 `(topic_id, rule_name)`，value 为 `(experiment_id, variant)`，用于后续命中落库时记录 `watch_hits_experiment`。

处理流程：

1. 遍历 `keyword_rules`。
2. 如果 rule 不在 `exp_map`，直接加入 `effective_rules`。
3. 如果 rule 有 running experiment：
   - 从 `variant_a_payload` / `variant_b_payload` 反序列化出两个 `WatchRule`。
   - 每个 variant rule 必须继承原始 rule 的稳定身份字段：
     - `name` 使用原 rule name，保证 dedup、record_hit、rule_id 仍落到同一规则维度。
     - `enabled`、`source_expr`、`notify_channels` 默认继承原 rule，除非 payload 明确要求覆盖且经过校验。
   - 对每个 candidate 用 `pick_variant(exp.id, exp.traffic_split, topic_id, source_key, seed=seed)` 分流。
   - 立即调用 `record_exposure(exp.id, variant, topic_id, source_key)`，用 `INSERT OR IGNORE` 保证幂等。
   - 对 variant a/b 分别调用 pipeline，或构造候选分桶后分别 enrich。

更稳妥的实现是将当前单次 enrich 拆成三段：

```python
normal_rules = [...]
experiment_jobs = [
    {
        "exp": exp,
        "variant": "a",
        "rule": variant_a_rule,
        "candidates": [...],
    },
    {
        "exp": exp,
        "variant": "b",
        "rule": variant_b_rule,
        "candidates": [...],
    },
]
```

然后：

```python
pipeline_hits = []

if normal_rules:
    result = await runtime["pipeline"].enrich(scan_result.candidates, normal_rules, collector=collector)
    pipeline_hits.extend(result.hits)

for job in experiment_jobs:
    if job["candidates"]:
        result = await runtime["pipeline"].enrich(job["candidates"], [job["rule"]], collector=collector)
        for hit in result.hits:
            experiment_assignment[(hit.item.topic_id, job["rule"].name)] = (job["exp"].id, job["variant"])
        pipeline_hits.extend(result.hits)
```

后续 dedup 阶段改为遍历 `pipeline_hits`，并用 `enriched_hit.second_pass.matched_rules` 或 hit 上的 rule 信息取对应 rule，而不是再对全量 `keyword_rules` 做无差别 dedup。

#### 2.2 命中落库后记录 hit variant

替换当前 `_record_experiment_hit()` 调用方式。不要在落库后重新 pick variant，而是使用评分前保存的 assignment：

```python
assignment = experiment_assignment.get((enriched_hit.item.topic_id, verdict.rule.name))
if assignment is not None:
    exp_id, variant = assignment
    _record_experiment_hit_variant(_exp_service, hit_id, exp_id, variant)
```

保留 `_record_experiment_hit_variant()` fail-open：

```python
def _record_experiment_hit_variant(exp_service: Any, hit_id: int, exp_id: int, variant: str) -> None:
    try:
        exp_service.record_hit_variant(hit_id, exp_id, variant)
    except Exception as exc:
        logger.warning("watch scan: experiment hit tracking failed ...")
```

#### 2.3 兼容 llm_first

本次审查问题指向 keyword pipeline 的 variant 评分。建议第一步只对 `matching_mode == "keyword"` 的实验启用评分前分流；如果运行中的 experiment 指向 llm_first rule，则明确记录 warning 并跳过实验分流，避免半实现造成误导。

### 测试方案

更新 `watch_runtime/tests/test_ticks_experiments.py`：

- running experiment 时，variant payload 中的 include/threshold 能实际决定是否命中。
- 未命中的分流候选也会记录 exposure。
- 命中的 hit 记录的 variant 与评分前分流一致，不在落库后重新随机。
- 关闭实验 feature/factory 缺失时，原有 live rule 流程不变。
- `record_exposure()` 抛错时扫描 fail-open，不影响普通 hit。

### 验收标准

- A/B metrics 的 hit_rate 可反映两个 variant 的真实召回差异。
- 未命中候选也进入 exposure 统计。
- 同一个 `(experiment_id, topic_id, source_key)` 多次 tick 不重复曝光。

## 3. P2: 实验反馈统计必须读取 `label` 列

### 当前问题

真实 schema 中 `web_admin_hit_feedback` 的反馈列是 `label`，但 `web_admin/services/experiments.py` 使用 `f.rating`。真实数据库会抛出 `no such column: f.rating`，随后被 `OperationalError` 吞掉，导致 good/bad/precision 全为 0。

### 修复方案

修改 `web_admin/services/experiments.py`：

```sql
AND f.label = 'good'
```

```sql
AND f.label = 'bad'
```

不要吞掉这个 schema 错误。建议将 `except sqlite3.OperationalError` 改为记录 warning 并重新抛出，或者只兼容旧 schema 时显式探测列名：

```python
columns = {
    row[1]
    for row in conn.execute("PRAGMA table_info(web_admin_hit_feedback)").fetchall()
}
feedback_col = "label" if "label" in columns else "rating"
```

项目当前其他服务已统一使用 `label`，推荐直接改为 `label`，并同步修测试 fixture。

### 测试方案

更新 `web_admin/tests/test_experiments.py` fixture：

```sql
CREATE TABLE IF NOT EXISTS web_admin_hit_feedback (
    hit_id INTEGER PRIMARY KEY,
    user TEXT,
    label TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
)
```

插入语句改为：

```sql
INSERT INTO web_admin_hit_feedback (hit_id, user, label, created_at)
VALUES (?, 'admin', 'good', ?)
```

新增断言：

- variant good/bad 统计非 0。
- precision = `good / (good + bad)`。

### 验收标准

- 真实迁移 schema 下 experiments metrics 正确返回 good/bad/precision。
- 测试 fixture 与生产 schema 一致。

## 4. P2: autotune 应用建议时必须保留 llm_first 字段

### 当前问题

`web_admin/services/autotune.py` 在应用 `raise_threshold` / `lower_threshold` / `add_exclude_keyword` 时重新构造 `WatchRule`，但没有复制：

- `matching_mode`
- `llm_prompt`
- `llm_must_match_keywords`

这会把 `llm_first` 规则静默降级成 keyword 规则，甚至因 prompt 丢失导致规则语义变化。

### 修复方案

优先使用 `dataclasses.replace()`，只修改目标字段。

```python
from dataclasses import replace

if action in ("raise_threshold", "lower_threshold"):
    new_rule = replace(rule, threshold=float(suggested_value))
elif action == "add_exclude_keyword":
    new_rule = replace(rule, exclude_keywords=tuple(str(k) for k in suggested_value))
```

如果不引入 `replace()`，则构造 `WatchRule` 时必须完整传递全部字段：

```python
matching_mode=rule.matching_mode,
llm_prompt=rule.llm_prompt,
llm_must_match_keywords=rule.llm_must_match_keywords,
```

### 测试方案

更新 `web_admin/tests/test_autotune.py`：

- 创建 `matching_mode="llm_first"` 且带 `llm_prompt` 的规则。
- 应用 threshold suggestion 后，断言新规则仍为 llm_first，prompt 和 must_match 配置不变。
- 应用 add_exclude_keyword suggestion 后做同样断言。

### 验收标准

- autotune 只修改 suggestion 指定字段。
- 所有规则身份、通知、匹配模式和 LLM 配置保持不变。

## 5. P2: autotune precision 不应把 skip 纳入主分母

### 当前问题

PRD 定义：

```text
precision = good / (good + bad)
```

当前实现将 `skip * WATCH_AUTOTUNE_SKIP_WEIGHT` 加入 precision 分母，导致 good/bad 精度高但 skip 较多的规则被误判为低精度。

### 修复方案

修改 `web_admin/services/autotune.py` 的 `_stats_for_rule()`：

```python
support = good + bad + skip
precision = good / (good + bad) if (good + bad) > 0 else 0.0
weak_negative = skip * skip_weight
```

`RuleStats` 增加字段：

```python
weak_negative: float = 0.0
```

后续排序或建议生成如果需要使用 skip，改用 `weak_negative`，不要混入主 precision：

- 提阈值建议：主要依据 `precision < min_precision`。
- 排序 tie-breaker：可用 `bad + weak_negative` 或 skip 数量辅助。
- 文案里单独展示 skip 信号，例如 `skip=12, weak_negative=3.0`。

同时检查 `_precision_at_threshold()`：当前把非 good 全算 bad：

```python
bad = sum(1 for s, l in zip(stats.scores, stats.labels) if s >= threshold and l != "good")
```

建议改为只统计 label == "bad"，skip 不参与 precision：

```python
bad = sum(1 for s, l in zip(stats.scores, stats.labels) if s >= threshold and l == "bad")
```

### 测试方案

更新 `web_admin/tests/test_autotune.py`：

- 构造 good=9、bad=1、skip=20，断言 precision 为 0.9。
- 验证 skip 不会单独触发低 precision 提阈值。
- 验证 skip 仍保存在 stats 中，可用于排序/说明。

### 验收标准

- 主 precision 完全等于 `good / (good + bad)`。
- skip 只作为弱负信号，不改变 precision 定义。

## 6. P2: `/auth/refresh` 必须尊重 refresh feature flag

### 当前问题

如果曾经启用 refresh token 后又设置 `WEB_ADMIN_REFRESH_ENABLED=false`，`/auth/refresh` 仍会接受旧 cookie 并签发 access token，不符合回滚到旧单 token 模式的要求。

### 修复方案

修改 `web_admin/routers/auth.py`，在读取和校验 cookie 前检查配置：

```python
@router.post("/refresh", response_model=RefreshResponse)
def refresh(request: Request, response: Response, refresh_token: Optional[str] = Cookie(None)):
    config = request.app.state.config
    if not getattr(config, "refresh_enabled", False):
        _clear_refresh_cookie(response, config.dev_mode)
        session_metrics.inc_refresh_attempts("disabled")
        raise HTTPException(status_code=404, detail="Refresh token disabled")
```

状态码建议：

- 如果希望隐藏端点能力：`404`。
- 如果 API 合同已有 refresh 端点但禁用能力：`401` 或 `403`。

推荐使用 `404` 或 `401`，并清理 cookie。需要与前端拦截器行为对齐：禁用时应回到登录或旧 access-token 过期处理流程，不能循环刷新。

### 测试方案

更新 `web_admin/tests/test_auth_refresh.py`：

- refresh_enabled=false 且请求带有效 refresh cookie，返回非 200。
- 响应包含清理 refresh cookie 的 `Set-Cookie`。
- 不创建新 session、不轮换 refresh token、不签发新 access token。
- refresh_enabled=true 的现有刷新测试保持通过。

### 验收标准

- feature flag 关闭时 refresh 端点不会签发 access token。
- 旧 refresh cookie 被清理，系统退化到单 token 模式。

## 7. P2: 中文标题推荐必须生成字符级 n-gram

### 当前问题

`rule_recommender._extract_ngrams()` 使用正则把连续中文标题当成单个 token。默认 `WATCH_RECOMMENDATION_NGRAM_MIN=2` 时，标题 `"抽奖送会员"` 只有一个 token，无法生成 2-gram/3-gram 推荐候选。

### 修复方案

在不引入分词依赖的前提下，对无空格 CJK token 生成字符级 n-gram，同时保留英文/空格文本的 token n-gram。

修改 `web_admin/services/rule_recommender.py`：

```python
_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]")

@staticmethod
def _extract_ngrams(text: str, nmin: int, nmax: int) -> Counter:
    tokens = re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff\u3040-\u30ff]+", text.lower())
    counter: Counter = Counter()

    for token in tokens:
        if _CJK_RE.search(token) and len(token) >= nmin:
            max_n = min(nmax, len(token))
            for n in range(nmin, max_n + 1):
                for i in range(len(token) - n + 1):
                    counter[token[i : i + n]] += 1

    for n in range(nmin, nmax + 1):
        for i in range(len(tokens) - n + 1):
            gram = " ".join(tokens[i : i + n])
            counter[gram] += 1

    return counter
```

注意事项：

- 英文标题继续产生 token n-gram，例如 `"openai api discount"` -> `"openai api"`。
- 中文标题产生字符 n-gram，例如 `"抽奖送会员"` -> `"抽奖"`、`"奖送"`、`"送会"`、`"会员"`、`"抽奖送"` 等。
- 混合标题可以同时产生 `"openai 抽奖"` 这类跨 token n-gram 和中文内部字符 n-gram。

### 测试方案

更新 `web_admin/tests/test_rule_recommender.py`：

- `_extract_ngrams("抽奖送会员", 2, 3)` 包含 `"抽奖"`、`"会员"`、`"抽奖送"`。
- 多条中文 good feedback 能形成推荐候选。
- 英文 token n-gram 行为保持不变。

### 验收标准

- 连续中文 good 标题能够进入推荐候选。
- 不引入额外运行时依赖。

## 建议实施顺序

1. 修复 `semantic.py` fail-closed 解析语义，并补齐 llm_first 回归测试。
2. 修复 `experiments.py` 的 `label` 列和测试 fixture，先保证 metrics 可信。
3. 重构 `ticks.py` 实验分流位置，补充 exposure/hit variant 端到端测试。
4. 修复 `autotune.py` 的 precision 定义和 `WatchRule` 字段保留。
5. 修复 `auth.py` refresh feature flag 回滚行为。
6. 修复 `rule_recommender.py` 中文 n-gram。

## 建议验证命令

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_llm_first.py
pytest watch_runtime/tests/test_ticks_experiments.py
pytest web_admin/tests/test_experiments.py web_admin/tests/test_autotune.py
pytest web_admin/tests/test_auth_refresh.py web_admin/tests/test_rule_recommender.py
```

如时间允许，再运行：

```bash
pytest content_watch/tests watch_runtime/tests web_admin/tests
```

## 完成定义

- 所有上述定向测试通过。
- A/B 实验在评分前分流，exposure 覆盖命中和未命中候选。
- llm_first fail-closed 下不再批准任何解析失败结果。
- experiments/autotune/recommender 在真实 schema 和中文标题场景下结果正确。
- refresh feature flag 关闭后不会再通过旧 cookie 签发新 token。
