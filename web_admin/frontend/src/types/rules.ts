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
  version: number;
  created_at: string;
  author?: string;
  comment?: string;
}

export interface RuleVersionDiff {
  version_id: number;
  diff: string;
  previous_version_id?: number;
}

