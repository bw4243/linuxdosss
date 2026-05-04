-- Rollback for 006_add_watch_tables.sql.
-- Drops the four watch-mode tables in reverse-dependency order.
-- Indexes are dropped automatically when their parent table is dropped.

DROP TABLE IF EXISTS watch_hits;
DROP TABLE IF EXISTS watch_items;
DROP TABLE IF EXISTS watch_runs;
DROP TABLE IF EXISTS watch_rules;
