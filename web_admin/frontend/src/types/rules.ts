/**
 * Watch rule types.
 */

export interface WatchRule {
  name: string;
  enabled: boolean;
  matching_mode: string;
  include_keywords: string[];
  exclude_keywords: string[];
  regex_patterns: string[];
  author_blacklist: string[];
  threshold?: number;
  description?: string;
  source_expr?: string;
  weight?: number;
  llm_prompt?: string;
  llm_must_match_keywords?: boolean;
}

export interface RuleCreateBody {
  name: string;
  enabled: boolean;
  matching_mode: string;
  include_keywords: string[];
  exclude_keywords: string[];
  regex_patterns?: string[];
  author_blacklist?: string[];
  threshold?: number;
  description?: string;
  source_expr?: string;
  weight?: number;
  llm_prompt?: string;
  llm_must_match_keywords?: boolean;
}

export interface RuleUpdateBody {
  enabled?: boolean;
  matching_mode?: string;
  include_keywords?: string[];
  exclude_keywords?: string[];
  regex_patterns?: string[];
  author_blacklist?: string[];
  threshold?: number;
  description?: string;
  source_expr?: string;
  weight?: number;
  llm_prompt?: string;
  llm_must_match_keywords?: boolean;
  new_name?: string;
}

export interface RuleVersion {
  id: number;
  rule_name: string;
  event: string;
  created_at: string;
  hits_total: number;
  pending_count: number;
  notified_count: number;
  skipped_count: number;
  last_seen_at: string | null;
}

export interface RuleVersionDiff {
  version_id: number;
  against: string;
  changed_fields: string[];
  tuple_changes: Record<string, unknown>;
  added_keywords: string[];
  removed_keywords: string[];
  before: Record<string, unknown>;
  after: Record<string, unknown>;
}
