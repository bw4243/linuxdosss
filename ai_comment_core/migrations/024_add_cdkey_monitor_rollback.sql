-- Rollback: 024_add_cdkey_monitor.sql

DROP INDEX IF EXISTS idx_cdkey_runs_run_at;
DROP INDEX IF EXISTS idx_cdkey_runs_task_source_run_at;
DROP TABLE IF EXISTS cdkey_runs;

DROP INDEX IF EXISTS idx_cdkey_detections_claim_status;
DROP INDEX IF EXISTS idx_cdkey_detections_push_status;
DROP INDEX IF EXISTS idx_cdkey_detections_last_seen;
DROP TABLE IF EXISTS cdkey_detections;

DROP INDEX IF EXISTS idx_cdkey_manual_claim_queue_queued_at;
DROP TABLE IF EXISTS cdkey_manual_claim_queue;

DROP TABLE IF EXISTS cdkey_settings;
