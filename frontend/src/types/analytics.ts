export interface PlayerSummaryItem {
  player_id: string;
  canonical_name: string;
  country: string | null;
  primary_role: string | null;
  batting_style: string | null;
  bowling_style: string | null;
  identity_status: string;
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

export interface PlayerDirectoryResponse {
  items: PlayerSummaryItem[];
  total: number;
  derived_states_count: number;
  filters: {
    competitions: CompetitionFilterOption[];
    seasons: SeasonFilterOption[];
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
  maidens: number;
  expected_runs_conceded: number;
  runs_saved_vs_expected: number;
  expected_wickets: number;
  wickets_above_expected: number;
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
    identity_status: string;
  };
  pressure_states_computed: boolean;
  batting: {
    overall: BattingStatsBlock;
    by_phase: Record<string, BattingStatsBlock>;
    by_pressure_tier: Record<string, BattingStatsBlock>;
    vs_bowling_type: Record<string, BattingStatsBlock>;
    by_season: Record<string, BattingStatsBlock>;
    by_competition: Record<string, BattingStatsBlock>;
    by_format: Record<string, BattingStatsBlock>;
  };
  bowling: {
    overall: BowlingStatsBlock;
    by_phase: Record<string, BowlingStatsBlock>;
    by_pressure_tier: Record<string, BowlingStatsBlock>;
    by_season: Record<string, BowlingStatsBlock>;
    by_competition: Record<string, BowlingStatsBlock>;
    by_format: Record<string, BowlingStatsBlock>;
  };
}

export interface ComputePressureResult {
  matches_processed: number;
  deliveries_processed: number;
  calculation_version: string;
}
