-- Migration: 016_add_web_admin_sessions.sql
-- Description: Multi-device refresh token sessions for Web Admin JWT auth.

CREATE TABLE IF NOT EXISTS web_admin_sessions (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    refresh_token_hash TEXT NOT NULL UNIQUE,
    device_label TEXT,
    created_at TEXT NOT NULL,
    last_used_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    rotated_from TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_web_admin_sessions_user
    ON web_admin_sessions(user_id, revoked_at, expires_at);

CREATE INDEX IF NOT EXISTS idx_web_admin_sessions_hash
    ON web_admin_sessions(refresh_token_hash);
