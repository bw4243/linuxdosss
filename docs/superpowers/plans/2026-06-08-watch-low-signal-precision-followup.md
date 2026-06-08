# Watch Low-Signal Precision Follow-Up Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make account-resource and generic relay/API watch hits explicit, testable low-signal evidence so the semi-auto tuning loop does not create durable keyword suggestions from risky titles.

**Architecture:** Keep watch scoring unchanged. Add a fixture group and deterministic classifier used only by regression tests and tuning suggestion generation. This protects precision without changing runtime notification behavior until no-op evidence is reviewed.

**Tech Stack:** Python 3, pytest, SQLite-backed `WatchTuningService`, existing `content_watch` rule regression fixture.

---

## File Structure

- Modify `content_watch/tests/fixtures/ai_rule_regression.json`: add `samples.low_signal_keyword_hits`.
- Modify `content_watch/tests/test_ai_rule_regression.py`: assert the low-signal group is documented and keyword-matches.
- Modify `web_admin/services/watch_tuning.py`: add `LowSignalTitleClassification`, `classify_low_signal_title`, and generator suppression.
- Modify `web_admin/tests/test_watch_tuning.py`: add classifier and suggestion-suppression tests.
- Modify `docs/watch_tuning_runbook.md`: add no-op low-signal review workflow.
- Modify `docs/superpowers/specs/2026-06-08-watch-semi-auto-tuning-prd.md`: record the follow-up implementation status after completion.

## Task 1: Low-Signal Fixture Coverage

**Files:**
- Modify: `content_watch/tests/test_ai_rule_regression.py`
- Modify: `content_watch/tests/fixtures/ai_rule_regression.json`

- [ ] **Step 1: Write the failing fixture test**

Append this test to `content_watch/tests/test_ai_rule_regression.py`:

```python
def test_low_signal_keyword_hits_are_documented_for_final_review(
    fixture_payload: dict[str, Any],
    ai_rule: WatchRule,
    watch_settings: WatchSettings,
) -> None:
    samples = _samples(fixture_payload, "low_signal_keyword_hits")
    assert samples
    invalid_labels: list[str] = []
    misses: list[str] = []
    missing_categories: list[str] = []

    for sample in samples:
        score = _score_title(ai_rule, watch_settings, sample["title"])
        if not score.matched_rules:
            misses.append(sample["title"])
        if sample.get("expected_final_label") not in {"irrelevant", "review"}:
            invalid_labels.append(sample["title"])
        if not sample.get("low_signal_category"):
            missing_categories.append(sample["title"])

    assert misses == []
    assert invalid_labels == []
    assert missing_categories == []
```

- [ ] **Step 2: Run the fixture test and verify RED**

Run:

```bash
pytest content_watch/tests/test_ai_rule_regression.py::test_low_signal_keyword_hits_are_documented_for_final_review -q
```

Expected: FAIL with `KeyError: 'low_signal_keyword_hits'`.

- [ ] **Step 3: Add the fixture group**

Add this group under `samples` in `content_watch/tests/fixtures/ai_rule_regression.json`:

```json
"low_signal_keyword_hits": [
  {
    "observation_id": null,
    "title": "codex 手机验证",
    "stage": "noop_hit",
    "disposition": "hit",
    "reason": "Codex keyword hit, but phone verification is account-access support and needs final-stage review.",
    "expected_final_label": "review",
    "low_signal_category": "login_verification"
  },
  {
    "observation_id": null,
    "title": "助力高考 500刀 GPT 5.5 速蹬",
    "stage": "noop_hit",
    "disposition": "hit",
    "reason": "GPT keyword hit, but quota and speed-run phrasing is account-resource risk.",
    "expected_final_label": "review",
    "low_signal_category": "account_resource"
  },
  {
    "observation_id": null,
    "title": "请问现在有稳定好用的 gpt-image2中转API么，很需要哈哈",
    "stage": "noop_hit",
    "disposition": "hit",
    "reason": "GPT image/API keyword hit, but relay procurement phrasing is low-signal without more context.",
    "expected_final_label": "review",
    "low_signal_category": "relay_api_access"
  },
  {
    "observation_id": null,
    "title": "来蹬！来蹬！AMD 9950X使劲蹬，gpt-5.5",
    "stage": "noop_hit",
    "disposition": "hit",
    "reason": "GPT keyword hit, but speed-run account phrasing is low-signal.",
    "expected_final_label": "review",
    "low_signal_category": "account_resource"
  }
]
```

- [ ] **Step 4: Run fixture tests**

Run:

```bash
pytest content_watch/tests/test_ai_rule_regression.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add content_watch/tests/test_ai_rule_regression.py content_watch/tests/fixtures/ai_rule_regression.json
git commit -m "test(watch): document low-signal ai keyword hits"
```

## Task 2: Low-Signal Title Classifier

**Files:**
- Modify: `web_admin/services/watch_tuning.py`
- Modify: `web_admin/tests/test_watch_tuning.py`

- [ ] **Step 1: Write classifier tests**

Append this test class to `web_admin/tests/test_watch_tuning.py`:

```python
class TestLowSignalTitleClassifier:
    def test_classifies_account_resource_titles(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("助力高考 500刀 GPT 5.5 速蹬")

        assert result.is_low_signal is True
        assert result.category == "account_resource"
        assert "速蹬" in result.reason

    def test_classifies_login_verification_titles(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("codex 手机验证")

        assert result.is_low_signal is True
        assert result.category == "login_verification"

    def test_classifies_relay_api_access_titles(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("请问现在有稳定好用的 gpt-image2中转API么")

        assert result.is_low_signal is True
        assert result.category == "relay_api_access"

    def test_does_not_classify_model_research_as_low_signal(self):
        from web_admin.services.watch_tuning import classify_low_signal_title

        result = classify_low_signal_title("连续扩散语言模型 Continuous DLM 来了吗")

        assert result.is_low_signal is False
        assert result.category is None
```

- [ ] **Step 2: Run classifier tests and verify RED**

Run:

```bash
pytest web_admin/tests/test_watch_tuning.py::TestLowSignalTitleClassifier -q
```

Expected: FAIL with `ImportError` or missing `classify_low_signal_title`.

- [ ] **Step 3: Add the classifier**

Add this dataclass and helper near the top of `web_admin/services/watch_tuning.py`, after `_ENTITY_RE`:

```python
@dataclass(frozen=True)
class LowSignalTitleClassification:
    is_low_signal: bool
    category: Optional[str]
    reason: str


_LOW_SIGNAL_TERMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "login_verification",
        ("手机号验证", "手机验证", "验证教程", "跳过验证"),
    ),
    (
        "account_resource",
        ("速蹬", "猛蹬", "无限蹬", "号池", "子号", "账号", "额度", "team", "plus", "sso"),
    ),
    (
        "payment_subscription",
        ("订阅", "扣款", "退款", "礼品卡", "支付"),
    ),
    (
        "relay_api_access",
        ("中转", "反代", "公益站", "api"),
    ),
)


def classify_low_signal_title(title: str) -> LowSignalTitleClassification:
    text = str(title or "").strip().lower()
    if not text:
        return LowSignalTitleClassification(False, None, "")
    for category, terms in _LOW_SIGNAL_TERMS:
        for term in terms:
            if term.lower() in text:
                return LowSignalTitleClassification(
                    True,
                    category,
                    f"Matched low-signal term '{term}'.",
                )
    return LowSignalTitleClassification(False, None, "")
```

- [ ] **Step 4: Run classifier tests**

Run:

```bash
pytest web_admin/tests/test_watch_tuning.py::TestLowSignalTitleClassifier -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web_admin/services/watch_tuning.py web_admin/tests/test_watch_tuning.py
git commit -m "feat(watch): classify low-signal tuning titles"
```

## Task 3: Suppress Low-Signal Durable Suggestions

**Files:**
- Modify: `web_admin/services/watch_tuning.py`
- Modify: `web_admin/tests/test_watch_tuning.py`

- [ ] **Step 1: Write suppression tests**

Append these tests to `TestSuggestionGeneration` in `web_admin/tests/test_watch_tuning.py`:

```python
    def test_suppresses_low_signal_phrase_suggestion(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        _insert_eval_observation(
            conn,
            topic_id=301,
            title="无限TEAM，启动",
            stage="unmatched_sample",
            disposition="unmatched",
            label="relevant",
            rule_name=None,
            rule_hash=None,
        )
        conn.commit()
        conn.close()

        suggestions = WatchTuningService(migrated_db).generate_suggestions("ai")

        assert suggestions == []

    def test_keeps_non_low_signal_repeated_entity_keyword_suggestion(self, migrated_db):
        from web_admin.services.watch_tuning import WatchTuningService

        conn = sqlite3.connect(migrated_db)
        for topic_id in (401, 402):
            _insert_eval_observation(
                conn,
                topic_id=topic_id,
                title="Anthropic 新模型能力讨论",
                stage="unmatched_sample",
                disposition="unmatched",
                label="relevant",
                rule_name=None,
                rule_hash=None,
            )
        conn.commit()
        conn.close()

        suggestions = WatchTuningService(migrated_db).generate_suggestions("ai")

        assert [s.suggestion_type for s in suggestions] == ["add_keyword"]
        assert suggestions[0].proposed_change == {"include_keyword": "anthropic"}
```

- [ ] **Step 2: Run suppression tests and verify RED**

Run:

```bash
pytest web_admin/tests/test_watch_tuning.py::TestSuggestionGeneration::test_suppresses_low_signal_phrase_suggestion web_admin/tests/test_watch_tuning.py::TestSuggestionGeneration::test_keeps_non_low_signal_repeated_entity_keyword_suggestion -q
```

Expected: first test FAILS because a phrase suggestion is created for `无限TEAM，启动`.

- [ ] **Step 3: Suppress low-signal rows in phrase generation**

In `WatchTuningService.generate_suggestions`, update the `unmatched_sample` branch:

```python
            elif row["stage"] == "unmatched_sample":
                if classify_low_signal_title(row["title"]).is_low_signal:
                    continue
                phrase = _phrase_from_title(row["title"])
```

- [ ] **Step 4: Suppress low-signal rows in repeated entity generation**

In `_keyword_suggestions`, add this after the label/stage check:

```python
            if classify_low_signal_title(row["title"]).is_low_signal:
                continue
```

- [ ] **Step 5: Run suggestion tests**

Run:

```bash
pytest web_admin/tests/test_watch_tuning.py::TestSuggestionGeneration -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add web_admin/services/watch_tuning.py web_admin/tests/test_watch_tuning.py
git commit -m "fix(watch): suppress low-signal durable suggestions"
```

## Task 4: Operator Runbook Update

**Files:**
- Modify: `docs/watch_tuning_runbook.md`
- Modify: `docs/superpowers/specs/2026-06-08-watch-semi-auto-tuning-prd.md`

- [ ] **Step 1: Update runbook**

Add this section to `docs/watch_tuning_runbook.md`:

```markdown
## Low-Signal No-Op Hit Review

Before a real production push after no-op validation, review new hit titles for:

- account/resource access: `team`, `plus`, `sso`, `账号`, `号池`, `子号`, `额度`, `速蹬`, `猛蹬`
- login and verification: `手机号验证`, `验证教程`, `跳过验证`
- payment/subscription: `订阅`, `扣款`, `退款`, `礼品卡`, `支付`
- relay/API procurement: `中转`, `反代`, `公益站`, generic `API`

Treat these as evidence requiring final-stage review. Do not add broad keywords
or apply phrase suggestions from these titles unless repeated non-account
model/tool evidence exists.
```

- [ ] **Step 2: Update PRD status**

Append a short implementation-status note to `docs/superpowers/specs/2026-06-08-watch-semi-auto-tuning-prd.md` after the no-op validation scan note:

```markdown
Low-signal precision follow-up:

- Added fixture coverage for low-signal keyword hits.
- Added deterministic low-signal title classification.
- Suppressed durable tuning suggestions from account-resource evidence.
```

- [ ] **Step 3: Commit**

```bash
git add docs/watch_tuning_runbook.md docs/superpowers/specs/2026-06-08-watch-semi-auto-tuning-prd.md
git commit -m "docs(watch): document low-signal no-op review"
```

## Final Verification

- [ ] **Step 1: Run focused tests**

Run:

```bash
pytest content_watch/tests/test_ai_rule_regression.py web_admin/tests/test_watch_tuning.py content_watch/tests/test_rules.py -q
```

Expected: PASS.

- [ ] **Step 2: Confirm suggestions remain clean on production DB**

Run:

```bash
python3 -c "from web_admin.services.watch_tuning import WatchTuningService; svc=WatchTuningService('user_data/web_admin.db'); print({'pending': len(svc.list_suggestions(rule_name='ai', status='pending')), 'validated': len(svc.list_suggestions(rule_name='ai', status='validated'))})"
```

Expected: `{'pending': 0, 'validated': 0}`.

- [ ] **Step 3: Confirm no ignored artifacts are staged**

Run:

```bash
git status --short --ignored
```

Expected: tracked changes only, with ignored runtime/cache files not staged.
