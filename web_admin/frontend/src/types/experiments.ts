/**
 * Experiments types.
 */

export type ExperimentStatus = 'draft' | 'running' | 'stopped' | 'adopted' | 'discarded';

export interface Experiment {
  id: string;
  name: string;
  rule_name: string;
  status: ExperimentStatus;
  variant_a_label: string;
  variant_b_label: string;
  created_at: string;
  started_at: string | null;
  stopped_at: string | null;
}

export interface ExperimentMetrics {
  variant_a: VariantMetrics;
  variant_b: VariantMetrics;
}

export interface VariantMetrics {
  hits: number;
  precision: number;
  recall: number;
  avg_latency_ms: number;
  error_rate: number;
}

export interface ExperimentSummary {
  id: string;
  name: string;
  status: ExperimentStatus;
  winner: 'a' | 'b' | null;
  confidence: number;
  metrics: ExperimentMetrics;
  duration_hours: number;
}

export interface AdoptPreview {
  variant: 'a' | 'b';
  fields_that_will_change: Record<string, { from: unknown; to: unknown }>;
}

export interface ExperimentsListResponse {
  experiments: Experiment[];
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
