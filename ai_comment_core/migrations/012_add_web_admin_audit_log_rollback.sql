-- Rollback for 012_add_web_admin_audit_log.sql.

DROP INDEX IF EXISTS idx_web_admin_audit_log_target;
DROP INDEX IF EXISTS idx_web_admin_audit_log_user;
DROP INDEX IF EXISTS idx_web_admin_audit_log_timestamp;
DROP TABLE IF EXISTS web_admin_audit_log;
