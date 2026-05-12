-- Migration: 020_add_watch_rule_llm_first.sql
-- Description: Add llm_first matching mode fields to watch_rules.
-- Created: 2026-05-12

ALTER TABLE watch_rules ADD COLUMN matching_mode TEXT NOT NULL DEFAULT 'keyword';
ALTER TABLE watch_rules ADD COLUMN llm_prompt TEXT DEFAULT NULL;
ALTER TABLE watch_rules ADD COLUMN llm_must_match_keywords INTEGER NOT NULL DEFAULT 0;
