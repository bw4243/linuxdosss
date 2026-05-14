/**
 * Experiments types.
 */

export type ExperimentStatus = 'draft' | 'running' | 'stopped' | 'adopted_a' | 'adopted_b' | 'discarded';

export interface Experiment {
  id: number;
  name: string;
  rule_name: string;
  variant_a_payload: string;
  variant_b_payload: string;
  traffic_split: number;
  status: ExperimentStatus;
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
  winner: 'a' | 'b' | null;
  adopted_rule_name: string | null;
  notes: string | null;
}

export interface ExperimentMetrics {
  variant_a: VariantMetrics;
  variant_b: VariantMetrics;
  sample_size_sufficient: boolean;
}

export interface VariantMetrics {
  exposures: number;
  hits: number;
  feedback_good: number;
  feedback_bad: number;
  feedback_skip: number;
  precision: number;
  hit_rate: number;
}

export interface ExperimentSummary {
  id: number;
  name: string;
  rule_name: string;
  status: ExperimentStatus;
  traffic_split: number;
  started_at: string | null;
  ended_at: string | null;
  winner: 'a' | 'b' | null;
  notes: string | null;
  variant_a: VariantMetrics;
  variant_b: VariantMetrics;
  sample_size_sufficient: boolean;
  leading_variant: 'a' | 'b' | null;
  lead_reason: string;
  precision_delta: number;
  hit_rate_delta: number;
  warnings: string[];
}

export interface AdoptPreview {
  summary: ExperimentSummary;
  selected_variant: 'a' | 'b';
  selected_payload_parsed: Record<string, unknown>;
  live_rule_name: string;
  fields_that_will_change: Record<string, { from: unknown; to: unknown }>;
  warnings: string[];
}

export interface ExperimentsListResponse {
  items: Experiment[];
  enabled: boolean;
}

export interface CreateExperimentBody {
  name: string;
  rule_name: string;
  variant_a_label: string;
  variant_b_label: string;
  variant_a_config: Record<string, unknown>;
  variant_b_config: Record<string, unknown>;
}
