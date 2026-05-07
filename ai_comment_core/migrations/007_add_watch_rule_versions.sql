-- Migration: 007_add_watch_rule_versions.sql
-- Description: Persist watch rule history snapshots for rollback / compare.

CREATE TABLE IF NOT EXISTS watch_rule_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rule_name TEXT NOT NULL,
  event TEXT NOT NULL CHECK (event IN ('save', 'delete', 'rollback')),
  snapshot TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_watch_rule_versions_rule_name_created
  ON watch_rule_versions(rule_name, created_at DESC, id DESC);
