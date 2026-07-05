# GUI General AI Reply Approval Mode Design

## Status

Approved by the operator on 2026-07-05. Revised the same day to convert the GUI welfare/lottery reply surface into a general AI reply surface that skips lottery/giveaway/welfare posts and uses a general prompt.

## Goal

Convert the GUI welfare/lottery reply flow into a general AI reply flow with asynchronous approval mode. The GUI can run unattended, generate candidate replies for ordinary topics, save them into the existing "AI 草稿" review workflow, and require explicit later approval before any reply is published.

## Current Context

The GUI currently resolves AI reply behavior through `_effective_ai_reply_mode(...)` and supports `dry_run` and `live` runtime modes in the "抽奖AI" tab. The `live` branch generates a reply and immediately calls `do_reply(...)`; the `dry_run` branch logs a transient preview and does not persist a draft because the GUI browse path does not own a `posts.id`.

The current GUI path is lottery-first in two places: `_filter_topics_for_ai_reply(...)` only keeps titles that match lottery keywords, and `AIReplyManager.generate_reply_for_content(...)` uses lottery gates and lottery content validation before generation. The default prompt also says the user is participating in a lottery/freebie post. All three pieces must change for the GUI general-reply path; changing only UI text would still produce lottery-biased behavior.

The "AI 草稿" tab already publishes, discards, and regenerates rows from the `posts` table where `ai_reply_decision='drafted'`. Its current list rows include post id, topic id, title, draft text, and generation time. The `posts` schema does not currently store a source category/board field.

## User Experience

The "抽奖AI" tab becomes a general AI reply tab. User-facing labels should use "通用AI回复" or equivalent wording instead of "抽奖AI" / "福利回复". Internally, compatibility names may stay temporarily if they reduce migration risk, but visible copy should describe general replies.

The general AI reply mode control has three choices:

- `预览(dry_run)`: current preview-only behavior; generated text is logged for the current run and is not persisted.
- `审核(review)`: unattended approval mode; generated text is saved as a pending draft and never published automatically.
- `发布(live)`: current direct-publish behavior; generated text is posted immediately after generation.

In `review` mode, the run continues after a draft is saved. No modal dialog or blocking confirmation is shown during automation.

The "AI 草稿" tab shows enough context for later approval:

- 版块
- Topic
- 标题
- 生成时间
- 草稿正文
- 发布 / 丢弃 / 重新生成 actions

The category display uses the monitored GUI category name when available. If only a path is known, it uses that path. If category context is unavailable, it displays an empty value rather than inventing one.

## Reply Policy

Introduce an explicit reply policy boundary so the GUI general-reply path does not silently change the legacy lottery batch path.

- `lottery` policy: existing CLI/batch behavior. It replies only to lottery/giveaway topics and keeps the lottery-related validation semantics.
- `general` policy: GUI general AI reply behavior. It skips lottery/giveaway/freebie/welfare/activity topics and otherwise applies general safety, rate, author, and minimum-context gates.

The GUI general-reply path must call generation with the `general` policy. Existing batch methods such as `process_lottery_posts(...)` and `reply_post(...)` keep the `lottery` policy unless a future task explicitly changes them.

The lottery detector is reused as an exclusion detector in `general` policy. If a title matches configured lottery include keywords, the topic is skipped with a clear reason such as `excluded_lottery_topic`. Exclude-keyword handling should continue to mean "not a lottery match" in the detector itself; the general policy skips only topics that the detector classifies as lottery/giveaway/welfare.

General policy must not require `_is_content_lottery_related(...)`, must not fail replies because content validation says "not lottery related", and must not require generated replies to pass lottery relevance checks. Phishing/safety validation remains active.

## Prompt Design

Change the default AI reply prompt from lottery/freebie participation wording to general forum-reply wording. The default prompt should instruct the model to:

- act like an ordinary linux.do forum participant replying to the current topic;
- reply based on the post title/content and a small set of existing replies;
- be concise, natural, context-specific, and non-promotional;
- avoid generic filler such as "感谢分享" when it adds no topic-specific value;
- avoid lottery/freebie language such as 抽奖、中奖、蹲、参与、福利、送、活动 unless those words are genuinely part of the topic being discussed; in GUI general mode those topics should already be skipped;
- avoid claiming personal experience, entitlement, or actions not present in the context.

Existing custom `AI_REPLY_PROMPT_TEMPLATE` values remain supported and take precedence over the default prompt. Template validation still requires the established placeholders. The fallback default used when a configured template is invalid must also be the new general prompt.

Reply-content validation should become policy-aware. Under `general` policy, generated replies are checked for length, forbidden patterns, genericness, and safety, but not for lottery relevance. Under `lottery` policy, existing lottery relevance checks can remain.

## Data Model

Add a nullable `ai_reply_source_category TEXT` column to `posts` through a new migration. This keeps source-category metadata tied to the draft decision axis without changing published content.

Add a structured review-draft row API at the `ai_comment_core.ai_reply_storage` facade boundary:

```python
class ReviewDraftRow(NamedTuple):
    post_id: int
    topic_id: Optional[int]
    url: str
    source_category: str
    title: str
    draft: str
    decided_at: Optional[int]
```

Add facade functions:

```python
def list_review_drafts(limit: int = 50) -> list[ReviewDraftRow]

def has_pending_review_draft(
    *,
    topic_id: Optional[int],
    url: str,
) -> bool

def save_gui_review_draft(
    *,
    topic_id: Optional[int],
    url: str,
    title: str,
    source_category: str,
    draft: str,
) -> Optional[int]
```

`save_gui_review_draft(...)` creates or updates a `posts` row identified by canonical URL, sets `ai_reply_decision='drafted'`, writes `ai_reply_draft`, writes `ai_reply_decided_at`, and writes `ai_reply_source_category`. It returns the `post_id` on success and `None` on failure.

Existing `list_drafts(...)` can remain for compatibility. The GUI draft tab should use `list_review_drafts(...)` so it can render category and URL without changing scripts that still expect the older tuple shape.

## Deduplication

Before generating a review-mode reply, the GUI checks for an existing pending draft using `topic_id` first and normalized URL second. If a pending draft exists, the GUI logs that the topic already awaits review and skips generation. This avoids unattended runs creating repeated drafts for the same topic.

Candidate selection for non-GUI AI reply processing must exclude rows where `ai_reply_decision IS NOT NULL`. This prevents a GUI-created pending draft from being picked up again by the batch AI reply pipeline while it awaits approval.

Publishing a draft changes the row to `ai_reply_decision='published'`; discarding changes it to `ai_reply_decision='skipped'` and clears the draft body. Either action removes the pending draft from future duplicate checks.

## Runtime Flow

For each eligible topic in the general AI reply tab:

1. Resolve the effective GUI reply mode.
2. Filter out topics classified as lottery/giveaway/freebie/welfare/activity by the lottery detector.
3. If mode is `review`, check for an existing pending draft for the topic.
4. If no pending draft exists, generate reply content through a policy-aware `AIReplyManager.generate_reply_for_content(...)` call using the `general` policy and `count_on_draft=True`.
5. Save the generated reply using `save_gui_review_draft(...)` with topic id, normalized URL, title, source category, and draft text.
6. Log that a review draft was saved and keep browsing.

`review` mode counts saved drafts toward the per-run maximum reply limit because it consumes AI generation budget. It does not increment the published reply statistic.

## Error Handling

If the AI generator skips or fails, behavior stays aligned with current dry-run/live handling.

If a topic is excluded because it looks like a lottery/giveaway/welfare topic, the GUI logs the exclusion and continues scanning. It does not save a draft and does not publish.

If the draft schema is missing, the draft tab shows the schema preflight message. In review mode, the runtime logs the missing-schema problem and skips publishing. It must not fall back to `live`.

If `save_gui_review_draft(...)` fails, the GUI logs the failure, marks the browse attempt retryable when appropriate, and continues the run according to current monitor-loop behavior. It must not call `do_reply(...)`.

If category metadata is absent, the GUI saves an empty category field and still saves the draft.

## Testing

Implementation should use TDD and cover these behaviors:

- GUI mode support includes `review` in `_effective_ai_reply_mode(...)` and the general AI reply mode controls.
- User-facing GUI copy describes general AI reply instead of lottery/welfare reply.
- GUI topic filtering excludes lottery/giveaway/freebie/welfare topics instead of selecting only those topics.
- Policy-aware manager gates keep lottery-only behavior for existing batch paths while allowing GUI general reply to process non-lottery topics.
- General policy does not call or enforce lottery content relevance checks.
- The default `AI_REPLY_PROMPT_TEMPLATE` fallback is a general forum-reply prompt, not a lottery/freebie participation prompt.
- Prompt validation still accepts existing custom templates with the required placeholders.
- General reply output validation does not require lottery relevance.
- In `review` mode the browse branch saves a draft and does not call `do_reply(...)`.
- Existing `dry_run` remains preview-only and existing `live` remains direct publish.
- `save_gui_review_draft(...)` inserts or updates a pending draft with title, URL, topic id, category, body, and timestamp.
- `has_pending_review_draft(...)` matches by topic id and by canonical URL.
- `list_review_drafts(...)` returns category and URL for the draft tab.
- AI candidate fetching excludes rows whose `ai_reply_decision` is already set.
- The draft tab renders a "版块" column and continues to show title and draft body.

No tests should perform live linux.do publishing.
