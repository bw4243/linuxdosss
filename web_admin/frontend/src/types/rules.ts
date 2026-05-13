/**
 * Watch rule types.
 */

export interface WatchRule {
  name: string;
  enabled: boolean;
  matching_mode: string;
  include_keywords: string[];
  exclude_keywords: string[];
  threshold?: number;
  description?: string;
}
