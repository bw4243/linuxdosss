# Watch Keyword Scoring Accuracy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Slice 1 from the scoring accuracy design: fix correctness issues, make Web Admin runtime settings honest, and add the sampled data needed to measure precision and a recall proxy.

**Architecture:** Keep the existing scanner -> pipeline -> semantic judge -> store flow, but add a shared rule/source scoping helper so all stages agree. Add small eval-observation models plus WatchStore persistence and minimal Web API hooks; defer dashboards and deeper scoring changes to later slices.

**Tech Stack:** Python 3, SQLite migrations, FastAPI, pytest, React/Vitest for the existing Web Admin frontend tests.

---

## File Structure

- Create `content_watch/source_scope.py`: shared helpers for rule/source applicability.
- Create `content_watch/eval_models.py`: dataclasses and validation for sampled evaluation observations and observation feedback.
- Create `content_watch/eval_sampling.py`: pure helpers that convert fetched/candidate/hit state into bounded eval observations.
- Create `ai_comment_core/migrations/022_add_watch_eval_observations.sql`: SQLite schema for sampled observations and observation feedback.
- Create `ai_comment_core/migrations/022_add_watch_eval_observations_rollback.sql`: rollback for the new eval schema.
- Modify `content_watch/rules.py`: prevent zero-score positive matches when threshold is `0`.
- Modify `content_watch/scanner.py`: use shared source scoping.
- Modify `content_watch/pipeline.py`: re-scope rules per candidate before second-pass scoring.
- Modify `watch_runtime/ticks.py`: apply source scoping in experiment and llm-first paths, record eval observations during scan.
- Modify `content_watch/semantic.py`: allow semantic judge hot reload to clear cache and budget checker.
- Modify `watch_runtime/builder.py`: wire semantic judge cache, budget checker, prompt settings, and marginal settings into runtime.
- Modify `watch_runtime/assembly.py`: preserve the same semantic judge settings on hot update and rebuild.
- Modify `ai_comment_core/config.py`: parse new watch LLM/eval env defaults used outside Web Admin.
- Modify `ai_comment_core/settings.py`: add typed watch settings for LLM cache, budget, marginal band, prompts, and eval sample limit.
- Modify `web_admin/services/runtime_settings.py`: map Web Admin settings into the new watch settings fields.
- Modify `web_admin/services/settings.py`: add `WATCH_EVAL_SAMPLE_LIMIT`.
- Modify `web_admin/routers/watch.py`: reject accidental match-all rules and add eval observation feedback endpoints.
- Modify `web_admin/frontend/src/pages/RuleEditorPage.tsx`: align default `threshold` with backend defaults.
- Test files:
  - `content_watch/tests/test_source_scope.py`
  - `content_watch/tests/test_rules.py`
  - `content_watch/tests/test_scanner.py`
  - `content_watch/tests/test_pipeline.py`
  - `content_watch/tests/test_store.py`
  - `content_watch/tests/test_eval_sampling.py`
  - `content_watch/tests/test_hot_reload.py`
  - `content_watch/tests/test_push.py`
  - `watch_runtime/tests/test_ticks.py`
  - `watch_runtime/tests/test_assembly.py`
  - `watch_runtime/tests/test_ticks_experiments.py`
  - `watch_runtime/tests/test_ticks_experiments_db.py`
  - `web_admin/tests/test_watch_api.py`
  - `web_admin/tests/test_settings_api.py`
  - `web_admin/frontend/src/pages/__tests__/RuleEditorPage.test.tsx`

## Task 1: Shared Source Scoping Helper

**Files:**
- Create: `content_watch/source_scope.py`
- Create: `content_watch/tests/test_source_scope.py`
- Modify: `content_watch/scanner.py`

- [ ] **Step 1: Write source scope tests**

Create `content_watch/tests/test_source_scope.py`:

```python
from __future__ import annotations

from ai_comment_core.monitor_source_parser import MonitorSource
from content_watch.models import WatchRule
from content_watch.source_scope import filter_rules_for_source, rule_applies_to_source


LATEST = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
TAG_AI = MonitorSource(key="tag:ai", type="tag", value="ai", interval_minutes=10)


def test_rule_applies_to_matching_source_object() -> None:
    rule = WatchRule(name="r", enabled=True, source_expr="latest,tag:ai")

    assert rule_applies_to_source(rule, LATEST) is True
    assert rule_applies_to_source(rule, TAG_AI) is True


def test_rule_applies_to_matching_source_key_string() -> None:
    rule = WatchRule(name="r", enabled=True, source_expr="tag:ai")

    assert rule_applies_to_source(rule, "tag:ai") is True
    assert rule_applies_to_source(rule, "latest") is False


def test_invalid_source_expr_is_not_applicable() -> None:
    rule = WatchRule(name="r", enabled=True, source_expr="bad:")

    assert rule_applies_to_source(rule, "latest") is False


def test_filter_rules_for_source_preserves_order() -> None:
    latest = WatchRule(name="latest-rule", enabled=True, source_expr="latest")
    tag = WatchRule(name="tag-rule", enabled=True, source_expr="tag:ai")
    both = WatchRule(name="both-rule", enabled=True, source_expr="latest,tag:ai")

    filtered = filter_rules_for_source([latest, tag, both], "latest")

    assert [rule.name for rule in filtered] == ["latest-rule", "both-rule"]
```

- [ ] **Step 2: Run source scope tests and verify failure**

Run: `pytest content_watch/tests/test_source_scope.py -q`

Expected: FAIL with `ModuleNotFoundError: No module named 'content_watch.source_scope'`.

- [ ] **Step 3: Implement the shared helper**

Create `content_watch/source_scope.py`:

```python
"""Shared source scoping helpers for watch rules."""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from ai_comment_core.monitor_source_parser import parse_sources

from content_watch.models import WatchRule


def source_key(value: Any) -> str:
    """Return the source key for a MonitorSource-like object or string."""
    if isinstance(value, str):
        return value.strip()
    return str(getattr(value, "key", "") or "").strip()


def rule_applies_to_source(rule: WatchRule, source: Any) -> bool:
    """Return True when ``rule.source_expr`` includes ``source``."""
    key = source_key(source)
    if not key:
        return False
    try:
        allowed_sources = parse_sources(rule.source_expr)
    except Exception:
        return False
    return any(source_key(candidate) == key for candidate in allowed_sources)


def filter_rules_for_source(
    rules: Sequence[WatchRule] | Iterable[WatchRule],
    source: Any,
) -> list[WatchRule]:
    """Return rules whose source expression includes ``source``."""
    return [rule for rule in rules if rule_applies_to_source(rule, source)]


__all__ = ["filter_rules_for_source", "rule_applies_to_source", "source_key"]
```

- [ ] **Step 4: Use helper in scanner**

Modify `content_watch/scanner.py`:

```python
from content_watch.rules import ItemScore, score_item
from content_watch.source_scope import filter_rules_for_source, rule_applies_to_source
```

Replace active rule construction in `Scanner.scan`:

```python
active_rules = [
    rule
    for rule in filter_rules_for_source(rules, source)
    if rule.enabled
]
```

Replace `_rule_applies_to_source` with a compatibility delegate:

```python
@staticmethod
def _rule_applies_to_source(rule: WatchRule, source: MonitorSource) -> bool:
    return rule_applies_to_source(rule, source)
```

- [ ] **Step 5: Run source scope and scanner tests**

Run: `pytest content_watch/tests/test_source_scope.py content_watch/tests/test_scanner.py -q`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add content_watch/source_scope.py content_watch/scanner.py content_watch/tests/test_source_scope.py content_watch/tests/test_scanner.py
git commit -m "fix(watch): share rule source scoping"
```

## Task 2: Apply Source Scoping in Pipeline, Experiments, and LLM-First

**Files:**
- Modify: `content_watch/pipeline.py`
- Modify: `content_watch/tests/test_pipeline.py`
- Modify: `watch_runtime/ticks.py`
- Modify: `watch_runtime/tests/test_ticks.py`

- [ ] **Step 1: Add a failing pipeline source-scope test**

Append to `content_watch/tests/test_pipeline.py`:

```python
def test_pipeline_does_not_match_rules_from_other_sources(weights) -> None:
    items = [_item(900, "VPS deal")]
    contents = {
        900: _content(
            900,
            body="RCE details are present but this topic came from latest",
        )
    }
    collector = _FakeCollector(items, contents=contents)
    dispatcher = CollectorDispatcher(collector)
    latest_rule = WatchRule(
        name="vps",
        enabled=True,
        source_expr="latest",
        include_keywords=("VPS",),
        threshold=0.5,
    )
    tag_only_rule = WatchRule(
        name="security-tag",
        enabled=True,
        source_expr="tag:security",
        include_keywords=("RCE",),
        threshold=0.5,
    )

    scanner = Scanner(dispatcher, weights)
    scan = _run(scanner.scan(SOURCE, [latest_rule, tag_only_rule], now=NOW))
    pipeline = EnrichmentPipeline(dispatcher, weights)
    result = _run(pipeline.enrich(scan.candidates, [latest_rule, tag_only_rule]))

    assert len(result.hits) == 1
    assert result.hits[0].item.matched_rules == ("vps",)
```

- [ ] **Step 2: Run the new pipeline test and verify failure**

Run: `pytest content_watch/tests/test_pipeline.py::test_pipeline_does_not_match_rules_from_other_sources -q`

Expected: FAIL because `security-tag` appears in `matched_rules`.

- [ ] **Step 3: Scope rules per candidate in the enrichment pipeline**

Modify `content_watch/pipeline.py` imports:

```python
from content_watch.rules import ItemScore, score_item
from content_watch.source_scope import filter_rules_for_source
```

Modify the scoring block inside `EnrichmentPipeline.enrich`:

```python
active_rules = [rule for rule in rules if rule.enabled]

for candidate in candidates:
    topic_id = candidate.item.topic_id
    candidate_rules = filter_rules_for_source(active_rules, candidate.item.source_key)
    if not candidate_rules:
        skipped += 1
        continue
    try:
        content = await self._fetch_topic_content(candidate, collector)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Pipeline: topic %s fetch failed (%s); skipping",
            topic_id,
            exc,
        )
        failed.append(topic_id)
        continue

    content = self._cap_replies(content)
    verdict = score_item(
        candidate_rules, candidate.item, self._weights, content=content
    )
```

- [ ] **Step 4: Scope experiment variant scoring**

Modify `watch_runtime/ticks.py` inside `_build_experiment_plan`:

```python
from content_watch.rules import score_item
from content_watch.scanner import ScanCandidate
from content_watch.source_scope import rule_applies_to_source
```

Before parsing variants for an experiment, add:

```python
if not rule_applies_to_source(rule, source):
    continue
```

After `variant_rule = variant_a_rule if variant == "a" else variant_b_rule`, add:

```python
if not rule_applies_to_source(variant_rule, item_source_key):
    continue
```

- [ ] **Step 5: Scope LLM-first candidates**

Modify `_process_llm_first_rules` in `watch_runtime/ticks.py`:

```python
from content_watch.source_scope import rule_applies_to_source
```

At the start of the `for candidate in candidates:` loop, add:

```python
item = candidate.item
if not rule_applies_to_source(rule, item.source_key):
    continue
```

Keep the existing `llm_must_match_keywords` branch after this source check.

- [ ] **Step 6: Run pipeline and tick tests**

Run: `pytest content_watch/tests/test_pipeline.py watch_runtime/tests/test_ticks.py -q`

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add content_watch/pipeline.py content_watch/tests/test_pipeline.py watch_runtime/ticks.py watch_runtime/tests/test_ticks.py
git commit -m "fix(watch): enforce source scope after enrichment"
```

## Task 3: Align Rule Defaults and Prevent Match-All Rules

**Files:**
- Modify: `content_watch/rules.py`
- Modify: `content_watch/tests/test_rules.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `web_admin/frontend/src/pages/RuleEditorPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/RuleEditorPage.test.tsx`

- [ ] **Step 1: Add rule-engine regression for zero-threshold empty rules**

Append to `content_watch/tests/test_rules.py` inside `TestKeywordMatching`:

```python
def test_zero_threshold_empty_rule_does_not_match(self, weights) -> None:
    rule = WatchRule(
        name="empty-zero",
        enabled=True,
        source_expr="latest",
        threshold=0.0,
    )

    verdict = evaluate_rule(rule, _item(title="anything"), weights)

    assert verdict.score == 0.0
    assert verdict.signal_score == 0.0
    assert verdict.matched is False
```

- [ ] **Step 2: Run the rule-engine regression and verify failure**

Run: `pytest content_watch/tests/test_rules.py::TestKeywordMatching::test_zero_threshold_empty_rule_does_not_match -q`

Expected: FAIL because a zero score currently satisfies a zero threshold.

- [ ] **Step 3: Fix zero-score matching**

Modify `content_watch/rules.py` in `evaluate_rule`:

```python
raw_reasons = _gather_positive_reasons(rule, item, content, weights)
deduped = _dedup_reasons(raw_reasons)
score = sum(reason.contribution for reason in deduped)
effective_threshold = max(rule.threshold, _rule_threshold_floor(rule, weights))
has_positive_signal = bool(deduped) and score > 0
return RuleScore(
    rule_name=rule.name,
    score=score,
    matched=has_positive_signal and score >= effective_threshold,
    blocked=False,
    reasons=tuple(deduped),
    signal_score=score if has_positive_signal else 0.0,
)
```

- [ ] **Step 4: Add backend validation test for empty keyword rules**

Append to `web_admin/tests/test_watch_api.py` near existing rule validation tests:

```python
def test_create_keyword_rule_requires_matcher(client, operator_token):
    body = {
        "name": "empty-keyword",
        "enabled": True,
        "source_expr": "latest",
        "matching_mode": "keyword",
        "include_keywords": [],
        "exclude_keywords": [],
        "regex_patterns": [],
        "author_blacklist": [],
        "threshold": 1.0,
    }

    resp = client.post("/watch/rules", json=body, headers=_auth(operator_token))

    assert resp.status_code == 422
    assert "keyword rule must define at least one matcher" in resp.json()["detail"]
```

- [ ] **Step 5: Run backend validation test and verify failure**

Run: `pytest web_admin/tests/test_watch_api.py -k "requires_matcher" -q`

Expected: FAIL because empty keyword rules are currently accepted by the API.

- [ ] **Step 6: Implement backend rule validation**

Modify `_validate_rule_data` in `web_admin/routers/watch.py` after building coerced tuples and before `WatchRule(...)` construction:

```python
include_keywords = _coerce_strings(data.get("include_keywords"), "include_keywords")
exclude_keywords = _coerce_strings(data.get("exclude_keywords"), "exclude_keywords")
regex_patterns = _coerce_strings(data.get("regex_patterns"), "regex_patterns")
author_blacklist = _coerce_strings(data.get("author_blacklist"), "author_blacklist")
matching_mode = data.get("matching_mode", "keyword") or "keyword"
if (
    matching_mode == "keyword"
    and not include_keywords
    and not exclude_keywords
    and not regex_patterns
    and not author_blacklist
):
    raise HTTPException(
        status_code=422,
        detail="keyword rule must define at least one matcher",
    )
```

Then pass the local tuple variables into `WatchRule(...)`:

```python
include_keywords=include_keywords,
exclude_keywords=exclude_keywords,
regex_patterns=regex_patterns,
author_blacklist=author_blacklist,
matching_mode=matching_mode,
```

- [ ] **Step 7: Align frontend default threshold**

Modify `web_admin/frontend/src/pages/RuleEditorPage.tsx`:

```typescript
const emptyForm: FormState = {
  name: '',
  enabled: true,
  matching_mode: 'keyword',
  include_keywords: [],
  exclude_keywords: [],
  regex_patterns: [],
  author_blacklist: [],
  threshold: 1,
  description: '',
  source_expr: 'latest',
  weight: 1,
  llm_prompt: '',
  llm_must_match_keywords: false,
};
```

Bind the threshold label to its number input in the same file:

```typescript
<label className="form-label" htmlFor="rule-threshold">阈值 (threshold)</label>
<input
  id="rule-threshold"
  type="number"
  className={`form-input ${errors.threshold ? 'form-input--error' : ''}`}
  value={form.threshold}
  onChange={(e) => setField('threshold', Number(e.target.value))}
  min={0}
  disabled={!canEdit}
/>
```

- [ ] **Step 8: Add frontend default test**

Append to `web_admin/frontend/src/pages/__tests__/RuleEditorPage.test.tsx`:

```typescript
it('defaults new keyword rules to threshold 1', async () => {
  renderNewRule();

  const threshold = await screen.findByLabelText(/阈值/i);

  expect(threshold).toHaveValue(1);
});
```

- [ ] **Step 9: Run rule, API, and frontend tests**

Run: `pytest content_watch/tests/test_rules.py web_admin/tests/test_watch_api.py -q`

Expected: PASS.

Run: `npm test -- src/pages/__tests__/RuleEditorPage.test.tsx` from `web_admin/frontend`.

Expected: PASS.

- [ ] **Step 10: Commit**

```bash
git add content_watch/rules.py content_watch/tests/test_rules.py web_admin/routers/watch.py web_admin/tests/test_watch_api.py web_admin/frontend/src/pages/RuleEditorPage.tsx web_admin/frontend/src/pages/__tests__/RuleEditorPage.test.tsx
git commit -m "fix(watch): prevent accidental match all rules"
```

## Task 4: Wire LLM Runtime Settings Through Startup and Hot Reload

**Files:**
- Modify: `ai_comment_core/config.py`
- Modify: `ai_comment_core/settings.py`
- Modify: `web_admin/services/settings.py`
- Modify: `web_admin/services/runtime_settings.py`
- Modify: `content_watch/semantic.py`
- Modify: `watch_runtime/builder.py`
- Modify: `watch_runtime/assembly.py`
- Modify: `watch_runtime/tests/test_assembly.py`
- Modify: `web_admin/tests/test_settings_api.py`
- Modify: `content_watch/tests/test_hot_reload.py`
- Modify: `content_watch/tests/test_push.py`
- Modify: `watch_runtime/tests/test_ticks.py`
- Modify: `watch_runtime/tests/test_ticks_experiments.py`
- Modify: `watch_runtime/tests/test_ticks_experiments_db.py`

- [ ] **Step 1: Add settings fields to `WatchSettings` tests**

Append to `web_admin/tests/test_settings_api.py`:

```python
def test_runtime_settings_include_llm_accuracy_knobs(tmp_path):
    svc = _make_service(tmp_path)
    svc.set("WATCH_LLM_CACHE_TTL_HOURS", 6.5)
    svc.set("WATCH_LLM_DAILY_TOKEN_BUDGET", 1234)
    svc.set("WATCH_LLM_MARGINAL_ONLY", True)
    svc.set("WATCH_LLM_MARGINAL_BAND", 1.25)
    svc.set("WATCH_JUDGE_SYSTEM_PROMPT", "system prompt")
    svc.set("WATCH_JUDGE_USER_PROMPT_TEMPLATE", "user {count} {items_text}")
    svc.set("WATCH_EVAL_SAMPLE_LIMIT", 7)

    from web_admin.services.runtime_settings import build_runtime_settings

    settings = build_runtime_settings(svc)

    assert settings.watch.llm_cache_ttl_hours == 6.5
    assert settings.watch.llm_daily_token_budget == 1234
    assert settings.watch.llm_marginal_only is True
    assert settings.watch.llm_marginal_band == 1.25
    assert settings.watch.judge_system_prompt == "system prompt"
    assert settings.watch.judge_user_prompt_template == "user {count} {items_text}"
    assert settings.watch.eval_sample_limit == 7
```

- [ ] **Step 2: Run settings test and verify failure**

Run: `pytest web_admin/tests/test_settings_api.py::test_runtime_settings_include_llm_accuracy_knobs -q`

Expected: FAIL because `WatchSettings` does not yet expose these fields.

- [ ] **Step 3: Extend core config and settings**

Modify `ai_comment_core/settings.py` `WatchSettings`:

```python
llm_batch_size: int
llm_cache_ttl_hours: float
llm_daily_token_budget: int
llm_marginal_only: bool
llm_marginal_band: float
judge_system_prompt: str
judge_user_prompt_template: str
eval_sample_limit: int
```

Modify `ai_comment_core/config.py` `Config` dataclass watch fields:

```python
watch_llm_batch_size: int
watch_llm_cache_ttl_hours: float
watch_llm_daily_token_budget: int
watch_llm_marginal_only: bool
watch_llm_marginal_band: float
watch_judge_system_prompt: str
watch_judge_user_prompt_template: str
watch_eval_sample_limit: int
```

In `Config.from_env`, after `watch_llm_batch_size`, parse:

```python
watch_llm_cache_ttl_hours = _validate_float_range(
    _env("WATCH_LLM_CACHE_TTL_HOURS", "24.0"),
    "WATCH_LLM_CACHE_TTL_HOURS",
    0.0,
    24.0 * 30,
)
watch_llm_daily_token_budget = _validate_positive_int(
    _env("WATCH_LLM_DAILY_TOKEN_BUDGET", "0"),
    "WATCH_LLM_DAILY_TOKEN_BUDGET",
    min_val=0,
)
watch_llm_marginal_only_val = _env("WATCH_LLM_MARGINAL_ONLY", "false").lower()
if watch_llm_marginal_only_val not in {"1", "true", "yes", "0", "false", "no"}:
    errors.append(
        f"WATCH_LLM_MARGINAL_ONLY must be true/false/yes/no/1/0, got: {watch_llm_marginal_only_val}"
    )
watch_llm_marginal_only = watch_llm_marginal_only_val in {"1", "true", "yes"}
watch_llm_marginal_band = _validate_float_range(
    _env("WATCH_LLM_MARGINAL_BAND", "2.0"),
    "WATCH_LLM_MARGINAL_BAND",
    0.0,
    1000.0,
)
watch_judge_system_prompt = _env(
    "WATCH_JUDGE_SYSTEM_PROMPT",
    "你是论坛帖子相关性审查器，只返回 JSON 数组。",
) or "你是论坛帖子相关性审查器，只返回 JSON 数组。"
watch_judge_user_prompt_template = _env("WATCH_JUDGE_USER_PROMPT_TEMPLATE", "") or ""
watch_eval_sample_limit = _validate_positive_int(
    _env("WATCH_EVAL_SAMPLE_LIMIT", "20"),
    "WATCH_EVAL_SAMPLE_LIMIT",
    min_val=0,
)
```

Pass those values into the `Config(...)` constructor and into `WatchSettings(...)` in `ai_comment_core/settings.py`.

Update every test helper that directly constructs `WatchSettings` by adding these keyword arguments:

```python
llm_cache_ttl_hours=24.0,
llm_daily_token_budget=0,
llm_marginal_only=False,
llm_marginal_band=2.0,
judge_system_prompt="你是论坛帖子相关性审查器，只返回 JSON 数组。",
judge_user_prompt_template="",
eval_sample_limit=20,
```

Apply that block to:

```text
content_watch/tests/test_hot_reload.py::_settings
content_watch/tests/test_push.py::_make_settings
watch_runtime/tests/test_assembly.py::_watch_settings
watch_runtime/tests/test_ticks.py::_settings
watch_runtime/tests/test_ticks_experiments.py::_settings
watch_runtime/tests/test_ticks_experiments_db.py::_settings
```

- [ ] **Step 4: Extend Web Admin settings mapping**

Add to `web_admin/services/settings.py` registry:

```python
SettingDescriptor("WATCH_EVAL_SAMPLE_LIMIT", "int",
                  "WATCH_EVAL_SAMPLE_LIMIT", 20,
                  "Max unmatched fetched items sampled per source scan for evaluation."),
```

Modify `web_admin/services/runtime_settings.py` `watch = replace(...)`:

```python
llm_cache_ttl_hours=float(service.get("WATCH_LLM_CACHE_TTL_HOURS")),
llm_daily_token_budget=int(service.get("WATCH_LLM_DAILY_TOKEN_BUDGET")),
llm_marginal_only=bool(service.get("WATCH_LLM_MARGINAL_ONLY")),
llm_marginal_band=float(service.get("WATCH_LLM_MARGINAL_BAND")),
judge_system_prompt=_str(service.get("WATCH_JUDGE_SYSTEM_PROMPT"), base.watch.judge_system_prompt),
judge_user_prompt_template=_str(
    service.get("WATCH_JUDGE_USER_PROMPT_TEMPLATE"),
    base.watch.judge_user_prompt_template,
),
eval_sample_limit=int(service.get("WATCH_EVAL_SAMPLE_LIMIT")),
```

Add these keys to `_RUNTIME_RELOAD_KEYS` in `web_admin/app.py`:

```python
"WATCH_LLM_CACHE_TTL_HOURS",
"WATCH_LLM_DAILY_TOKEN_BUDGET",
"WATCH_LLM_MARGINAL_ONLY",
"WATCH_LLM_MARGINAL_BAND",
"WATCH_EVAL_SAMPLE_LIMIT",
```

- [ ] **Step 5: Add semantic judge hot-update tests**

Append to `content_watch/tests/test_hot_reload.py`:

```python
def test_semantic_judge_reconfigure_can_clear_cache_and_budget_checker():
    first_service = object()
    checker = lambda: True
    cache = object()
    judge = ContentSemanticJudge(  # type: ignore[arg-type]
        first_service,
        relevance_threshold=0.3,
        max_replies=3,
        cache=cache,  # type: ignore[arg-type]
        budget_checker=checker,
    )

    judge.reconfigure(cache=None, budget_checker=None)

    assert judge._cache is None
    assert judge._budget_checker is None
```

Append to `watch_runtime/tests/test_assembly.py`:

```python
def test_runtime_update_applies_semantic_accuracy_settings(monkeypatch):
    from types import SimpleNamespace
    from watch_runtime.assembly import WatchRuntimeAssembly, WatchRuntimeConfig

    class FakeJudge:
        def __init__(self):
            self.calls = []

        def reconfigure(self, **kwargs):
            self.calls.append(kwargs)

    fake_judge = FakeJudge()
    runtime = {
        "scanner": SimpleNamespace(update_settings=lambda _settings: None),
        "pipeline": SimpleNamespace(update_settings=lambda _settings: None),
        "dedup": SimpleNamespace(update_settings=lambda _settings: None),
        "push_strategy": SimpleNamespace(
            update_settings=lambda _settings: None,
            update_notifier=lambda _notifier: None,
        ),
        "notifier": SimpleNamespace(update_channels=lambda _channels: None),
        "semantic_judge": fake_judge,
    }
    settings = SimpleNamespace(
        watch=SimpleNamespace(
            max_replies_per_topic=4,
            llm_cache_ttl_hours=12.0,
            llm_daily_token_budget=100,
            llm_marginal_only=True,
            llm_marginal_band=1.5,
            judge_system_prompt="system",
            judge_user_prompt_template="user {count} {items_text}",
        ),
        ai_reply=SimpleNamespace(relevance_threshold=0.8),
        publisher=SimpleNamespace(),
    )
    assembly = WatchRuntimeAssembly(
        WatchRuntimeConfig(db_path=":memory:", watch_profile_path=Path("profile.json"))
    )
    assembly._runtime = runtime

    monkeypatch.setattr(
        "watch_runtime.assembly.WatchRuntimeAssembly._build_notifier_channels",
        staticmethod(lambda _settings: []),
    )
    monkeypatch.setattr(
        "ai_comment_core.ai.factory.build_ai_service_from_settings",
        lambda _settings: object(),
    )

    assert assembly.update_runtime_settings(settings) is True
    assert runtime["marginal_only"] is True
    assert runtime["marginal_band"] == 1.5
    assert runtime["relevance_threshold"] == 0.8
    assert "cache" in fake_judge.calls[-1]
    assert "budget_checker" in fake_judge.calls[-1]
    assert fake_judge.calls[-1]["system_prompt"] == "system"
    assert fake_judge.calls[-1]["user_prompt_template"] == "user {count} {items_text}"
```

`Path` is already imported at the top of `watch_runtime/tests/test_assembly.py`; keep that import in place:

```python
from pathlib import Path
```

- [ ] **Step 6: Implement semantic judge wiring**

Modify `content_watch/semantic.py` so `reconfigure(cache=None, budget_checker=None)` clears old runtime objects:

```python
_UNSET = object()
```

Change the `ContentSemanticJudge.reconfigure` signature:

```python
cache: Optional[LLMCache] | object = _UNSET,
budget_checker: Optional[BudgetChecker] | object = _UNSET,
```

Replace the cache and budget assignment block:

```python
if cache is not _UNSET:
    self._cache = cache  # type: ignore[assignment]
if budget_checker is not _UNSET:
    self._budget_checker = budget_checker  # type: ignore[assignment]
```

In `watch_runtime/builder.py`, import cache and add helper functions:

```python
def _build_llm_cache(store: WatchStore, watch_settings: Any):
    ttl = float(getattr(watch_settings, "llm_cache_ttl_hours", 0.0) or 0.0)
    if ttl <= 0 or store.db_path == ":memory:":
        return None
    from content_watch.llm_cache import LLMCache

    return LLMCache(store.db_path, ttl_hours=ttl)
```

```python
def _build_budget_checker(store: WatchStore, watch_settings: Any):
    budget = int(getattr(watch_settings, "llm_daily_token_budget", 0) or 0)
    if budget <= 0 or store.db_path == ":memory:":
        return None

    def _checker() -> bool:
        import sqlite3
        from datetime import datetime, time, timezone

        start = datetime.combine(
            datetime.now(tz=timezone.utc).date(),
            time.min,
            tzinfo=timezone.utc,
        ).isoformat()
        conn = sqlite3.connect(store.db_path)
        try:
            row = conn.execute(
                "SELECT COALESCE(SUM(total_tokens), 0) FROM web_admin_llm_telemetry WHERE timestamp >= ?",
                (start,),
            ).fetchone()
        finally:
            conn.close()
        used = int(row[0] or 0) if row else 0
        return used >= budget

    return _checker
```

When constructing `ContentSemanticJudge`, pass:

```python
cache=_build_llm_cache(store, watch_settings),
budget_checker=_build_budget_checker(store, watch_settings),
system_prompt=getattr(watch_settings, "judge_system_prompt", "") or DEFAULT_SYSTEM_PROMPT,
user_prompt_template=getattr(watch_settings, "judge_user_prompt_template", "") or DEFAULT_USER_PROMPT_TEMPLATE,
```

Add runtime fields before returning the runtime dict:

```python
"marginal_only": bool(getattr(watch_settings, "llm_marginal_only", False)),
"marginal_band": float(getattr(watch_settings, "llm_marginal_band", 2.0)),
"relevance_threshold": float(getattr(settings.ai_reply, "relevance_threshold", 0.0) or 0.0),
```

In `watch_runtime/assembly.py`, update `_update_semantic_judge` to use settings from `settings.watch` instead of `self._config.judge_*`:

```python
from watch_runtime.builder import _build_budget_checker, _build_llm_cache

system_prompt = getattr(settings.watch, "judge_system_prompt", None) or DEFAULT_SYSTEM_PROMPT
user_prompt_template = (
    getattr(settings.watch, "judge_user_prompt_template", None)
    or DEFAULT_USER_PROMPT_TEMPLATE
)
store = self.store()
cache = _build_llm_cache(store, settings.watch)
budget_checker = _build_budget_checker(store, settings.watch)
runtime["marginal_only"] = bool(getattr(settings.watch, "llm_marginal_only", False))
runtime["marginal_band"] = float(getattr(settings.watch, "llm_marginal_band", 2.0))
runtime["relevance_threshold"] = threshold
```

Pass cache and budget checker on both existing-judge reconfigure and new judge construction:

```python
reconfigure(
    ai_service=ai_service,
    relevance_threshold=threshold,
    max_replies=getattr(settings.watch, "max_replies_per_topic", None),
    cache=cache,
    budget_checker=budget_checker,
    system_prompt=system_prompt,
    user_prompt_template=user_prompt_template,
)
```

```python
cache=cache,
budget_checker=budget_checker,
```

- [ ] **Step 7: Run settings and assembly tests**

Run: `pytest web_admin/tests/test_settings_api.py watch_runtime/tests/test_assembly.py content_watch/tests/test_hot_reload.py content_watch/tests/test_push.py watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py watch_runtime/tests/test_ticks_experiments_db.py -q`

Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add ai_comment_core/config.py ai_comment_core/settings.py web_admin/services/settings.py web_admin/services/runtime_settings.py web_admin/app.py content_watch/semantic.py watch_runtime/builder.py watch_runtime/assembly.py web_admin/tests/test_settings_api.py watch_runtime/tests/test_assembly.py content_watch/tests/test_hot_reload.py content_watch/tests/test_push.py watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py watch_runtime/tests/test_ticks_experiments_db.py
git commit -m "fix(watch): wire semantic judge runtime settings"
```

## Task 5: Add Evaluation Observation Schema and Store Methods

**Files:**
- Create: `content_watch/eval_models.py`
- Create: `ai_comment_core/migrations/022_add_watch_eval_observations.sql`
- Create: `ai_comment_core/migrations/022_add_watch_eval_observations_rollback.sql`
- Modify: `content_watch/store.py`
- Modify: `content_watch/tests/test_store.py`

- [ ] **Step 1: Add store tests for eval observations and feedback**

Append to `content_watch/tests/test_store.py`:

```python
class TestEvalObservations(unittest.TestCase):
    def setUp(self) -> None:
        self.store = WatchStore(":memory:")

    def tearDown(self) -> None:
        self.store.close()

    def test_record_and_list_eval_observations(self) -> None:
        from content_watch.eval_models import WatchEvalObservation

        obs = WatchEvalObservation(
            source_key="latest",
            topic_id=101,
            url="https://linux.do/t/x/101",
            title="VPS deal",
            stage="unmatched_sample",
            disposition="unmatched",
            matched_rules=(),
            reasons=(),
        )

        obs_id = self.store.record_eval_observation(obs)
        rows = self.store.list_eval_observations(stage="unmatched_sample", limit=10)

        self.assertEqual(rows[0]["id"], obs_id)
        self.assertEqual(rows[0]["source_key"], "latest")
        self.assertEqual(rows[0]["topic_id"], 101)
        self.assertEqual(rows[0]["matched_rules"], [])
        self.assertEqual(rows[0]["reasons"], [])

    def test_upsert_eval_feedback(self) -> None:
        from content_watch.eval_models import WatchEvalObservation

        obs_id = self.store.record_eval_observation(
            WatchEvalObservation(
                source_key="latest",
                topic_id=102,
                url="https://linux.do/t/x/102",
                title="Missed GPU giveaway",
                stage="unmatched_sample",
                disposition="unmatched",
            )
        )

        row = self.store.upsert_eval_feedback(
            observation_id=obs_id,
            user="alice",
            label="relevant",
            note="should have matched giveaway rule",
        )
        again = self.store.upsert_eval_feedback(
            observation_id=obs_id,
            user="alice",
            label="irrelevant",
            note="corrected label",
        )
        feedback = self.store.list_eval_feedback(obs_id)

        self.assertEqual(row["observation_id"], obs_id)
        self.assertEqual(again["label"], "irrelevant")
        self.assertEqual(len(feedback), 1)
        self.assertEqual(feedback[0]["note"], "corrected label")
```

- [ ] **Step 2: Run store tests and verify failure**

Run: `pytest content_watch/tests/test_store.py -k "EvalObservations" -q`

Expected: FAIL because eval models and store methods do not exist.

- [ ] **Step 3: Create eval model dataclasses**

Create `content_watch/eval_models.py`:

```python
"""Evaluation observation models for watch accuracy measurement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

EvalStage = Literal[
    "fetched",
    "first_pass_candidate",
    "unmatched_sample",
    "enriched_hit",
    "llm_rejected",
    "content_unavailable",
]
EvalDisposition = Literal[
    "unmatched",
    "candidate",
    "hit",
    "notified",
    "skipped",
    "suppressed",
]
EvalFeedbackLabel = Literal["relevant", "irrelevant"]

_VALID_STAGES = {
    "fetched",
    "first_pass_candidate",
    "unmatched_sample",
    "enriched_hit",
    "llm_rejected",
    "content_unavailable",
}
_VALID_DISPOSITIONS = {
    "unmatched",
    "candidate",
    "hit",
    "notified",
    "skipped",
    "suppressed",
}
_VALID_FEEDBACK = {"relevant", "irrelevant"}


@dataclass(frozen=True)
class WatchEvalObservation:
    source_key: str
    topic_id: int
    url: str
    title: str
    stage: EvalStage
    disposition: EvalDisposition
    rule_name: Optional[str] = None
    rule_hash: Optional[str] = None
    excerpt: str = ""
    content_preview: str = ""
    content_hash: Optional[str] = None
    first_pass_score: Optional[float] = None
    second_pass_score: Optional[float] = None
    matched_rules: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()
    semantic_status: Optional[str] = None
    semantic_confidence: Optional[float] = None
    semantic_reason: Optional[str] = None

    def __post_init__(self) -> None:
        if not str(self.source_key).strip():
            raise ValueError("WatchEvalObservation.source_key must be non-empty")
        if not isinstance(self.topic_id, int) or self.topic_id < 0:
            raise ValueError("WatchEvalObservation.topic_id must be a non-negative int")
        if not str(self.url).strip():
            raise ValueError("WatchEvalObservation.url must be non-empty")
        if not str(self.title).strip():
            raise ValueError("WatchEvalObservation.title must be non-empty")
        if self.stage not in _VALID_STAGES:
            raise ValueError(f"invalid eval stage: {self.stage!r}")
        if self.disposition not in _VALID_DISPOSITIONS:
            raise ValueError(f"invalid eval disposition: {self.disposition!r}")
        if not isinstance(self.matched_rules, tuple):
            raise ValueError("WatchEvalObservation.matched_rules must be a tuple")
        if not isinstance(self.reasons, tuple):
            raise ValueError("WatchEvalObservation.reasons must be a tuple")


def validate_feedback_label(label: str) -> EvalFeedbackLabel:
    value = str(label or "").strip().lower()
    if value not in _VALID_FEEDBACK:
        raise ValueError("label must be 'relevant' or 'irrelevant'")
    return value  # type: ignore[return-value]


__all__ = [
    "EvalDisposition",
    "EvalFeedbackLabel",
    "EvalStage",
    "WatchEvalObservation",
    "validate_feedback_label",
]
```

- [ ] **Step 4: Add migrations**

Create `ai_comment_core/migrations/022_add_watch_eval_observations.sql`:

```sql
-- Migration: 022_add_watch_eval_observations.sql
-- Description: Sampled watch observations and missed-item feedback for accuracy evaluation.

CREATE TABLE IF NOT EXISTS watch_eval_observations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  observation_key TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL,
  source_key TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  url TEXT NOT NULL,
  url_normalized TEXT NOT NULL,
  title TEXT NOT NULL,
  excerpt TEXT NOT NULL DEFAULT '',
  stage TEXT NOT NULL CHECK (stage IN (
    'fetched',
    'first_pass_candidate',
    'unmatched_sample',
    'enriched_hit',
    'llm_rejected',
    'content_unavailable'
  )),
  disposition TEXT NOT NULL CHECK (disposition IN (
    'unmatched',
    'candidate',
    'hit',
    'notified',
    'skipped',
    'suppressed'
  )),
  rule_name TEXT,
  rule_hash TEXT,
  content_preview TEXT NOT NULL DEFAULT '',
  content_hash TEXT,
  first_pass_score REAL,
  second_pass_score REAL,
  matched_rules TEXT NOT NULL DEFAULT '[]',
  reasons TEXT NOT NULL DEFAULT '[]',
  semantic_status TEXT,
  semantic_confidence REAL,
  semantic_reason TEXT
);

CREATE INDEX IF NOT EXISTS idx_watch_eval_observations_created
  ON watch_eval_observations(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_watch_eval_observations_source_stage
  ON watch_eval_observations(source_key, stage, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_watch_eval_observations_rule
  ON watch_eval_observations(rule_name, created_at DESC);

CREATE TABLE IF NOT EXISTS watch_eval_feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  observation_id INTEGER NOT NULL,
  user TEXT NOT NULL,
  label TEXT NOT NULL CHECK (label IN ('relevant', 'irrelevant')),
  note TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (observation_id, user),
  FOREIGN KEY (observation_id) REFERENCES watch_eval_observations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_watch_eval_feedback_observation
  ON watch_eval_feedback(observation_id);
```

Create `ai_comment_core/migrations/022_add_watch_eval_observations_rollback.sql`:

```sql
-- Rollback for 022_add_watch_eval_observations.sql.

DROP INDEX IF EXISTS idx_watch_eval_feedback_observation;
DROP TABLE IF EXISTS watch_eval_feedback;
DROP INDEX IF EXISTS idx_watch_eval_observations_rule;
DROP INDEX IF EXISTS idx_watch_eval_observations_source_stage;
DROP INDEX IF EXISTS idx_watch_eval_observations_created;
DROP TABLE IF EXISTS watch_eval_observations;
```

- [ ] **Step 5: Add in-memory schema**

Modify `content_watch/store.py` `_bootstrap_in_memory` DDL by appending the same `watch_eval_observations` and `watch_eval_feedback` table definitions from the migration before the closing triple quote.

- [ ] **Step 6: Implement WatchStore eval methods**

Modify `content_watch/store.py` imports:

```python
from content_watch.eval_models import WatchEvalObservation, validate_feedback_label
```

Add helper:

```python
def _observation_key(obs: WatchEvalObservation) -> str:
    rule_hash = obs.rule_hash or ""
    return f"{obs.source_key}::{obs.topic_id}::{normalize_url(obs.url)}::{obs.stage}::{rule_hash}"
```

Add methods to `WatchStore`:

```python
def record_eval_observation(self, observation: WatchEvalObservation) -> int:
    return self.bulk_record_eval_observations((observation,))[0]


def bulk_record_eval_observations(
    self, observations: Iterable[WatchEvalObservation]
) -> List[int]:
    ids: List[int] = []
    now = _iso(datetime.now(tz=timezone.utc))
    with self._txn() as conn:
        for obs in observations:
            url_norm = normalize_url(obs.url)
            key = _observation_key(obs)
            conn.execute(
                """
                INSERT INTO watch_eval_observations
                  (observation_key, created_at, source_key, topic_id, url,
                   url_normalized, title, excerpt, stage, disposition,
                   rule_name, rule_hash, content_preview, content_hash,
                   first_pass_score, second_pass_score, matched_rules, reasons,
                   semantic_status, semantic_confidence, semantic_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(observation_key) DO UPDATE SET
                    created_at=excluded.created_at,
                    title=excluded.title,
                    excerpt=excluded.excerpt,
                    disposition=excluded.disposition,
                    content_preview=excluded.content_preview,
                    content_hash=excluded.content_hash,
                    first_pass_score=excluded.first_pass_score,
                    second_pass_score=excluded.second_pass_score,
                    matched_rules=excluded.matched_rules,
                    reasons=excluded.reasons,
                    semantic_status=excluded.semantic_status,
                    semantic_confidence=excluded.semantic_confidence,
                    semantic_reason=excluded.semantic_reason
                """,
                (
                    key,
                    now,
                    obs.source_key,
                    obs.topic_id,
                    obs.url,
                    url_norm,
                    obs.title,
                    obs.excerpt,
                    obs.stage,
                    obs.disposition,
                    obs.rule_name,
                    obs.rule_hash,
                    obs.content_preview,
                    obs.content_hash,
                    obs.first_pass_score,
                    obs.second_pass_score,
                    _json_list(obs.matched_rules),
                    _json_list(obs.reasons),
                    obs.semantic_status,
                    obs.semantic_confidence,
                    obs.semantic_reason,
                ),
            )
            row = conn.execute(
                "SELECT id FROM watch_eval_observations WHERE observation_key = ?",
                (key,),
            ).fetchone()
            if row is None:
                raise WatchStoreError("failed to resolve eval observation id")
            ids.append(int(row[0]))
    return ids


def list_eval_observations(
    self,
    *,
    stage: Optional[str] = None,
    source_key: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    clauses: list[str] = []
    params: list = []
    if stage:
        clauses.append("stage = ?")
        params.append(stage)
    if source_key:
        clauses.append("source_key = ?")
        params.append(source_key)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    sql = (
        "SELECT * FROM watch_eval_observations"
        + where
        + " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    )
    params.extend([int(limit), int(offset)])
    with self._lock:
        rows = self._conn.execute(sql, tuple(params)).fetchall()
    return [self._row_to_eval_observation(row) for row in rows]


def upsert_eval_feedback(
    self,
    *,
    observation_id: int,
    user: str,
    label: str,
    note: Optional[str] = None,
) -> dict:
    clean_label = validate_feedback_label(label)
    clean_user = str(user or "").strip()
    if not clean_user:
        raise ValueError("user is required")
    now = _iso(datetime.now(tz=timezone.utc))
    with self._txn() as conn:
        existing = conn.execute(
            "SELECT id FROM watch_eval_observations WHERE id = ?",
            (int(observation_id),),
        ).fetchone()
        if existing is None:
            raise ValueError(f"Eval observation {observation_id} not found")
        conn.execute(
            """
            INSERT INTO watch_eval_feedback
              (observation_id, user, label, note, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(observation_id, user) DO UPDATE SET
                label=excluded.label,
                note=excluded.note,
                created_at=excluded.created_at
            """,
            (int(observation_id), clean_user, clean_label, note, now),
        )
    return self.list_eval_feedback(int(observation_id), user=clean_user)[0]


def list_eval_feedback(
    self, observation_id: int, *, user: Optional[str] = None
) -> list[dict]:
    sql = "SELECT * FROM watch_eval_feedback WHERE observation_id = ?"
    params: list = [int(observation_id)]
    if user:
        sql += " AND user = ?"
        params.append(user)
    sql += " ORDER BY created_at DESC"
    with self._lock:
        rows = self._conn.execute(sql, tuple(params)).fetchall()
    return [dict(row) for row in rows]


@staticmethod
def _row_to_eval_observation(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["matched_rules"] = list(_from_json_list(row["matched_rules"]))
    data["reasons"] = list(_from_json_list(row["reasons"]))
    return data
```

- [ ] **Step 7: Run store tests**

Run: `pytest content_watch/tests/test_store.py -k "EvalObservations" -q`

Expected: PASS.

- [ ] **Step 8: Run migration smoke tests**

Run: `pytest web_admin/tests/test_migration_015_016.py content_watch/tests/test_store_migration.py -q`

Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add content_watch/eval_models.py content_watch/store.py content_watch/tests/test_store.py ai_comment_core/migrations/022_add_watch_eval_observations.sql ai_comment_core/migrations/022_add_watch_eval_observations_rollback.sql
git commit -m "feat(watch): persist eval observations"
```

## Task 6: Record Bounded Eval Observations During Scan

**Files:**
- Create: `content_watch/eval_sampling.py`
- Create: `content_watch/tests/test_eval_sampling.py`
- Modify: `watch_runtime/ticks.py`
- Modify: `watch_runtime/tests/test_ticks.py`

- [ ] **Step 1: Add eval sampling tests**

Create `content_watch/tests/test_eval_sampling.py`:

```python
from __future__ import annotations

from datetime import datetime, timezone

from content_watch.eval_sampling import observations_for_fetched_items, observation_for_hit
from content_watch.models import WatchItem
from content_watch.rules import ItemScore, Reason
from content_watch.scanner import ScanCandidate


NOW = datetime(2026, 6, 7, tzinfo=timezone.utc)


def _item(topic_id: int, title: str) -> WatchItem:
    return WatchItem(
        topic_id=topic_id,
        source_key="latest",
        title=title,
        url=f"https://linux.do/t/x/{topic_id}",
        author="alice",
        created_at=NOW,
    )


def test_observations_for_fetched_items_samples_unmatched_only() -> None:
    items = [_item(1, "candidate"), _item(2, "missed"), _item(3, "also missed")]
    candidate = ScanCandidate(
        item=items[0],
        score_card=ItemScore(
            total_score=3.0,
            matched_rules=("r",),
            reasons=(),
            signal_score=3.0,
        ),
    )

    observations = observations_for_fetched_items(
        fetched=items,
        candidates=[candidate],
        limit=1,
    )

    assert len(observations) == 1
    assert observations[0].topic_id == 2
    assert observations[0].stage == "unmatched_sample"
    assert observations[0].disposition == "unmatched"


def test_observation_for_hit_carries_score_and_reasons() -> None:
    score = ItemScore(
        total_score=4.5,
        matched_rules=("r",),
        reasons=(
            Reason("r", "include_keyword", "title", "VPS", 3.0),
        ),
        signal_score=4.5,
    )

    observation = observation_for_hit(
        item=_item(10, "VPS deal"),
        score=score,
        reasons=("include_keyword[title]='VPS'",),
        rule_name="r",
        rule_hash="abc123",
        semantic_status="approved",
        semantic_confidence=0.9,
        semantic_reason="relevant",
        disposition="hit",
    )

    assert observation.topic_id == 10
    assert observation.stage == "enriched_hit"
    assert observation.rule_name == "r"
    assert observation.rule_hash == "abc123"
    assert observation.second_pass_score == 4.5
    assert observation.matched_rules == ("r",)
    assert observation.semantic_confidence == 0.9
```

- [ ] **Step 2: Run eval sampling tests and verify failure**

Run: `pytest content_watch/tests/test_eval_sampling.py -q`

Expected: FAIL because `content_watch.eval_sampling` does not exist.

- [ ] **Step 3: Implement eval sampling helpers**

Create `content_watch/eval_sampling.py`:

```python
"""Pure helpers for sampled watch accuracy observations."""

from __future__ import annotations

import hashlib
from typing import Sequence

from ai_comment_core.api_scraper import TopicContent

from content_watch.eval_models import WatchEvalObservation
from content_watch.models import WatchItem
from content_watch.rules import ItemScore
from content_watch.scanner import ScanCandidate


def _content_preview(content: TopicContent | None, limit: int = 500) -> tuple[str, str | None]:
    if content is None or not (content.content or "").strip():
        return "", None
    text = (content.content or "").strip()
    preview = text[:limit]
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return preview, digest


def observations_for_fetched_items(
    *,
    fetched: Sequence[WatchItem],
    candidates: Sequence[ScanCandidate],
    limit: int,
) -> tuple[WatchEvalObservation, ...]:
    if limit <= 0:
        return ()
    candidate_ids = {candidate.item.topic_id for candidate in candidates}
    observations: list[WatchEvalObservation] = []
    for item in fetched:
        if item.topic_id in candidate_ids:
            continue
        observations.append(
            WatchEvalObservation(
                source_key=item.source_key,
                topic_id=item.topic_id,
                url=item.url,
                title=item.title,
                excerpt=item.excerpt,
                stage="unmatched_sample",
                disposition="unmatched",
            )
        )
        if len(observations) >= limit:
            break
    return tuple(observations)


def observations_for_candidates(
    candidates: Sequence[ScanCandidate],
) -> tuple[WatchEvalObservation, ...]:
    observations: list[WatchEvalObservation] = []
    for candidate in candidates:
        item = candidate.item
        score = candidate.score_card
        observations.append(
            WatchEvalObservation(
                source_key=item.source_key,
                topic_id=item.topic_id,
                url=item.url,
                title=item.title,
                excerpt=item.excerpt,
                stage="first_pass_candidate",
                disposition="candidate",
                first_pass_score=score.signal_score,
                matched_rules=score.matched_rules,
                reasons=tuple(reason.matched_value for reason in score.reasons),
            )
        )
    return tuple(observations)


def observation_for_hit(
    *,
    item: WatchItem,
    score: ItemScore,
    reasons: Sequence[str],
    rule_name: str | None = None,
    rule_hash: str | None = None,
    content: TopicContent | None = None,
    semantic_status: str | None = None,
    semantic_confidence: float | None = None,
    semantic_reason: str | None = None,
    disposition: str = "hit",
) -> WatchEvalObservation:
    preview, digest = _content_preview(content)
    stage = "llm_rejected" if disposition == "skipped" and semantic_status == "rejected" else "enriched_hit"
    return WatchEvalObservation(
        source_key=item.source_key,
        topic_id=item.topic_id,
        url=item.url,
        title=item.title,
        excerpt=item.excerpt,
        stage=stage,
        disposition=disposition,  # type: ignore[arg-type]
        rule_name=rule_name,
        rule_hash=rule_hash,
        content_preview=preview,
        content_hash=digest,
        second_pass_score=score.total_score,
        matched_rules=score.matched_rules,
        reasons=tuple(reasons),
        semantic_status=semantic_status,
        semantic_confidence=semantic_confidence,
        semantic_reason=semantic_reason,
    )


__all__ = [
    "observation_for_hit",
    "observations_for_candidates",
    "observations_for_fetched_items",
]
```

- [ ] **Step 4: Add tick test for observation persistence**

Append to `watch_runtime/tests/test_ticks.py`:

```python
def test_scan_tick_records_unmatched_eval_sample():
    from dataclasses import replace

    item = WatchItem(
        topic_id=700,
        source_key="latest",
        title="No keyword here",
        url="https://linux.do/t/x/700",
        author="alice",
        created_at=datetime(2026, 6, 7, tzinfo=timezone.utc),
    )
    settings = replace(_settings(), eval_sample_limit=1)
    rule = WatchRule(
        name="vps",
        enabled=True,
        source_expr="latest",
        include_keywords=("VPS",),
        threshold=1.0,
    )
    store = _Store(rule)
    push_strategy = _PushStrategy()
    runtime = _runtime(item, settings, semantic_judge=None, push_strategy=push_strategy)

    class _ScannerNoCandidates:
        async def scan(self, source, rules):  # noqa: ARG002
            return SimpleNamespace(
                error=None,
                fetched=(item,),
                candidates=(),
                collector_kind="api",
            )

    runtime["scanner"] = _ScannerNoCandidates()
    store.list_rules = lambda *, enabled_only=False: [rule]  # type: ignore[assignment]

    asyncio.run(
        run_scan_tick(
            runtime=runtime,
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.eval_observations
    assert store.eval_observations[0].stage == "unmatched_sample"
    assert store.eval_observations[0].topic_id == 700
```

Modify `_Scanner.scan` in `watch_runtime/tests/test_ticks.py` so existing tests emit real `ScanCandidate` objects:

```python
async def scan(self, source, rules):  # noqa: ARG002
    from content_watch.scanner import ScanCandidate

    self.calls += 1
    return SimpleNamespace(
        error=None,
        fetched=(self.item,),
        candidates=(ScanCandidate(item=self.item, score_card=_score()),),
        collector_kind="api",
    )
```

Update the fake `_Store` in that test file by adding this line inside `__init__`:

```python
self.eval_observations = []
```

Add these methods to `_Store`:

```python
def record_eval_observation(self, observation):
    self.eval_observations.append(observation)
    return len(self.eval_observations)

def bulk_record_eval_observations(self, observations):
    batch = tuple(observations)
    start = len(self.eval_observations) + 1
    self.eval_observations.extend(batch)
    return list(range(start, start + len(batch)))
```

- [ ] **Step 5: Run tick observation test and verify failure**

Run: `pytest watch_runtime/tests/test_ticks.py -k "eval_sample" -q`

Expected: FAIL because `run_scan_tick` does not record eval observations.

- [ ] **Step 6: Record observations in scan tick**

Modify `watch_runtime/ticks.py` after a successful `scan_result` and before enrichment:

```python
from content_watch.eval_sampling import (
    observation_for_hit,
    observations_for_candidates,
    observations_for_fetched_items,
)
```

After fetched titles logging and before Phase A:

```python
try:
    sample_limit = int(getattr(runtime["watch_settings"], "eval_sample_limit", 0) or 0)
    store.bulk_record_eval_observations(
        [
            *observations_for_fetched_items(
                fetched=scan_result.fetched,
                candidates=scan_result.candidates,
                limit=sample_limit,
            ),
            *observations_for_candidates(scan_result.candidates),
        ]
    )
except Exception:  # noqa: BLE001
    logger.exception("watch scan: failed to record eval candidate observations")
```

Inside Phase D, inside the `for verdict in verdicts:` loop after `hit_id = store.record_hit(...)`, record a per-rule hit observation:

```python
try:
    semantic_status = _semantic_status(semantic_verdict) if semantic_verdict is not None else None
    store.record_eval_observation(
        observation_for_hit(
            item=enriched_hit.item,
            score=enriched_hit.second_pass,
            reasons=reasons,
            rule_name=verdict.rule.name,
            rule_hash=verdict.rule_hash,
            content=enriched_hit.content,
            semantic_status=semantic_status,
            semantic_confidence=(
                semantic_verdict.confidence if semantic_verdict is not None else None
            ),
            semantic_reason=(
                semantic_verdict.reason if semantic_verdict is not None else None
            ),
            disposition="hit" if semantic_approved else "skipped",
        )
    )
except Exception:  # noqa: BLE001
    logger.exception("watch scan: failed to record eval hit observation")
```

- [ ] **Step 7: Run eval sampling and tick tests**

Run: `pytest content_watch/tests/test_eval_sampling.py watch_runtime/tests/test_ticks.py -q`

Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add content_watch/eval_sampling.py content_watch/tests/test_eval_sampling.py watch_runtime/ticks.py watch_runtime/tests/test_ticks.py
git commit -m "feat(watch): sample eval observations during scans"
```

## Task 7: Add Web API Hooks for Eval Observation Feedback

**Files:**
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`

- [ ] **Step 1: Add API tests for eval observations**

Append to `web_admin/tests/test_watch_api.py`:

```python
def test_list_eval_observations_requires_viewer(client, viewer_token):
    store = client.app.state.watch_assembly.store()
    store.list_eval_observations.return_value = [
        {
            "id": 1,
            "created_at": "2026-06-07T00:00:00+00:00",
            "source_key": "latest",
            "topic_id": 301,
            "url": "https://linux.do/t/x/301",
            "title": "Possible missed item",
            "excerpt": "",
            "stage": "unmatched_sample",
            "disposition": "unmatched",
            "rule_name": None,
            "rule_hash": None,
            "first_pass_score": None,
            "second_pass_score": None,
            "matched_rules": [],
            "reasons": [],
            "semantic_status": None,
            "semantic_confidence": None,
            "semantic_reason": None,
        }
    ]

    resp = client.get("/watch/eval/observations", headers=_auth(viewer_token))

    assert resp.status_code == 200
    assert resp.json()["items"][0]["topic_id"] == 301
    store.list_eval_observations.assert_called_with(
        stage=None,
        source_key=None,
        limit=50,
        offset=0,
    )


def test_post_eval_feedback(client, admin_token):
    store = client.app.state.watch_assembly.store()
    store.upsert_eval_feedback.return_value = {
        "observation_id": 302,
        "user": "admin",
        "label": "relevant",
        "note": "missed by giveaway rule",
        "created_at": "2026-06-07T00:00:00+00:00",
    }

    resp = client.post(
        "/watch/eval/observations/302/feedback",
        json={"label": "relevant", "note": "missed by giveaway rule"},
        headers=_auth(admin_token),
    )

    assert resp.status_code == 200
    assert resp.json()["observation_id"] == 302
    assert resp.json()["label"] == "relevant"
    store.upsert_eval_feedback.assert_called_with(
        observation_id=302,
        user="admin",
        label="relevant",
        note="missed by giveaway rule",
    )
```

- [ ] **Step 2: Run API tests and verify failure**

Run: `pytest web_admin/tests/test_watch_api.py -k "eval_observations or eval_feedback" -q`

Expected: FAIL because the routes do not exist.

- [ ] **Step 3: Add schemas and routes**

Modify `web_admin/routers/watch.py` near hit detail schemas:

```python
class EvalObservationResponse(BaseModel):
    id: int
    created_at: str
    source_key: str
    topic_id: int
    url: str
    title: str
    excerpt: str = ""
    stage: str
    disposition: str
    rule_name: Optional[str] = None
    rule_hash: Optional[str] = None
    first_pass_score: Optional[float] = None
    second_pass_score: Optional[float] = None
    matched_rules: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    semantic_status: Optional[str] = None
    semantic_confidence: Optional[float] = None
    semantic_reason: Optional[str] = None


class PaginatedEvalObservationsResponse(BaseModel):
    items: list[EvalObservationResponse]
    offset: int
    limit: int


class EvalFeedbackRequest(BaseModel):
    label: str
    note: Optional[str] = None


class EvalFeedbackResponse(BaseModel):
    observation_id: int
    user: str
    label: str
    note: Optional[str] = None
    created_at: str
```

Add routes before `/{hit_id}` style routes:

```python
@router.get("/eval/observations", response_model=PaginatedEvalObservationsResponse)
def list_eval_observations(
    request: Request,
    stage: Optional[str] = None,
    source_key: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(_read_dep),
):
    assembly = _get_assembly(request)
    rows = assembly.store().list_eval_observations(
        stage=stage,
        source_key=source_key,
        limit=limit,
        offset=offset,
    )
    return PaginatedEvalObservationsResponse(
        items=[EvalObservationResponse(**row) for row in rows],
        offset=offset,
        limit=limit,
    )


@router.post(
    "/eval/observations/{observation_id}/feedback",
    response_model=EvalFeedbackResponse,
)
def post_eval_observation_feedback(
    observation_id: int,
    body: EvalFeedbackRequest,
    request: Request,
    user: User = Depends(_write_dep),
):
    assembly = _get_assembly(request)
    try:
        row = assembly.store().upsert_eval_feedback(
            observation_id=observation_id,
            user=user.username,
            label=body.label,
            note=body.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return EvalFeedbackResponse(**row)
```

- [ ] **Step 4: Run Web API tests**

Run: `pytest web_admin/tests/test_watch_api.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web_admin/routers/watch.py web_admin/tests/test_watch_api.py
git commit -m "feat(watch): expose eval observation feedback"
```

## Task 8: Final Verification

**Files:**
- Verify all modified files from Tasks 1-7.

- [ ] **Step 1: Run focused backend tests**

Run:

```bash
pytest \
  content_watch/tests/test_source_scope.py \
  content_watch/tests/test_rules.py \
  content_watch/tests/test_scanner.py \
  content_watch/tests/test_pipeline.py \
  content_watch/tests/test_store.py \
  content_watch/tests/test_eval_sampling.py \
  content_watch/tests/test_hot_reload.py \
  content_watch/tests/test_push.py \
  watch_runtime/tests/test_ticks.py \
  watch_runtime/tests/test_assembly.py \
  watch_runtime/tests/test_ticks_experiments.py \
  watch_runtime/tests/test_ticks_experiments_db.py \
  web_admin/tests/test_watch_api.py \
  web_admin/tests/test_settings_api.py \
  -q
```

Expected: PASS.

- [ ] **Step 2: Run frontend rule editor test**

Run from `web_admin/frontend`:

```bash
npm test -- src/pages/__tests__/RuleEditorPage.test.tsx
```

Expected: PASS.

- [ ] **Step 3: Run migration smoke tests**

Run:

```bash
pytest content_watch/tests/test_store_migration.py web_admin/tests/test_migration_015_016.py -q
```

Expected: PASS.

- [ ] **Step 4: Inspect git status**

Run: `git status --short`

Expected: only intentional task changes are present. Existing unrelated dirty files may remain from before this work; do not revert them.

- [ ] **Step 5: Leave verification uncommitted when it makes no changes**

Run: `git status --short`

Expected: verification itself creates no additional files or code changes. A test failure that reveals a needed correction is handled by returning to the task that owns that file, updating the task-specific files listed there, rerunning that task's tests, and committing with that task's commit message.
