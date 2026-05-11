-- Rollback for 011_add_web_admin_push_log.sql.

DROP INDEX IF EXISTS idx_web_admin_push_log_channel;
DROP INDEX IF EXISTS idx_web_admin_push_log_timestamp;
DROP TABLE IF EXISTS web_admin_push_log;
