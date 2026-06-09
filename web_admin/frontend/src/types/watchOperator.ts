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
