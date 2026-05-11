-- Migration: 017_add_web_admin_autotune_suggestions.sql
-- Description: Autotune suggestions table for feedback-driven rule tuning.

CREATE TABLE IF NOT EXISTS web_admin_autotune_suggestions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rule_name TEXT NOT NULL,
  action TEXT NOT NULL CHECK (action IN ('raise_threshold','lower_threshold','add_exclude_keyword')),
  current_value TEXT NOT NULL,
  suggested_value TEXT NOT NULL,
  evidence_hit_ids TEXT NOT NULL,
  metrics TEXT NOT NULL,
  created_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','applied','rejected')),
  resolved_at TEXT,
  resolved_by TEXT,
  applied_rule_version_id INTEGER
);

CREATE INDEX IF NOT EXISTS idx_autotune_rule_status ON web_admin_autotune_suggestions(rule_name, status);
CREATE INDEX IF NOT EXISTS idx_autotune_status_created ON web_admin_autotune_suggestions(status, created_at);
