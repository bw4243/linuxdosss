-- Rollback: 028_allow_browser_worker_collector.sql
-- Description: Restore collector CHECK to ('api','gui') only.
--
-- Rows with collector='browser_worker' cannot be preserved under the old
-- constraint and are deleted before rebuild.

DELETE FROM watch_runs WHERE collector = 'browser_worker';
DELETE FROM cdkey_runs WHERE collector = 'browser_worker';

CREATE TABLE watch_runs_rollback_tmp (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  source_key TEXT NOT NULL,
  collector TEXT NOT NULL CHECK (collector IN ('api', 'gui')),
  fetched_count INTEGER NOT NULL DEFAULT 0,
  hit_count INTEGER NOT NULL DEFAULT 0,
  notify_count INTEGER NOT NULL DEFAULT 0,
  error TEXT
);

INSERT INTO watch_runs_rollback_tmp (
  id, run_at, source_key, collector, fetched_count, hit_count, notify_count, error
)
SELECT
  id, run_at, source_key, collector, fetched_count, hit_count, notify_count, error
FROM watch_runs;

DROP TABLE watch_runs;

ALTER TABLE watch_runs_rollback_tmp RENAME TO watch_runs;

CREATE INDEX IF NOT EXISTS idx_watch_runs_source_run_at
  ON watch_runs(source_key, run_at DESC);

CREATE INDEX IF NOT EXISTS idx_watch_runs_run_at
  ON watch_runs(run_at DESC);

CREATE TABLE cdkey_runs_rollback_tmp (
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

INSERT INTO cdkey_runs_rollback_tmp (
  id, run_at, task_key, source_key, collector, fetched_count,
  candidate_count, detected_count, pushed_count, claimed_count, error
)
SELECT
  id, run_at, task_key, source_key, collector, fetched_count,
  candidate_count, detected_count, pushed_count, claimed_count, error
FROM cdkey_runs;

DROP TABLE cdkey_runs;

ALTER TABLE cdkey_runs_rollback_tmp RENAME TO cdkey_runs;

CREATE INDEX IF NOT EXISTS idx_cdkey_runs_task_source_run_at
  ON cdkey_runs(task_key, source_key, run_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_runs_run_at
  ON cdkey_runs(run_at DESC);
