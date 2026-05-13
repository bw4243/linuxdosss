/**
 * Hit types.
 */

export interface HitSummary {
  id: number;
  topic_id: number;
  title: string;
  source: string;
  matched_rules: string[];
  score: number;
  created_at: string;
  judge_status: string | null;
}

export interface HitDetail {
  id: number;
  topic_id: number;
  title: string;
  url: string;
  source: string;
  matched_rules: string[];
  reasons: string[];
  score: number;
  judge_status: string | null;
  feedback: string | null;
  push_history: PushHistoryEntry[];
  created_at: string;
}

export interface PushHistoryEntry {
  channel: string;
  pushed_at: string;
  status: string;
  error?: string;
}
