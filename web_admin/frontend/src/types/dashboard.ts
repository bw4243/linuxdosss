/**
 * Dashboard & Watch status types.
 */

export interface DashboardData {
  rules_count: number;
  hits_today: number;
  pushes_today: number;
  sources_count: number;
  running_experiments: number;
  pending_experiments_drafts?: number;
}

export interface WatchStatus {
  running: boolean;
  last_scan_at: string | null;
  last_push_at: string | null;
  last_error: string | null;
  scan_count: number;
  push_count: number;
  started_at?: string | null;
  uptime_seconds?: number;
}

export interface LogEntry {
  timestamp: string;
  level: string;
  message: string;
  logger: string;
}

export interface SourceHealth {
  source_key: string;
  name?: string;
  status: 'ok' | 'error' | 'disabled' | 'never_run';
  last_run_at: string | null;
  last_error: string | null;
  enabled: boolean;
}
