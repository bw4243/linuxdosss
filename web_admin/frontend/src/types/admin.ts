/**
 * Admin types: settings, audit, notifier.
 */

// --- Settings ---

export interface SettingItem {
  key: string;
  value: unknown;
  value_type: string;
  source: 'db' | 'env' | 'default';
  description: string;
  sensitive: boolean;
}

export interface SettingsListResponse {
  items: SettingItem[];
}

// --- Audit ---

export interface AuditEntry {
  id: number;
  timestamp: string;
  user: string | null;
  method: string;
  path: string;
  action: string | null;
  target_kind: string | null;
  target_id: string | null;
  status_code: number;
  request_id: string | null;
  detail?: string;
}

export interface AuditLogResponse {
  entries: AuditEntry[];
  total: number;
  limit: number;
  offset: number;
}

// --- Notifier ---

export interface NotifierChannel {
  name: string;
  enabled: boolean;
  available: boolean;
  config_summary: Record<string, unknown>;
}

export interface NotifierStatus {
  channels: NotifierChannel[];
}

export interface LLMMetricsBucket {
  bucket: string;
  calls: number;
  success_count: number;
  fail_count: number;
  total_tokens: number;
  avg_latency_ms: number;
  judge_count: number;
}

export interface LLMMetricsResponse {
  granularity: string;
  buckets: LLMMetricsBucket[];
  budget_remaining?: number | null;
}

export interface LLMRecentEntry {
  id: number;
  timestamp: string;
  backend: string;
  model: string;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  total_tokens?: number | null;
  latency_ms?: number | null;
  success: boolean;
  error_kind?: string | null;
  judge_count: number;
  batch_size: number;
}

export interface LLMRecentResponse {
  entries: LLMRecentEntry[];
}
