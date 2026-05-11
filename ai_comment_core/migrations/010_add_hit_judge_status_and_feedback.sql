-- Migration: 010_add_hit_judge_status_and_feedback.sql
-- Description: Per-hit LLM judge result + human feedback for hit details API.
--
-- Adds three nullable columns to watch_hits capturing the LLM
-- verdict produced after dedup. NULL means the hit has not yet been
-- judged. A separate web_admin_hit_feedback table tracks human
-- annotations so review state stays decoupled from the noisy
-- watch_hits write path.

ALTER TABLE watch_hits ADD COLUMN judge_status TEXT;
ALTER TABLE watch_hits ADD COLUMN judge_confidence REAL;
ALTER TABLE watch_hits ADD COLUMN judge_reason TEXT;

CREATE TABLE IF NOT EXISTS web_admin_hit_feedback (
  hit_id INTEGER NOT NULL,
  user TEXT NOT NULL,
  label TEXT NOT NULL CHECK (label IN ('good', 'bad')),
  note TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (hit_id, user),
  FOREIGN KEY (hit_id) REFERENCES watch_hits(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_web_admin_hit_feedback_hit
  ON web_admin_hit_feedback(hit_id);
