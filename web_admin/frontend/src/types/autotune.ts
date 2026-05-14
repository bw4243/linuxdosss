/**
 * Autotune types.
 */

export interface AutotuneSuggestion {
  id: number;
  rule_name: string;
  action: string;
  current_value: string;
  suggested_value: string;
  evidence_hit_ids: number[];
  metrics: Record<string, unknown>;
  status: 'pending' | 'applied' | 'rejected';
  created_at: string;
  resolved_at?: string | null;
  resolved_by?: string | null;
  applied_rule_version_id?: number | null;
}

export interface AutotuneListResponse {
  items: AutotuneSuggestion[];
  enabled: boolean;
}
