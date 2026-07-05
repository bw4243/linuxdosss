# GUI AI Reply Approval Mode PRD

## Goal

Add an approval mode for GUI AI replies so generated reply content is saved for later review and is never published automatically before explicit user approval.

## Confirmed Requirements

- The approval workflow must be asynchronous because the operator may not be watching the screen while the GUI automation runs.
- When approval mode is enabled, the GUI should generate AI reply content and enqueue it for review in the existing "AI 草稿" workflow instead of publishing immediately.
- All reply content created under approval mode must require explicit user action before it is posted.
- The review queue must show the corresponding topic title alongside the generated reply content so the operator can review context without guessing which post the reply belongs to.
- The review queue must also show the source category/board for each generated reply, using the monitored category name when available and a stable fallback such as the category path or topic URL context when the display name is unavailable.
- The automation run must continue after saving a draft; it must not block on a modal confirmation dialog.
- Existing dry-run behavior should remain available for preview-only runs.
- Existing live behavior should remain available only when the operator intentionally selects direct publishing.

## Approved Design Decisions

- The approval workflow is a third GUI reply mode named `review`, displayed between `dry_run` preview and `live` publish.
- The "AI 草稿" review queue must use dedicated storage facade APIs rather than direct GUI SQL.
- Pending review drafts are deduplicated by `topic_id` first and canonical topic URL second.
- A topic with an existing `ai_reply_decision='drafted'` row must not be generated again until the draft is published or discarded.
- Saving a review draft counts toward the per-run AI reply limit because it consumes AI generation budget.
- If review-draft persistence fails, the GUI must log the failure and skip publishing; it must never fall back to live publish.
