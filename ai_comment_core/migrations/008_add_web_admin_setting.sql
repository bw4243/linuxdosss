-- Migration: 008_add_web_admin_setting.sql
-- Description: Hot-updatable Web Admin settings (overrides env defaults).
--
-- Previously the Web Admin process required env edits and restart to
-- change any watch / LLM / publisher tuning parameter. This table is
-- the durable override layer. The in-process settings service merges
-- DB rows over env vars over hardcoded defaults, and writes here
-- trigger runtime subscribers to rebuild with the new values without
-- restarting the process.

CREATE TABLE IF NOT EXISTS web_admin_setting (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  value_type TEXT NOT NULL CHECK (value_type IN ('int', 'float', 'str', 'bool', 'json')),
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_by TEXT
);
