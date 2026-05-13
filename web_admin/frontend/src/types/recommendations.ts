/**
 * Recommendations types.
 */

export interface Recommendation {
  id: string;
  title: string;
  description: string;
  status: 'pending' | 'accepted' | 'dismissed';
  category: string;
  priority: string;
  created_at: string;
}

export interface RecommendationsListResponse {
  recommendations: Recommendation[];
  total: number;
  enabled: boolean;
}
