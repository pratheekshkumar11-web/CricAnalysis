export interface DataAuditResult {
  ready_for_training: boolean;
  status: string;
  reasons: string[];
  total_deliveries: number;
  total_matches: number;
  total_seasons: number;
  unique_batters: number;
  unique_bowlers: number;
  formats_present: string[];
  seasons_present: string[];
  verified_identity_pct: number;
  missing_value_rates: Record<string, number>;
  class_balance: Record<string, number>;
  leakage_checks: Record<string, boolean>;
  thresholds: Record<string, number>;
}

export interface TrainingRunItem {
  id: string;
  run_code: string;
  data_origin: string;
  pipeline_status: string;
  feature_version: string;
  format_scope: string;
  data_audit: Record<string, unknown>;
  split_summary: Record<string, unknown>;
  notes: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface FeatureImportanceEntry {
  feature: string;
  importance?: number;
  mean_contribution?: number | null;
  direction?: string;
}

export interface ModelRegistryItem {
  id: string;
  model_name: string;
  task_domain: string;
  task_name: string;
  algorithm: string;
  model_version: string;
  feature_version: string;
  training_run_id: string | null;
  training_data_reference: string;
  trained_at: string | null;
  artifact_sha256: string | null;
  metrics: Record<string, Record<string, unknown> | unknown>;
  baseline_metrics: Record<string, Record<string, unknown> | unknown>;
  unseen_player_metrics: Record<string, unknown>;
  feature_importance: {
    method?: string;
    disclaimer?: string;
    features?: FeatureImportanceEntry[];
  };
  is_selected: boolean;
  model_status: string;
  approval_status: string;
  rejection_reason: string | null;
}

export interface PlayerReliabilityProfile {
  id: string;
  player_id: string;
  format_code: string;
  discipline: string;
  calculation_version: string;
  performance_quality_score: number | null;
  reliability_score: number | null;
  evidence_confidence_score: number;
  raw_score: number | null;
  baseline_score: number;
  adjusted_score: number | null;
  sample_size_n: number;
  matches_count: number;
  high_pressure_balls: number;
  shrinkage_k: number;
  shrinkage_method: string;
  ci_lower: number | null;
  ci_upper: number | null;
  variance_metric: number | null;
  recent_form_score: number | null;
  data_coverage_pct: number;
  prediction_uncertainty: number | null;
  details: Record<string, unknown>;
}

export interface PlayerReliabilitySummary {
  player_id: string;
  canonical_name: string;
  format_code: string;
  batting: PlayerReliabilityProfile | null;
  bowling: PlayerReliabilityProfile | null;
}

export interface PlayerArchetypeItem {
  id: string;
  player_id: string;
  canonical_name: string | null;
  format_code: string;
  discipline: string;
  training_run_id: string;
  cluster_id: number;
  archetype_label: string;
  silhouette_contribution: number | null;
  feature_vector: Record<string, number>;
  neighbors: Array<{ player_id: string; distance: number; similarity_score: number }>;
  is_anomaly: boolean;
  anomaly_score: number | null;
  anomaly_reasons: string[];
}

export interface ArchetypesResponse {
  status: string;
  message: string | null;
  items: PlayerArchetypeItem[];
}

export interface PlayerComparisonItem {
  player_id: string;
  canonical_name: string;
  country: string | null;
  primary_role: string | null;
  identity_status: string;
  batting_overall: Record<string, number | null>;
  bowling_overall: Record<string, number | string | null>;
  batting_high_pressure: Record<string, number | null> | null;
  bowling_high_pressure: Record<string, number | string | null> | null;
  batting_reliability: PlayerReliabilityProfile | null;
  bowling_reliability: PlayerReliabilityProfile | null;
  archetypes: Array<{ discipline: string; archetype_label: string; is_anomaly: boolean }>;
}

export interface PlayerComparisonResponse {
  format_code: string;
  players: PlayerComparisonItem[];
  sample_size_warnings: string[];
}

export interface ComputeReliabilityResponse {
  format_code: string;
  batting_profiles_computed: number;
  bowling_profiles_computed: number;
  calculation_version: string;
}
