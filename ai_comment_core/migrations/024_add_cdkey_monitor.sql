-- Migration: 024_add_cdkey_monitor.sql
-- Description: CDKey monitor settings, detections, and run history.

CREATE TABLE IF NOT EXISTS cdkey_settings (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  enabled INTEGER NOT NULL DEFAULT 0,
  sources TEXT NOT NULL DEFAULT 'latest',
  scan_interval_minutes INTEGER NOT NULL DEFAULT 2,
  mode TEXT NOT NULL DEFAULT 'push_only' CHECK (mode IN ('push_only', 'auto_claim')),
  claim_delay_seconds_min INTEGER NOT NULL DEFAULT 3,
  claim_delay_seconds_max INTEGER NOT NULL DEFAULT 9,
  daily_claim_limit INTEGER NOT NULL DEFAULT 5,
  claim_failure_cooldown_minutes INTEGER NOT NULL DEFAULT 60,
  dedup_cooldown_hours INTEGER NOT NULL DEFAULT 24,
  risk_acknowledged INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cdkey_detections (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  receive_uuid TEXT NOT NULL UNIQUE,
  receive_url TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  topic_url TEXT NOT NULL,
  topic_title TEXT NOT NULL,
  source_key TEXT NOT NULL,
  found_in TEXT NOT NULL CHECK (found_in IN ('title','excerpt','body','reply','href')),
  first_seen_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  push_status TEXT NOT NULL DEFAULT 'pending' CHECK (push_status IN ('pending','pushed','push_failed','handled')),
  pushed_at TEXT,
  claim_status TEXT NOT NULL DEFAULT 'not_attempted' CHECK (claim_status IN (
    'not_attempted',
    'claim_pending',
    'claimed',
    'claim_failed',
    'expired_or_unavailable',
    'duplicate_or_already_claimed',
    'blocked_by_risk_control'
  )),
  claim_attempted_at TEXT,
  claim_result_summary TEXT,
  error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cdkey_detections_last_seen
  ON cdkey_detections(last_seen_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_detections_push_status
  ON cdkey_detections(push_status, last_seen_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_detections_claim_status
  ON cdkey_detections(claim_status, last_seen_at DESC);

CREATE TABLE IF NOT EXISTS cdkey_manual_claim_queue (
  detection_id INTEGER PRIMARY KEY,
  queued_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cdkey_manual_claim_queue_queued_at
  ON cdkey_manual_claim_queue(queued_at);

CREATE TABLE IF NOT EXISTS cdkey_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  task_key TEXT NOT NULL,
  source_key TEXT NOT NULL,
  collector TEXT NOT NULL CHECK (collector IN ('api', 'gui')),
  fetched_count INTEGER NOT NULL DEFAULT 0,
  candidate_count INTEGER NOT NULL DEFAULT 0,
  detected_count INTEGER NOT NULL DEFAULT 0,
  pushed_count INTEGER NOT NULL DEFAULT 0,
  claimed_count INTEGER NOT NULL DEFAULT 0,
  error TEXT
);

CREATE INDEX IF NOT EXISTS idx_cdkey_runs_task_source_run_at
  ON cdkey_runs(task_key, source_key, run_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_runs_run_at
  ON cdkey_runs(run_at DESC);
