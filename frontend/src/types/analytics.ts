export interface PlayerSummaryItem {
  player_id: string;
  canonical_name: string;
  country: string | null;
  primary_role: string | null;
  batting_style: string | null;
  bowling_style: string | null;
  identity_status: string;
  image_url?: string | null;
  matches?: number;
  teams?: string[];
  auction_status?: string;
  auction_base_price?: number | null;
  auction_currency?: string | null;
  data_coverage_pct?: number;
  evidence_confidence_score?: number | null;
  batting_runs: number;
  batting_balls: number;
  batting_average: number | null;
  batting_strike_rate: number;
  bowling_wickets: number;
  bowling_balls: number;
  bowling_economy: number;
}

export interface CompetitionFilterOption {
  id: string;
  name: string;
  format_code: string;
}

export interface SeasonFilterOption {
  id: string;
  competition_id: string;
  label: string;
}

export interface TeamFilterOption {
  id: string;
  name: string;
}

export interface PlayerDirectoryResponse {
  items: PlayerSummaryItem[];
  total: number;
  derived_states_count: number;
  filters: {
    competitions: CompetitionFilterOption[];
    seasons: SeasonFilterOption[];
    teams?: TeamFilterOption[];
    countries?: string[];
    roles?: string[];
    batting_styles?: string[];
    bowling_styles?: string[];
  };
}

export interface BattingStatsBlock {
  matches: number;
  innings: number;
  not_outs: number;
  runs: number;
  balls_faced: number;
  batting_average: number | null;
  strike_rate: number;
  fours: number;
  sixes: number;
  boundary_percentage: number;
  dot_ball_percentage: number;
  dismissals: number;
  dismissal_frequency: number;
  dismissal_rate_per_100_balls: number;
  expected_runs: number;
  runs_above_expected: number;
}

export interface BowlingStatsBlock {
  matches: number;
  overs: string;
  legal_balls: number;
  runs_conceded: number;
  wickets: number;
  bowling_average: number | null;
  economy_rate: number;
  bowling_strike_rate: number | null;
  dot_ball_percentage: number;
  boundaries_conceded: number;
  boundary_conceded_percentage?: number;
  maidens: number;
  expected_runs_conceded: number;
  runs_saved_vs_expected: number;
  expected_wickets: number;
  wickets_above_expected: number;
}

export interface MatchByMatchRow {
  match_id: string;
  match_date: string | null;
  competition_name: string;
  season_label: string;
  format_code: string;
  venue_name: string;
  opponent_team: string;
  source_name: string;
  bat_runs: number;
  bat_balls: number;
  bat_dismissals: number;
  bat_sr: number | null;
  bat_expected_runs: number;
  bat_delta_vs_expected: number;
  bat_hp_balls: number;
  bowl_overs: string;
  bowl_legal_balls: number;
  bowl_runs: number;
  bowl_wickets: number;
  bowl_econ: number | null;
  bowl_expected_runs: number;
  bowl_runs_saved: number;
  bowl_hp_balls: number;
  has_derived_states: boolean;
}

export interface PlayerInsightObservation {
  category: "STRENGTH" | "WEAKNESS" | "LIMITED_EVIDENCE";
  discipline: "BATTING" | "BOWLING" | "CONTEXT";
  title: string;
  detail: string;
  metric_label: string;
  sample_balls: number;
  sample_matches: number;
  confidence: "HIGH" | "MODERATE" | "LOW";
}

export interface AuctionEntrySummary {
  competition_name: string;
  season_label: string;
  registered_role: string | null;
  base_price: number | null;
  currency: string;
  is_overseas: boolean;
  capped_status: string | null;
}

export interface PlayerPressureDashboard {
  batter: {
    pressure_strike_rate: number | null;
    pressure_average: number | null;
    pressure_dismissal_rate_per_100: number | null;
    high_pressure_innings: number;
    high_pressure_balls: number;
    pressure_runs: number;
    pressure_expected_runs: number;
    pressure_runs_above_expected: number;
    chase_performance: BattingStatsBlock;
    collapse_response: BattingStatsBlock;
    death_over_performance: BattingStatsBlock | null;
  };
  bowler: {
    pressure_economy: number | null;
    pressure_wickets: number;
    pressure_legal_balls: number;
    pressure_dot_pct: number | null;
    pressure_boundary_conceded_pct: number | null;
    pressure_runs_saved_vs_expected: number;
    pressure_wickets_above_expected: number;
    death_over_performance: BowlingStatsBlock | null;
    small_total_defence: BowlingStatsBlock;
  };
  distribution: {
    batter: Record<string, number>;
    bowler: Record<string, number>;
  };
}

export interface PlayerEvidenceView {
  total_matches: number;
  batting_balls: number;
  bowling_legal_balls: number;
  high_pressure_batting_balls: number;
  high_pressure_bowling_balls: number;
  data_coverage_pct: number;
  data_sources: Array<{
    name: string;
    provider: string;
    license_terms: string;
    deliveries: number;
  }>;
  ml_predictions_status: string;
  ml_models: Array<{
    model_name: string;
    task_domain: string;
    task_name: string;
    algorithm: string;
    model_version: string;
    feature_version: string;
    metrics: Record<string, unknown>;
  }>;
  reliability_summary: {
    batting: Record<string, unknown> | null;
    bowling: Record<string, unknown> | null;
  };
}

export interface PlayerRecentForm {
  matches_window: number;
  runs: number;
  balls_faced: number;
  strike_rate: number | null;
  average: number | null;
  wickets: number;
  economy: number | null;
  runs_vs_expected: number;
}

export interface PlayerIntelligenceDetail {
  player: {
    id: string;
    canonical_name: string;
    country: string | null;
    primary_role: string | null;
    batting_style: string | null;
    bowling_style: string | null;
    bowling_category: string;
    batting_hand?: string;
    identity_status: string;
    image_url?: string | null;
    auction_status?: string;
    auction_entries?: AuctionEntrySummary[];
    teams?: string[];
  };
  pressure_states_computed: boolean;
  batting: {
    overall: BattingStatsBlock;
    by_phase: Record<string, BattingStatsBlock>;
    by_pressure_tier: Record<string, BattingStatsBlock>;
    vs_bowling_type: Record<string, BattingStatsBlock>;
    by_phase_and_bowling_type?: Record<string, BattingStatsBlock>;
    by_season: Record<string, BattingStatsBlock>;
    by_competition: Record<string, BattingStatsBlock>;
    by_format: Record<string, BattingStatsBlock>;
  };
  bowling: {
    overall: BowlingStatsBlock;
    by_phase: Record<string, BowlingStatsBlock>;
    by_pressure_tier: Record<string, BowlingStatsBlock>;
    vs_batting_hand?: Record<string, BowlingStatsBlock>;
    by_season: Record<string, BowlingStatsBlock>;
    by_competition: Record<string, BowlingStatsBlock>;
    by_format: Record<string, BowlingStatsBlock>;
  };
  pressure_dashboard?: PlayerPressureDashboard;
  match_by_match?: MatchByMatchRow[];
  recent_form?: PlayerRecentForm;
  evidence_view?: PlayerEvidenceView;
  strengths_and_weaknesses?: PlayerInsightObservation[];
}

export interface ComputePressureResult {
  matches_processed: number;
  deliveries_processed: number;
  calculation_version: string;
}
