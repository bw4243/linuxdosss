# Watch Accuracy Optimization Design

**Date:** 2026-06-20
**Status:** Draft
**Scope:** Fix `skipped_no_content` false negatives; improve rule precision for free-token/public-AI-service topics

---

## Problem Statement

### 1. Content Fetch Failures → `skipped_no_content`

All recent hits (271 of 271 since 2026-06-19) are marked `skipped_no_content`. The root cause:

1. Scanner detects topics by title (first pass) ✅
2. `fetch_topic_content()` returns `None` for every topic ❌
3. Semantic judge receives `content=None` → returns `"no content; skipped semantic judge"`
4. `_semantic_status()` maps this to `skipped_no_content`
5. `semantic_approved` is forced to `False` → hit marked as `skipped`

**Impact:** Topics like "端午快乐！送出小米MIMO模型 380亿额度 免费分享" are detected but never pushed.

### 2. Rule Precision

The current rule "ai" uses OR logic with broad keywords (gpt, claude, any, etc.). This catches many unrelated topics:
- "cursor现在是真的拉" — general complaint
- "GPT的接码问题" — support question
- "特朗普称不再视 Anthropic 为国安威胁" — news

The target theme is **free tokens / public AI services**, which requires both an AI keyword AND a free-sharing signal.

---

## Design

### Part 1: Title-only Fallback

**File:** `content_watch/pipeline.py`

**Change:** When `fetch_topic_content()` returns `None`, build a minimal `TopicContent` from the candidate's title instead of propagating `None`.

```python
# In enrich() method, after _fetch_topic_content() call:
content = await self._fetch_topic_content(candidate, collector)

# NEW: title-only fallback when content fetch fails
if content is None:
    content = TopicContent(
        topic_id=candidate.item.topic_id,
        title=candidate.item.title,
        content=candidate.item.title,  # Use title as content for judging
        replies=[],
        reply_count=0,
    )
```

**Effect:**
- Current: `content=None` → `skipped_no_content` → never pushed
- Proposed: `content=TopicContent(title)` → semantic judge evaluates title → approved/rejected normally

**No changes needed to:**
- `content_watch/semantic.py` — already handles non-None content correctly
- `watch_runtime/ticks.py` — `_semantic_status()` only triggers on "no content" in reason string, which won't appear when content is provided

### Part 2: Rule Optimization (AND Logic)

**File:** Database update to `watch_rules` table

**Change:** Add a regex pattern with positive lookaheads that requires BOTH an AI keyword AND a free-sharing keyword:

```regex
(?=.*(?:kiro|chagpt|gemini|any|grok|glm|mimo|cursor|gpt|chatgpt|claude|codex|anthropic|kimi|seedance))(?=.*(?:免费|赠送|额度|公益|分享|free|giveaway|白嫖|送出|速蹬|用不完))
```

**How it works:**
- `(?=.*AI_keyword)` — title must contain an AI keyword
- `(?=.*free_keyword)` — title must also contain a free-sharing keyword
- Both lookaheads must match → AND logic

**Examples:**
- ✅ "端午快乐！送出小米MIMO模型 380亿额度 免费分享" — matches "mimo" + "额度"/"免费"
- ✅ "君の公益站上线glm-5.2了" — matches "glm" + "公益"
- ✅ "【小米MIMO MAX】用不完了，佬友速蹬（6月22日到期）" — matches "mimo" + "速蹬"/"用不完"
- ❌ "cursor现在是真的拉" — no free-sharing keyword
- ❌ "免费分享一个好用的工具" — no AI keyword
- ❌ "GPT的接码问题" — no free-sharing keyword

**Existing keywords:** Keep as-is for backward compatibility. The regex provides the precision layer.

**Threshold adjustment:** Raise the threshold from 0.0 to 3.0. This ensures that only topics matching the regex (both AI + free-sharing keywords) are promoted. Single keyword matches (score 1.0-2.0) will be filtered out.

### Part 3: Semantic Judge Prompt (Deferred)

**File:** `content_watch/semantic.py`

**Status:** Deferred — implement only if Parts 1+2 produce false positives that the semantic judge could filter.

**Potential change:** When evaluating title-only content (no body), the system prompt could explicitly mention the target theme:

```
The user is looking for topics about:
- Free AI model tokens or quotas being shared
- Public/free AI service announcements
- Giveaways of AI API credits

If the title clearly indicates one of these themes, approve it.
If the title only mentions an AI product without a free-sharing context, reject it.
```

The regex in Part 2 provides the primary precision filter. The semantic judge acts as a secondary safety net.

---

## Implementation Order

1. **Part 1: Title-only fallback** — Highest priority, fixes the systemic `skipped_no_content` issue
2. **Part 2: Rule optimization** — Adds precision for the target theme
3. **Part 3: Semantic judge prompt** — Deferred, implement only if Parts 1+2 produce false positives

---

## Verification

1. **Part 1:** After implementation, check that new hits with `skipped_no_content` status decrease to near zero. Hits should show `approved` or `rejected` based on semantic judge evaluation.

2. **Part 2:** After implementation, verify that:
   - Topics with both AI + free-sharing keywords are matched
   - Topics with only AI keywords are NOT matched
   - The three missed topics from the user's report would now be caught

3. **Integration test:** Run a scan tick and verify that the previously-missed topics are now correctly classified.

---

## Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Title-only evaluation may miss relevant topics where the title is ambiguous | Medium | The semantic judge evaluates the title; topics with unclear titles will be rejected, which is acceptable |
| Regex may be too restrictive and miss valid topics | Low | The regex keyword list can be expanded based on observed false negatives |
| Content fetch may still fail for other reasons (rate limiting, CF challenge) | Low | The title-only fallback handles this gracefully; investigate fetch failures separately |

---

## Related Files

- `content_watch/pipeline.py` — Part 1 implementation
- `content_watch/rules.py` — Rule engine (no changes needed, regex is stored in DB)
- `content_watch/semantic.py` — Part 3 optional changes
- `watch_runtime/ticks.py` — No changes needed
- `user_data/web_admin.db` — Part 2 rule update
