-- Rollback: 017_add_web_admin_autotune_suggestions_rollback.sql
DROP INDEX IF EXISTS idx_autotune_status_created;
DROP INDEX IF EXISTS idx_autotune_rule_status;
DROP TABLE IF EXISTS web_admin_autotune_suggestions;
