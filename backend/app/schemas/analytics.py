"""Pydantic schemas for Phase 4 & Phase 6 cricket statistics, profiles, and pressure dashboards."""

import uuid
from typing import Any

from pydantic import BaseModel, Field


class ComputePressureRequest(BaseModel):
    match_id: uuid.UUID | None = None


class ComputePressureResponse(BaseModel):
    matches_processed: int
    deliveries_processed: int
    calculation_version: str


class PressureConfigOut(BaseModel):
    version: str
    format_code: str
    bps_weights: dict[str, float]
    wps_weights: dict[str, float]
    tier_thresholds: dict[str, list[float]]
    notes: str | None = None
    is_active: bool

    model_config = {"from_attributes": True}


class DeliveryMatchStateOut(BaseModel):
    delivery_id: uuid.UUID
    match_id: uuid.UUID
    innings_id: uuid.UUID
    format_code: str
    current_score: int
    wickets_lost: int
    balls_bowled: int
    balls_remaining: int | None = None
    wickets_remaining: int
    scheduled_balls: int | None = None
    target_runs: int | None = None
    runs_required: int | None = None
    current_run_rate: float
    required_run_rate: float | None = None
    expected_par_score: float | None = None
    innings_phase: str
    prev_over_runs: int
    prev_over_wickets: int
    match_state_label: str
    win_probability_batting: float | None = None
    batter_pressure_score: float
    bowler_pressure_score: float
    bps_components: dict[str, float]
    wps_components: dict[str, float]
    batter_pressure_tier: str
    bowler_pressure_tier: str
    expected_runs: float
    expected_wicket_prob: float
    calculation_version: str

    model_config = {"from_attributes": True}


class PlayerAnalyticsSummaryItem(BaseModel):
    player_id: uuid.UUID
    canonical_name: str
    country: str | None = None
    primary_role: str | None = None
    batting_style: str | None = None
    bowling_style: str | None = None
    identity_status: str
    image_url: str | None = None
    matches: int = 0
    teams: list[str] = Field(default_factory=list)
    auction_status: str = "GLOBAL_ONLY"
    auction_base_price: float | None = None
    auction_currency: str | None = None
    data_coverage_pct: float = 0.0
    evidence_confidence_score: float | None = None
    batting_runs: int
    batting_balls: int
    batting_average: float | None = None
    batting_strike_rate: float
    bowling_wickets: int
    bowling_balls: int
    bowling_economy: float


class PlayerAnalyticsDirectoryResponse(BaseModel):
    items: list[PlayerAnalyticsSummaryItem]
    total: int
    derived_states_count: int = 0
    filters: dict[str, Any] = Field(default_factory=dict)


class PlayerIntelligenceResponse(BaseModel):
    player: dict[str, Any]
    pressure_states_computed: bool
    batting: dict[str, Any]
    bowling: dict[str, Any]
    pressure_dashboard: dict[str, Any] = Field(default_factory=dict)
    match_by_match: list[dict[str, Any]] = Field(default_factory=list)
    recent_form: dict[str, Any] = Field(default_factory=dict)
    evidence_view: dict[str, Any] = Field(default_factory=dict)
    strengths_and_weaknesses: list[dict[str, Any]] = Field(default_factory=list)
