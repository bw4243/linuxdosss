-- Rollback for 010_add_hit_judge_status_and_feedback.sql.
--
-- SQLite cannot drop columns easily without table rewrite. Rollback
-- only drops the new feedback table.  judge_status columns will be
-- orphaned on rollback but they are nullable so coexist harmlessly
-- with older code paths.

DROP INDEX IF EXISTS idx_web_admin_hit_feedback_hit;
DROP TABLE IF EXISTS web_admin_hit_feedback;
