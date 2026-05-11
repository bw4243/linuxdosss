-- Rollback for 016_add_web_admin_sessions.sql.

DROP INDEX IF EXISTS idx_web_admin_sessions_user;
DROP INDEX IF EXISTS idx_web_admin_sessions_hash;
DROP TABLE IF EXISTS web_admin_sessions;
