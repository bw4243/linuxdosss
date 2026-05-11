-- Migration: 009_add_web_admin_llm_telemetry.sql
-- Description: Per-call LLM telemetry for /watch/llm/metrics dashboards.
--
-- Each batch judge invocation appends one row. The dashboard rolls
-- this up by time bucket. Raw rows are also exposed via
-- /watch/llm/recent for incident diagnosis.

CREATE TABLE IF NOT EXISTS web_admin_llm_telemetry (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  backend TEXT NOT NULL,
  model TEXT NOT NULL,
  prompt_tokens INTEGER,
  completion_tokens INTEGER,
  total_tokens INTEGER,
  latency_ms INTEGER,
  success INTEGER NOT NULL DEFAULT 0,
  error_kind TEXT,
  judge_count INTEGER NOT NULL DEFAULT 0,
  batch_size INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_web_admin_llm_telemetry_timestamp
  ON web_admin_llm_telemetry(timestamp DESC);
