-- Rollback for 009_add_web_admin_llm_telemetry.sql.

DROP INDEX IF EXISTS idx_web_admin_llm_telemetry_timestamp;
DROP TABLE IF EXISTS web_admin_llm_telemetry;
