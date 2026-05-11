-- Migration: 015_add_token_version.sql
-- Description: Add token_version column to users table for JWT revocation.
--
-- token_version is incremented on password change or forced logout;
-- access tokens carrying a lower tv claim are rejected without DB
-- session lookup (hot-path stays stateless).
--
-- NOTE: On a fresh DB the users table is created by _ensure_users_table
-- (which already includes token_version). This ALTER only applies to
-- existing databases being upgraded. The migration runner tolerates
-- "duplicate column name" errors for ALTER TABLE ADD COLUMN.

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer',
    created_at TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    token_version INTEGER NOT NULL DEFAULT 0
);

ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0;
