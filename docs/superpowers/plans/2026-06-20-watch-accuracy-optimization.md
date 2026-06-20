# Watch Accuracy Optimization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix `skipped_no_content` false negatives and improve rule precision for free-token/public-AI-service topics.

**Architecture:** Two-part change: (1) build minimal TopicContent from title when content fetch fails, allowing semantic judge to evaluate title-only; (2) add regex with lookaheads requiring both AI + free-sharing keywords, raise threshold to filter single-keyword matches.

**Tech Stack:** Python, pytest, SQLite, regex lookaheads

---

## File Structure

| File | Action | Responsibility |
|------|--------|----------------|
| `content_watch/pipeline.py:130-145` | Modify | Title-only fallback when content fetch returns None |
| `content_watch/tests/test_pipeline.py` | Modify | Tests for title-only fallback behavior |
| `user_data/web_admin.db` (watch_rules) | Modify | Update rule with regex pattern and threshold |

---

## Task 1: Title-only Fallback in Pipeline

**Files:**
- Modify: `content_watch/pipeline.py:130-145`
- Test: `content_watch/tests/test_pipeline.py`

### Step 1: Write failing test for title-only fallback

Add a new test to `content_watch/tests/test_pipeline.py` that verifies when content fetch returns None, the pipeline creates a minimal TopicContent from the title and still produces an enriched hit.

```python
def test_pipeline_creates_fallback_content_when_fetch_returns_none(self, weights) -> None:
    """When fetch_topic_content returns None, pipeline should build
    a minimal TopicContent from the title instead of skipping."""
    items = [_item(201, "端午快乐！送出小米MIMO模型 380亿额度 免费分享")]
    # Collector returns None for content fetch (empty contents dict)
    collector = _Collector(topics_response=items, contents={})
    rule = WatchRule(
        name="mimo", enabled=True, source_expr="latest",
        include_keywords=("mimo",), threshold=0.0,
    )
    pipeline = EnrichmentPipeline(weights)

    result = _run(pipeline.enrich(
        items=[_candidate(items[0], weights)],
        rules=[rule],
        collector=collector,
    ))

    assert len(result.hits) == 1
    hit = result.hits[0]
    # Content should be the fallback TopicContent with title as content
    assert hit.content is not None
    assert hit.content.content == "端午快乐！送出小米MIMO模型 380亿额度 免费分享"
    assert hit.content.replies == []
    assert hit.content.reply_count == 0
```

### Step 2: Run test to verify it fails

Run: `cd /home/oa/Develop/linuxdosss && python -m pytest content_watch/tests/test_pipeline.py::TestEndToEnd::test_pipeline_creates_fallback_content_when_fetch_returns_none -v`

Expected: FAIL — test does not exist yet (need to add it first)

### Step 3: Add the test to test_pipeline.py

Add the test method to the `TestEndToEnd` class in `content_watch/tests/test_pipeline.py`.

### Step 4: Run test to verify it fails (now exists but fails)

Run: `cd /home/oa/Develop/linuxdosss && python -m pytest content_watch/tests/test_pipeline.py::TestEndToEnd::test_pipeline_creates_fallback_content_when_fetch_returns_none -v`

Expected: FAIL — pipeline currently returns empty hits when content is None

### Step 5: Implement title-only fallback in pipeline.py

Modify `content_watch/pipeline.py` lines 130-145 to build a minimal TopicContent when fetch returns None:

```python
            try:
                content = await self._fetch_topic_content(
                    candidate, collector
                )
            except Exception as exc:  # noqa: BLE001 — single-topic isolation
                # Per the DoD, one failed topic does not abort the
                # round. We log enough to debug but do not re-raise.
                logger.warning(
                    "Pipeline: topic %s fetch failed (%s); skipping",
                    topic_id,
                    exc,
                )
                failed.append(topic_id)
                continue

            # Title-only fallback: when content fetch fails, build a
            # minimal TopicContent from the title so the semantic judge
            # can still evaluate it instead of marking as skipped_no_content.
            if content is None:
                content = TopicContent(
                    topic_id=candidate.item.topic_id,
                    title=candidate.item.title,
                    content=candidate.item.title,
                    replies=[],
                    reply_count=0,
                )

            content = self._cap_replies(content)
```

### Step 6: Run test to verify it passes

Run: `cd /home/oa/Develop/linuxdosss && python -m pytest content_watch/tests/test_pipeline.py::TestEndToEnd::test_pipeline_creates_fallback_content_when_fetch_returns_none -v`

Expected: PASS

### Step 7: Run all pipeline tests to verify no regression

Run: `cd /home/oa/Develop/linuxdosss && python -m pytest content_watch/tests/test_pipeline.py -v`

Expected: All tests PASS

### Step 8: Commit

```bash
git add content_watch/pipeline.py content_watch/tests/test_pipeline.py
git commit -m "$(cat <<'EOF'
fix(pipeline): add title-only fallback when content fetch fails

When fetch_topic_content returns None, build a minimal TopicContent
from the candidate title instead of propagating None. This allows
the semantic judge to evaluate title-only content rather than
marking it as skipped_no_content.

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
EOF
)"
```

---

## Task 2: Rule Optimization with AND Logic

**Files:**
- Modify: `user_data/web_admin.db` (watch_rules table)
- Test: Manual verification with SQL queries

### Step 1: Verify current rule state

Run: `sqlite3 user_data/web_admin.db "SELECT id, name, include_keywords, regex_patterns, threshold FROM watch_rules WHERE name='ai';"`

Expected: Shows current rule with threshold=0.0 and no regex patterns

### Step 2: Build the regex pattern with lookaheads

The regex requires BOTH an AI keyword AND a free-sharing keyword:

```regex
(?=.*(?:kiro|chagpt|gemini|any|grok|glm|mimo|cursor|gpt|chatgpt|claude|codex|anthropic|kimi|seedance))(?=.*(?:免费|赠送|额度|公益|分享|free|giveaway|白嫖|送出|速蹬|用不完))
```

### Step 3: Update the rule in database

Run: `sqlite3 user_data/web_admin.db`

```sql
UPDATE watch_rules
SET regex_patterns = json_insert(
    COALESCE(regex_patterns, '[]'),
    '$[#]',
    '(?=.*(?:kiro|chagpt|gemini|any|grok|glm|mimo|cursor|gpt|chatgpt|claude|codex|anthropic|kimi|seedance))(?=.*(?:免费|赠送|额度|公益|分享|free|giveaway|白嫖|送出|速蹬|用不完))'
),
threshold = 3.0,
updated_at = CURRENT_TIMESTAMP
WHERE name = 'ai';
```

### Step 4: Verify the update

Run: `sqlite3 user_data/web_admin.db "SELECT id, name, regex_patterns, threshold FROM watch_rules WHERE name='ai';"`

Expected: Shows the new regex pattern and threshold=3.0

### Step 5: Test regex pattern matches

Run: `python3 -c "
import re
pattern = r'(?=.*(?:kiro|chagpt|gemini|any|grok|glm|mimo|cursor|gpt|chatgpt|claude|codex|anthropic|kimi|seedance))(?=.*(?:免费|赠送|额度|公益|分享|free|giveaway|白嫖|送出|速蹬|用不完))'
tests = [
    ('端午快乐！送出小米MIMO模型 380亿额度 免费分享', True),
    ('君の公益站上线glm-5.2了', True),
    ('【小米MIMO MAX】用不完了，佬友速蹬（6月22日到期）', True),
    ('cursor现在是真的拉', False),
    ('免费分享一个好用的工具', False),
    ('GPT的接码问题', False),
]
for title, expected in tests:
    match = bool(re.search(pattern, title, re.IGNORECASE))
    status = '✅' if match == expected else '❌'
    print(f'{status} \"{title}\" — match={match}, expected={expected}')
"