-- Rollback for 022_add_watch_eval_observations.sql.

DROP INDEX IF EXISTS idx_watch_eval_feedback_observation;
DROP TABLE IF EXISTS watch_eval_feedback;
DROP INDEX IF EXISTS idx_watch_eval_observations_rule;
DROP INDEX IF EXISTS idx_watch_eval_observations_source_stage;
DROP INDEX IF EXISTS idx_watch_eval_observations_created;
DROP TABLE IF EXISTS watch_eval_observations;
