-- Rollback: 018_add_web_admin_rule_recommendations_rollback.sql
DROP INDEX IF EXISTS idx_rule_recommendations_signature;
DROP INDEX IF EXISTS idx_rule_recommendations_status_created;
DROP TABLE IF EXISTS web_admin_rule_recommendations;
