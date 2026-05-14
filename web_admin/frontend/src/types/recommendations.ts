/**
 * Recommendations types.
 */

export interface Recommendation {
  id: number;
  suggested_name: string;
  payload_json: string;
  rationale: string;
  status: 'pending' | 'accepted' | 'dismissed';
  evidence_json: string;
  created_at: string;
  resolved_at?: string | null;
  resolved_by?: string | null;
  accepted_rule_name?: string | null;
}

export interface RecommendationsListResponse {
  items: Recommendation[];
  enabled: boolean;
}
