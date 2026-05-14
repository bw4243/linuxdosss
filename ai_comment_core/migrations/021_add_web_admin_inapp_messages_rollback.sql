-- Rollback: 021_add_web_admin_inapp_messages_rollback.sql

DROP INDEX IF EXISTS idx_inapp_messages_user_read;
DROP INDEX IF EXISTS idx_inapp_messages_created;
DROP TABLE IF EXISTS web_admin_inapp_messages;
