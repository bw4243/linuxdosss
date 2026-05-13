/**
 * Source types for the sources management page.
 */

export interface WatchSource {
  raw: string;
  key: string;
  type: string;
  value: string | null;
  enabled: boolean;
  interval_minutes: number | null;
}

export interface SourcesPayload {
  schema_version: number;
  raw: string;
  normalized: string[];
  sources: WatchSource[];
}

export interface SourcePatchBody {
  enabled?: boolean;
  interval_minutes?: number;
}
