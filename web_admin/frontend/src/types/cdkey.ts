export interface CDKeySettings {
  enabled: boolean;
  sources: string;
  scan_interval_minutes: number;
  mode: 'push_only' | 'auto_claim';
  claim_delay_seconds_min: number;
  claim_delay_seconds_max: number;
  claim_failure_cooldown_minutes: number;
  daily_claim_limit: number;
  dedup_cooldown_hours: number;
  risk_acknowledged: boolean;
  configured_interval_minutes: number;
  global_scan_interval_minutes: number;
  effective_min_interval_minutes: number;
  bounded_by_global_scan: boolean;
  cadence_note: string;
}

export type CDKeySettingsUpdate = Partial<CDKeySettings>;

export interface CDKeyDetection {
  id: number;
  receive_uuid: string;
  receive_url: string;
  topic_id: number;
  topic_url: string;
  topic_title: string;
  source_key: string;
  found_in: string;
  first_seen_at: string;
  last_seen_at: string;
  push_status: string;
  pushed_at: string | null;
  claim_status: string;
  claim_attempted_at: string | null;
  claim_result_summary: string | null;
  error: string | null;
}

export interface CDKeyHistoryResponse {
  items: CDKeyDetection[];
  offset: number;
  limit: number;
}

export interface CDKeyRun {
  run_at: string;
  task_key: string;
  source_key: string;
  collector: string;
  fetched_count: number;
  candidate_count: number;
  detected_count: number;
  pushed_count: number;
  claimed_count: number;
  error: string | null;
}

export interface CDKeyClaimEvent {
  id: number;
  event_at: string;
  detection_id: number | null;
  event_type: string;
  source: string;
  status: string | null;
  summary: string | null;
  receive_uuid: string | null;
  receive_url: string | null;
  topic_title: string | null;
  topic_url: string | null;
}

export interface CDKeyGateSummary {
  decision: 'go' | 'no_go';
  has_live_har: boolean;
  auto_claim_default_enabled: boolean;
}

export interface CDKeyHealthSummary {
  severity: 'ok' | 'info' | 'warning' | 'error' | string;
  warnings: string[];
}

export interface CDKeySummary {
  manual_claim_queue_count: number;
  manual_claim_ready: boolean;
  manual_claim_blockers: string[];
  detections_total: number;
  push_failed_count: number;
  claim_failed_count: number;
  risk_blocked_count: number;
  latest_scan_error: string | null;
  latest_claim_event: CDKeyClaimEvent | null;
  gate: CDKeyGateSummary;
  health?: CDKeyHealthSummary;
}

export interface OperatorEvent {
  id: string;
  at: string;
  kind: string;
  source_key: string | null;
  status: 'ok' | 'warning' | 'error' | 'blocked' | 'unknown';
  title: string;
  detail: string;
  target_type: string;
  target_id: number | string | null;
  url: string | null;
}

export interface OperatorEventsResponse {
  items: OperatorEvent[];
}

export interface KeywordFeedbackSummary {
  good: number;
  bad: number;
  unreviewed: number;
  unreviewed_hits: Array<{
    id: number;
    rule_name: string;
    topic_id: number;
    source_key: string;
    title: string;
    last_seen_at: string;
    judge_status: string | null;
  }>;
  false_negative_candidates: Array<{
    id: number;
    created_at: string;
    source_key: string;
    topic_id: number;
    title: string;
    stage: string;
    disposition: string;
    rule_name: string | null;
    semantic_status: string | null;
  }>;
}
