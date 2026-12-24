export interface OrganizationItem {
  id: string;
  name: string;
  slug: string;
  organization_type: string;
  is_active: boolean;
}

export interface SeasonRuleItem {
  id: string;
  competition_name: string;
  season_label: string;
  currency: string;
  default_purse: number;
  min_squad_size: number;
  max_squad_size: number;
  max_overseas: number;
  min_bid_increment: number;
  notes: string | null;
  is_active: boolean;
}

export interface FranchiseConfigItem {
  id?: string;
  organization_id?: string;
  competition_name: string;
  season_label: string;
  currency: string;
  total_purse_remaining: number;
  current_squad_size: number;
  current_overseas_count: number;
  max_squad_size: number;
  min_squad_size: number;
  max_overseas: number;
  players_needed_total: number;
  required_roles: Record<string, number>;
  priority_positions: string[];
  backup_requirements: Record<string, number>;
  custom_restrictions: Record<string, unknown>;
}

export interface AuctionCandidateItem {
  id: string;
  player_id: string | null;
  player_name: string;
  competition_name: string;
  season_label: string;
  country: string | null;
  registered_role: string | null;
  player_category: string | null;
  registration_ref: string | null;
  base_price: number | null;
  currency: string;
  is_overseas: boolean;
  capped_status: string | null;
  match_status: string;
  availability_status: string;
  candidate_attributes: Record<string, unknown>;
}

export interface GlobalPoolItem {
  player_id: string;
  canonical_name: string;
  country: string | null;
  primary_role: string | null;
  identity_status: string;
  in_official_auction_pool: boolean;
  pool_label: string;
}

export interface AuctionDashboardData {
  competition_name: string;
  season_label: string;
  auction_list_status: string;
  total_registered_candidates: number;
  ambiguous_candidates: number;
  unmatched_candidates: number;
  profiles_analysed: number;
  high_confidence_profiles: number;
  shortlisted_candidates: number;
  backup_candidates: number;
  role_distribution: Record<string, number>;
  budget_remaining: number | null;
  currency: string;
  overseas_slots_remaining: number | null;
  max_overseas: number | null;
  players_needed_total: number | null;
  auto_bid_enabled: boolean;
}

export interface ShortlistStrategyItem {
  id: string;
  organization_id: string;
  player_id: string;
  canonical_name: string;
  target_role: string | null;
  priority_tier: string;
  is_backup_for_role: string | null;
  human_approval_status: string;
  human_max_bid_override: number | null;
  approved_by_name: string | null;
  approved_at: string | null;
  notes: string | null;
  in_official_pool: boolean;
  availability_status: string;
  is_overseas: boolean;
  player_quality_score: number;
  player_quality_source: string;
  suitability: {
    suitability_score: number;
    components: Record<string, number>;
    role_note: string;
    t20_evidence_source: string;
    overseas_eligible: boolean;
    overseas_slots_remaining: number;
    risk_factors: string[];
  };
  valuation: {
    valuation_type: string;
    currency: string;
    base_price: number | null;
    low_estimate: number;
    midpoint_estimate: number;
    high_estimate: number;
    proposed_max_bid: number;
    reserve_safe_max_bid: number;
    budget_impact_pct: number;
    uncertainty_level: string;
    has_historical_comps: boolean;
    comparable_count: number;
    assumptions: string[];
    disclaimer: string;
  };
  bid_strategy: {
    recommended_priority: string;
    estimated_value_range: { low: number; midpoint: number; high: number; currency: string };
    proposed_max_bid: number;
    uses_human_override: boolean;
    human_approval_status: string;
    budget_impact_pct: number;
    role_importance: string;
    backup_candidates: Array<{
      player_id: string;
      canonical_name: string;
      base_price: number | null;
      is_overseas: boolean;
    }>;
    stop_bid_condition: string;
    explanation: string;
    auto_bid_enabled: boolean;
  };
}
