-- Migration: 026_add_watch_author_allowlist.sql
-- Description: Verified author allowlist for watch fast-lane notifications.

CREATE TABLE IF NOT EXISTS watch_author_allowlist (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL,
  username_normalized TEXT NOT NULL,
  user_id INTEGER NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  last_verified_at TEXT NOT NULL,
  UNIQUE (user_id),
  UNIQUE (username_normalized)
);

CREATE INDEX IF NOT EXISTS idx_watch_author_allowlist_enabled
  ON watch_author_allowlist(enabled, user_id)
  WHERE enabled = 1;
