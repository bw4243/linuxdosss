-- Rollback: 027_add_ai_reply_source_category.sql
-- Description: Remove ai_reply_source_category from posts.

BEGIN TRANSACTION;

DROP INDEX IF EXISTS idx_posts_ai_reply_source_category;

CREATE TABLE posts_rollback_tmp (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  topic_id INTEGER,
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  status TEXT NOT NULL,
  site TEXT NOT NULL DEFAULT 'linuxdo',
  post_created_at DATETIME,
  author_user_id INTEGER,
  ai_reply_status TEXT,
  ai_reply_content TEXT,
  ai_reply_at DATETIME,
  ai_reply_decision TEXT,
  ai_reply_decided_at INTEGER,
  ai_reply_draft TEXT,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  processed_at DATETIME
);

INSERT INTO posts_rollback_tmp (
  id, topic_id, url, title, status, site, post_created_at, author_user_id,
  ai_reply_status, ai_reply_content, ai_reply_at, ai_reply_decision,
  ai_reply_decided_at, ai_reply_draft, created_at, processed_at
)
SELECT
  id, topic_id, url, title, status, site, post_created_at, author_user_id,
  ai_reply_status, ai_reply_content, ai_reply_at, ai_reply_decision,
  ai_reply_decided_at, ai_reply_draft, created_at, processed_at
FROM posts;

DROP TABLE posts;
ALTER TABLE posts_rollback_tmp RENAME TO posts;

CREATE UNIQUE INDEX IF NOT EXISTS idx_posts_site_url ON posts(site, url);
CREATE INDEX IF NOT EXISTS idx_posts_site_status ON posts(site, status) WHERE status = 'new';
CREATE INDEX IF NOT EXISTS idx_posts_status_ai_reply ON posts(status, ai_reply_status) WHERE status = 'notified' AND ai_reply_status IS NULL;
CREATE INDEX IF NOT EXISTS idx_posts_site_topic_id ON posts(site, topic_id) WHERE topic_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status);
CREATE INDEX IF NOT EXISTS idx_posts_created_at_desc ON posts(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_posts_topic_id ON posts(topic_id);
CREATE INDEX IF NOT EXISTS idx_posts_post_created_at ON posts(post_created_at);
CREATE INDEX IF NOT EXISTS idx_posts_author_user_id ON posts(author_user_id);
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_status ON posts(ai_reply_status);
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_decision
  ON posts(ai_reply_decision)
  WHERE ai_reply_decision IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_decided_at
  ON posts(ai_reply_decided_at DESC)
  WHERE ai_reply_decided_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_covering ON posts(status, ai_reply_status, id, url, title, topic_id)
  WHERE status = 'notified' AND ai_reply_status IS NULL AND topic_id IS NOT NULL;

COMMIT;
