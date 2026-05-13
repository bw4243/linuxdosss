/**
 * Dashboard & Watch status types.
 */

export interface DashboardData {
  watch: {
    running: boolean;
    uptime_seconds: number | null;
    last_scan_at: string | null;
    last_error: string | null;
  };
  rules: {
    total: number;
    enabled: number;
    disabled: number;
    llm_first_rules_active: number;
  };
  sources: {
    total: number;
    enabled: number;
    with_errors: number;
  };
  hits: {
    today: number;
    this_week: number;
    total: number;
  };
  pushes: {
    today: number;
    this_week: number;
    total: number;
    failed: number;
  };
  llm: {
    calls_today: number;
    tokens_today: number;
    cache_hit_rate: number;
    budget_remaining: number | null;
  };
  running_experiments: number;
  pending_experiments_drafts?: number;
}

export interface WatchStatus {
  running: boolean;
  current_source: string | null;
  hits_total: number;
  pending_count: number;
  last_scan_at: string | null;
  last_error: string | null;
}

export interface LogEntry {
  timestamp: string;
  level: string;
  message: string;
  logger?: string;
}

export interface SourceHealth {
  raw: string;
  key: string;
  type: string;
  value: string | null;
  enabled: boolean;
  interval_minutes: number | null;
  last_run_at: string | null;
  last_error: string | null;
  health_status: 'ok' | 'error' | 'disabled' | 'never_run' | string;
}
