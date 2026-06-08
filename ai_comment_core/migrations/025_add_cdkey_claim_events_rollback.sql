-- Rollback: 025_add_cdkey_claim_events.sql

DROP INDEX IF EXISTS idx_cdkey_claim_events_detection;
DROP INDEX IF EXISTS idx_cdkey_claim_events_event_at;
DROP TABLE IF EXISTS cdkey_claim_events;
