-- Migration: 012_add_web_admin_audit_log.sql
-- Description: Tamper-evident audit log for all write operations.
--
-- The audit middleware records one row per non-readonly HTTP request
-- (POST / PUT / PATCH / DELETE) that targets admin or watch routers.
-- Read-only requests (GET / HEAD / OPTIONS) and health pings are
-- excluded to keep the table focused on operator actions.

CREATE TABLE IF NOT EXISTS web_admin_audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  user TEXT,
  role TEXT,
  method TEXT NOT NULL,
  path TEXT NOT NULL,
  target_kind TEXT,
  target_id TEXT,
  action TEXT,
  before TEXT,
  after TEXT,
  status_code INTEGER NOT NULL,
  payload TEXT,
  request_id TEXT
);

CREATE INDEX IF NOT EXISTS idx_web_admin_audit_log_timestamp
  ON web_admin_audit_log(timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_web_admin_audit_log_user
  ON web_admin_audit_log(user, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_web_admin_audit_log_target
  ON web_admin_audit_log(target_kind, timestamp DESC);
