-- Rollback: 020_add_watch_rule_llm_first_rollback.sql
-- Note: SQLite does not support DROP COLUMN before 3.35.0.
-- For older versions, recreate the table without the columns.

ALTER TABLE watch_rules DROP COLUMN matching_mode;
ALTER TABLE watch_rules DROP COLUMN llm_prompt;
ALTER TABLE watch_rules DROP COLUMN llm_must_match_keywords;
