-- Rollback: 023_add_watch_tuning.sql

DROP INDEX IF EXISTS idx_watch_tuning_audit_rule_created;
DROP TABLE IF EXISTS watch_tuning_audit;

DROP INDEX IF EXISTS idx_watch_tuning_suggestions_rule_status;
DROP INDEX IF EXISTS idx_watch_tuning_suggestions_dedup;
DROP TABLE IF EXISTS watch_tuning_suggestions;
