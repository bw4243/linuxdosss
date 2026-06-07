-- Migration: 023_add_watch_tuning.sql
-- Description: Semi-automatic watch tuning suggestions and audit records.

CREATE TABLE IF NOT EXISTS watch_tuning_suggestions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  rule_name TEXT NOT NULL,
  rule_hash TEXT,
  suggestion_type TEXT NOT NULL CHECK (suggestion_type IN (
    'add_keyword',
    'add_phrase_or_regex',
    'adjust_llm_prompt',
    'adjust_threshold',
    'add_exclude_keyword'
  )),
  proposed_change TEXT NOT NULL,
  evidence_observation_ids TEXT NOT NULL DEFAULT '[]',
  reason TEXT NOT NULL,
  expected_benefit TEXT NOT NULL,
  potential_risk TEXT NOT NULL,
  risk_level TEXT NOT NULL CHECK (risk_level IN ('low','medium','high')),
  can_apply INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN (
    'pending',
    'validated',
    'applied',
    'rejected',
    'rolled_back'
  )),
  validation_summary TEXT,
  applied_rule_version_id INTEGER,
  previous_rule_payload TEXT,
  new_rule_payload TEXT,
  resolved_at TEXT,
  resolved_by TEXT,
  dedup_signature TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_watch_tuning_suggestions_dedup
  ON watch_tuning_suggestions(dedup_signature, status)
  WHERE status IN ('pending', 'validated');

CREATE INDEX IF NOT EXISTS idx_watch_tuning_suggestions_rule_status
  ON watch_tuning_suggestions(rule_name, status, created_at DESC);

CREATE TABLE IF NOT EXISTS watch_tuning_audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  user TEXT NOT NULL,
  action TEXT NOT NULL CHECK (action IN ('validate','apply','reject','rollback')),
  rule_name TEXT NOT NULL,
  suggestion_id INTEGER,
  previous_rule_hash TEXT,
  new_rule_hash TEXT,
  validation_summary TEXT,
  previous_rule_payload TEXT,
  new_rule_payload TEXT
);

CREATE INDEX IF NOT EXISTS idx_watch_tuning_audit_rule_created
  ON watch_tuning_audit(rule_name, created_at DESC);
