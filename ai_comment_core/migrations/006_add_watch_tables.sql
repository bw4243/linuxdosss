-- Migration: 006_add_watch_tables.sql
-- Description: Watch-mode storage tables (P2-1).
-- Created: 2026-05-04
--
-- Adds the four core watch-mode tables backing content_watch:
--
--   watch_rules  - user-authored filter (mirror of WatchRule dataclass)
--   watch_runs   - per-run telemetry (mirror of WatchRun dataclass)
--   watch_items  - candidate topics fetched by collectors (mirror of WatchItem)
--   watch_hits   - (item, rule) pairs that crossed the threshold (mirror of WatchHit)
--
-- Design notes:
--
-- 1. Tuple-typed dataclass fields (include_keywords, regex_patterns, ...) are
--    persisted as JSON-encoded TEXT. The repository (P2-2) owns serde so SQL
--    consumers never need to parse the blobs.
--
-- 2. watch_hits.dedup_key matches content_watch.dedup.compute_dedup_key():
--      source_key + ::id:topic_id|url:normalized_url + :: + rule_hash
--    A UNIQUE index makes upsert-on-conflict trivial.
--
-- 3. watch_hits.rule_id stores the rule_hash (16 hex chars), NOT a foreign key
--    to watch_rules.id. The dedup layer hashes the matcher set so renaming a
--    rule preserves dedup state. Tying watch_hits to a numeric rule pk would
--    defeat that. The repository can still join by hash when needed.
--
-- 4. All timestamps are stored as ISO-8601 TEXT for tz-aware round-trips.
--    SQLite treats DATETIME as a no-op storage class, so we use TEXT explicitly
--    to match the dataclass contract (datetime objects, never naive strings).
--
-- 5. Idempotency: every CREATE statement uses IF NOT EXISTS. Re-running this
--    migration on a database where the tables already exist is a no-op.

CREATE TABLE IF NOT EXISTS watch_rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  enabled INTEGER NOT NULL DEFAULT 1,
  source_expr TEXT NOT NULL,
  include_keywords TEXT NOT NULL DEFAULT '[]',
  exclude_keywords TEXT NOT NULL DEFAULT '[]',
  regex_patterns TEXT NOT NULL DEFAULT '[]',
  author_blacklist TEXT NOT NULL DEFAULT '[]',
  threshold REAL NOT NULL DEFAULT 1.0,
  weight REAL NOT NULL DEFAULT 1.0,
  rule_hash TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_watch_rules_enabled
  ON watch_rules(enabled)
  WHERE enabled = 1;

CREATE INDEX IF NOT EXISTS idx_watch_rules_rule_hash
  ON watch_rules(rule_hash);

CREATE TABLE IF NOT EXISTS watch_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  source_key TEXT NOT NULL,
  collector TEXT NOT NULL CHECK (collector IN ('api', 'gui')),
  fetched_count INTEGER NOT NULL DEFAULT 0,
  hit_count INTEGER NOT NULL DEFAULT 0,
  notify_count INTEGER NOT NULL DEFAULT 0,
  error TEXT
);

CREATE INDEX IF NOT EXISTS idx_watch_runs_source_run_at
  ON watch_runs(source_key, run_at DESC);

CREATE INDEX IF NOT EXISTS idx_watch_runs_run_at
  ON watch_runs(run_at DESC);

CREATE TABLE IF NOT EXISTS watch_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  topic_id INTEGER NOT NULL,
  source_key TEXT NOT NULL,
  title TEXT NOT NULL,
  url TEXT NOT NULL,
  url_normalized TEXT NOT NULL,
  author TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  excerpt TEXT NOT NULL DEFAULT '',
  matched_rules TEXT NOT NULL DEFAULT '[]',
  score REAL NOT NULL DEFAULT 0.0,
  first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (source_key, topic_id, url_normalized)
);

CREATE INDEX IF NOT EXISTS idx_watch_items_source_topic
  ON watch_items(source_key, topic_id);

CREATE INDEX IF NOT EXISTS idx_watch_items_last_seen
  ON watch_items(last_seen_at DESC);

CREATE TABLE IF NOT EXISTS watch_hits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id INTEGER NOT NULL,
  rule_id TEXT NOT NULL,
  dedup_key TEXT NOT NULL UNIQUE,
  first_seen_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'notified', 'skipped')),
  notified_at TEXT,
  score REAL NOT NULL DEFAULT 0.0,
  reasons TEXT NOT NULL DEFAULT '[]',
  FOREIGN KEY (item_id) REFERENCES watch_items(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_watch_hits_status_pending
  ON watch_hits(status)
  WHERE status = 'pending';

CREATE INDEX IF NOT EXISTS idx_watch_hits_item
  ON watch_hits(item_id);

CREATE INDEX IF NOT EXISTS idx_watch_hits_rule
  ON watch_hits(rule_id);

CREATE INDEX IF NOT EXISTS idx_watch_hits_last_seen
  ON watch_hits(last_seen_at DESC);
