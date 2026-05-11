-- Migration: 014_add_rule_notify_channels.sql
-- Description: Per-rule channel routing — stores a JSON list of channel names.

ALTER TABLE watch_rules ADD COLUMN notify_channels TEXT DEFAULT '[]';
