-- Migration: 011_add_web_admin_push_log.sql
-- Description: Per-push delivery log for notifier observability.
--
-- Each Notifier.notify call appends one row per channel attempted
-- (success or failure). The /watch/push/log endpoint exposes this
-- for diagnosis. Hit-less rows (hit_id NULL) cover admin test pushes.

CREATE TABLE IF NOT EXISTS web_admin_push_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  hit_id INTEGER,
  channel TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('delivered', 'failed')),
  attempts INTEGER NOT NULL DEFAULT 0,
  error TEXT,
  payload_title TEXT,
  request_id TEXT
);

CREATE INDEX IF NOT EXISTS idx_web_admin_push_log_timestamp
  ON web_admin_push_log(timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_web_admin_push_log_channel
  ON web_admin_push_log(channel, timestamp DESC);
