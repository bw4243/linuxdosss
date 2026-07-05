-- Migration: 027_add_ai_reply_source_category.sql
-- Description: Store source category metadata for GUI AI reply review drafts.

ALTER TABLE posts ADD COLUMN ai_reply_source_category TEXT;

CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_source_category
  ON posts(ai_reply_source_category)
  WHERE ai_reply_source_category IS NOT NULL;
