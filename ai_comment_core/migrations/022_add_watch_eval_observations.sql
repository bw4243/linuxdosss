-- Migration: 022_add_watch_eval_observations.sql
-- Description: Sampled watch observations and missed-item feedback for accuracy evaluation.

CREATE TABLE IF NOT EXISTS watch_eval_observations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  observation_key TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL,
  source_key TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  url TEXT NOT NULL,
  url_normalized TEXT NOT NULL,
  title TEXT NOT NULL,
  excerpt TEXT NOT NULL DEFAULT '',
  stage TEXT NOT NULL CHECK (stage IN (
    'fetched',
    'first_pass_candidate',
    'unmatched_sample',
    'enriched_hit',
    'llm_rejected',
    'content_unavailable'
  )),
  disposition TEXT NOT NULL CHECK (disposition IN (
    'unmatched',
    'candidate',
    'hit',
    'notified',
    'skipped',
    'suppressed'
  )),
  rule_name TEXT,
  rule_hash TEXT,
  content_preview TEXT NOT NULL DEFAULT '',
  content_hash TEXT,
  first_pass_score REAL,
  second_pass_score REAL,
  matched_rules TEXT NOT NULL DEFAULT '[]',
  reasons TEXT NOT NULL DEFAULT '[]',
  semantic_status TEXT,
  semantic_confidence REAL,
  semantic_reason TEXT
);

CREATE INDEX IF NOT EXISTS idx_watch_eval_observations_created
  ON watch_eval_observations(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_watch_eval_observations_source_stage
  ON watch_eval_observations(source_key, stage, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_watch_eval_observations_rule
  ON watch_eval_observations(rule_name, created_at DESC);

CREATE TABLE IF NOT EXISTS watch_eval_feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  observation_id INTEGER NOT NULL,
  user TEXT NOT NULL,
  label TEXT NOT NULL CHECK (label IN ('relevant', 'irrelevant')),
  note TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (observation_id, user),
  FOREIGN KEY (observation_id) REFERENCES watch_eval_observations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_watch_eval_feedback_observation
  ON watch_eval_feedback(observation_id);
