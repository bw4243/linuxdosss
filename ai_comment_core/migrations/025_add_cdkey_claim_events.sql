-- Migration: 025_add_cdkey_claim_events.sql
-- Description: Persist CDKey claim lifecycle events for operator diagnostics.

CREATE TABLE IF NOT EXISTS cdkey_claim_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_at TEXT NOT NULL,
  detection_id INTEGER,
  event_type TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'auto' CHECK (source IN ('auto','manual','system')),
  status TEXT,
  summary TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cdkey_claim_events_event_at
  ON cdkey_claim_events(event_at DESC);

CREATE INDEX IF NOT EXISTS idx_cdkey_claim_events_detection
  ON cdkey_claim_events(detection_id, event_at DESC);
