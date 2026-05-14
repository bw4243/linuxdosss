-- Migration: 021_add_web_admin_inapp_messages.sql
-- Description: In-app message center for Web Admin notifications.

CREATE TABLE IF NOT EXISTS web_admin_inapp_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user TEXT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'hit',
    link TEXT,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    read_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_inapp_messages_user_read
    ON web_admin_inapp_messages(user, is_read);

CREATE INDEX IF NOT EXISTS idx_inapp_messages_created
    ON web_admin_inapp_messages(created_at);
