/**
 * Hit types.
 */

export interface HitSummary {
  id: number;
  rule_name: string;
  topic_id: number;
  source_key: string;
  title: string;
  first_seen_at: string;
  last_seen_at: string;
  status: string;
  score: number;
  judge_status: string | null;
}

export interface HitDetail {
  id: number;
  rule_name: string;
  rule_hash: string;
  topic_id: number;
  source_key: string;
  title: string;
  url: string;
  author: string;
  excerpt: string;
  first_seen_at: string;
  last_seen_at: string;
  status: string;
  notified_at: string | null;
  score: number;
  reasons: string[];
  judge_status: string | null;
  judge_confidence: number | null;
  judge_reason: string | null;
  item: Record<string, unknown>;
  push_history: PushHistoryEntry[];
  feedback: FeedbackEntry[];
}

export interface PushHistoryEntry {
  id?: number;
  timestamp?: string;
  pushed_at?: string;
  hit_id?: number | null;
  channel: string;
  status: string;
  attempts?: number;
  error?: string | null;
  payload_title?: string | null;
  request_id?: string | null;
}

export interface FeedbackEntry {
  hit_id: number;
  user: string;
  label: string;
  note: string | null;
  created_at?: string | null;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export type PaginatedHits = PaginatedResponse<HitSummary>;
