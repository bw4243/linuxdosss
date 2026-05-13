/**
 * Autotune types.
 */

export interface AutotuneSuggestion {
  id: string;
  rule: string;
  status: 'pending' | 'applied' | 'rejected';
  description: string;
  impact: string;
  changes: Record<string, unknown>;
  created_at: string;
}

export interface AutotuneListResponse {
  suggestions: AutotuneSuggestion[];
  enabled: boolean;
}
