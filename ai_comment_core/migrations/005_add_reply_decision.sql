-- Migration: 005_add_reply_decision.sql
-- Description: Add AI reply decision tracking columns to posts table (A2)
-- Created: 2026-04-18
--
-- New columns:
--   ai_reply_decision    TEXT     -- one of: skipped / drafted / published / failed (UseCaseResult)
--   ai_reply_decided_at  INTEGER  -- epoch seconds
--   ai_reply_draft       TEXT     -- generated reply body, populated in dry_run mode
--
-- Idempotency: ALTER TABLE ADD COLUMN lacks IF NOT EXISTS in SQLite. db_migrate._apply_migration_sql
-- swallows "duplicate column name" on ALTER ... ADD COLUMN so replays on DBs where posts was
-- bootstrapped via storage.py DDL remain safe.

CREATE TABLE IF NOT EXISTS posts (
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

ALTER TABLE posts ADD COLUMN ai_reply_decision TEXT;
ALTER TABLE posts ADD COLUMN ai_reply_decided_at INTEGER;
ALTER TABLE posts ADD COLUMN ai_reply_draft TEXT;

CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_decision
  ON posts(ai_reply_decision)
  WHERE ai_reply_decision IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_decided_at
  ON posts(ai_reply_decided_at DESC)
  WHERE ai_reply_decided_at IS NOT NULL;
