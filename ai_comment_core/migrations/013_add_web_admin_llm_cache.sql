-- Migration: 013_add_web_admin_llm_cache.sql
-- Description: LLM response cache for semantic judge (SHA256 key, TTL-based expiry).

CREATE TABLE IF NOT EXISTS web_admin_llm_cache (
  key TEXT PRIMARY KEY,
  response_json TEXT NOT NULL,
  prompt_tokens INTEGER,
  completion_tokens INTEGER,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
