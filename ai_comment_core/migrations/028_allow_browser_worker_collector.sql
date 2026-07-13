-- Migration: 028_allow_browser_worker_collector.sql
-- Description: Allow collector kind 'browser_worker' on watch_runs and cdkey_runs.
--
-- SQLite cannot ALTER CHECK constraints in place, so both tables are rebuilt.
-- Existing rows with collector IN ('api','gui') remain valid and are copied.

CREATE TABLE watch_runs_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  source_key TEXT NOT NULL,
  collector TEXT NOT NULL CHECK (collector IN ('api', 'gui', 'browser_worker')),
  fetched_count INTEGER NOT NULL DEFAULT 0,
  hit_count INTEGER NOT NULL DEFAULT 0,
  notify_count INTEGER NOT NULL DEFAULT 0,
  error TEXT
);

INSERT INTO watch_runs_new (
  id, run_at, source_key, collector, fetched_count, hit_count, notify_count, error
)
SELECT
  id, run_at, source_key, collector, fetched_count, hit_count, notify_count, error
FROM watch_runs;

DROP TABLE watch_runs;

ALTER TABLE watch_runs_new RENAME TO watch_runs;

CREATE INDEX IF NOT EXISTS idx_watch_runs_source_run_at
  ON watch_runs(source_key, run_at DESC);

CREATE INDEX IF NOT EXISTS idx_watch_runs_run_at
  ON watch_runs(run_at DESC);

CREATE TABLE cdkey_runs_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  task_key TEXT NOT NULL,
  source_key TEXT NOT NULL,
  collector TEXT NOT NULL CHECK (collector IN ('api', 'gui', 'browser_worker')),
  fetched_count INTEGER NOT NULL DEFAULT 0,
  candidate_count INTEGER NOT NULL DEFAULT 0,
  detected_count INTEGER NOT NULL DEFAULT 0,
  pushed_count INTEGER NOT NULL DEFAULT 0,
  claimed_count INTEGER NOT NULL DEFAULT 0,
  error TEXT
);

INSERT INTO cdkey_runs_new (
  id, run_at, task_key, source_key, collector, fetched_count,
  candidate_count, detected_count, pushed_count, claimed_count, error
)
SELECT
  id, run_at, task_key, source_key, collector, fetched_count,
  candidate_count, detected_count, pushed_count, claimed_count, error
FROM cdkey_runs;

DROP TABLE cdkey_runs;

ALTER TABLE cdkey_runs_new RENAME TO cdkey_runs;

CREATE INDEX IF NOT EXISTS idx_cdkey_runs_task_source_run_at
  ON cdkey_runs(task_key, source_key, run_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_runs_run_at
  ON cdkey_runs(run_at DESC);
