-- Migration: 018_add_web_admin_rule_recommendations.sql
-- Description: Rule recommendation table for AI-driven new rule suggestions.

CREATE TABLE web_admin_rule_recommendations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  suggested_name TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  rationale TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','accepted','dismissed','expired')),
  evidence_json TEXT NOT NULL,
  resolved_at TEXT,
  resolved_by TEXT,
  accepted_rule_name TEXT,
  dedup_signature TEXT NOT NULL
);

CREATE INDEX idx_rule_recommendations_status_created ON web_admin_rule_recommendations(status, created_at DESC);
CREATE INDEX idx_rule_recommendations_signature ON web_admin_rule_recommendations(dedup_signature);
