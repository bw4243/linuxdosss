# GUI AI Reply Approval Mode Design

## Status

Approved by the operator on 2026-07-05.

## Goal

Add an asynchronous GUI approval mode for AI replies. The GUI can run unattended, generate candidate replies, save them into the existing "AI 草稿" review workflow, and require explicit later approval before any reply is published.

## Current Context

The GUI currently resolves AI reply behavior through `_effective_ai_reply_mode(...)` and supports `dry_run` and `live` runtime modes in the "抽奖AI" tab. The `live` branch generates a reply and immediately calls `do_reply(...)`; the `dry_run` branch logs a transient preview and does not persist a draft because the GUI browse path does not own a `posts.id`.

The "AI 草稿" tab already publishes, discards, and regenerates rows from the `posts` table where `ai_reply_decision='drafted'`. Its current list rows include post id, topic id, title, draft text, and generation time. The `posts` schema does not currently store a source category/board field.

## User Experience

The "抽奖AI" reply mode control becomes three choices:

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

For each eligible topic in "抽奖AI":

1. Resolve the effective GUI reply mode.
2. If mode is `review`, check for an existing pending draft for the topic.
3. If no pending draft exists, generate reply content through `AIReplyManager.generate_reply_for_content(...)` with `count_on_draft=True`.
4. Save the generated reply using `save_gui_review_draft(...)` with topic id, normalized URL, title, source category, and draft text.
5. Log that a review draft was saved and keep browsing.

`review` mode counts saved drafts toward the per-run maximum reply limit because it consumes AI generation budget. It does not increment the published reply statistic.

## Error Handling

If the AI generator skips or fails, behavior stays aligned with current dry-run/live handling.

If the draft schema is missing, the draft tab shows the schema preflight message. In review mode, the runtime logs the missing-schema problem and skips publishing. It must not fall back to `live`.

If `save_gui_review_draft(...)` fails, the GUI logs the failure, marks the browse attempt retryable when appropriate, and continues the run according to current monitor-loop behavior. It must not call `do_reply(...)`.

If category metadata is absent, the GUI saves an empty category field and still saves the draft.

## Testing

Implementation should use TDD and cover these behaviors:

- GUI mode support includes `review` in `_effective_ai_reply_mode(...)` and the "抽奖AI" radio group.
- In `review` mode the browse branch saves a draft and does not call `do_reply(...)`.
- Existing `dry_run` remains preview-only and existing `live` remains direct publish.
- `save_gui_review_draft(...)` inserts or updates a pending draft with title, URL, topic id, category, body, and timestamp.
- `has_pending_review_draft(...)` matches by topic id and by canonical URL.
- `list_review_drafts(...)` returns category and URL for the draft tab.
- AI candidate fetching excludes rows whose `ai_reply_decision` is already set.
- The draft tab renders a "版块" column and continues to show title and draft body.

No tests should perform live linux.do publishing.
