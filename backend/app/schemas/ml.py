"""Pydantic v2 request/response contracts for Phase 5 ML & Player Reliability APIs."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DataAuditResponse(BaseModel):
    ready_for_training: bool
    status: str
    reasons: list[str]
    total_deliveries: int
    total_matches: int
    total_seasons: int
    unique_batters: int
    unique_bowlers: int
    formats_present: list[str] = Field(default_factory=list)
    seasons_present: list[str] = Field(default_factory=list)
    verified_identity_pct: float = 0.0
    missing_value_rates: dict[str, float] = Field(default_factory=dict)
    class_balance: dict[str, float] = Field(default_factory=dict)
    leakage_checks: dict[str, bool] = Field(default_factory=dict)
    thresholds: dict[str, int] = Field(default_factory=dict)


class TrainPipelineRequest(BaseModel):
    format_code: str | None = Field(default=None, max_length=24)
    version_tag: str = Field(default="5.0.0", max_length=32)


class TrainingRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_code: str
    data_origin: str
    pipeline_status: str
    feature_version: str
    format_scope: str
    data_audit: dict[str, Any]
    split_summary: dict[str, Any]
    notes: str | None
    started_at: datetime
    completed_at: datetime | None


class ModelRegistryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_name: str
    task_domain: str
    task_name: str
    algorithm: str
    model_version: str
    feature_version: str
    training_run_id: uuid.UUID | None
    training_data_reference: str
    trained_at: datetime | None
    artifact_sha256: str | None
    metrics: dict[str, Any]
    baseline_metrics: dict[str, Any]
    unseen_player_metrics: dict[str, Any]
    feature_importance: dict[str, Any]
    is_selected: bool
    model_status: str
    approval_status: str
    rejection_reason: str | None


class ModelReviewRequest(BaseModel):
    action: Literal["APPROVE", "REJECT"]
    reason: str | None = Field(default=None, max_length=400)


class ComputeReliabilityRequest(BaseModel):
    format_code: str = Field(default="ALL", max_length=24)


class ComputeReliabilityResponse(BaseModel):
    format_code: str
    batting_profiles_computed: int
    bowling_profiles_computed: int
    calculation_version: str


class PlayerReliabilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    player_id: uuid.UUID
    format_code: str
    discipline: str
    calculation_version: str
    performance_quality_score: float | None
    reliability_score: float | None
    evidence_confidence_score: float
    raw_score: float | None
    baseline_score: float
    adjusted_score: float | None
    sample_size_n: int
    matches_count: int
    high_pressure_balls: int
    shrinkage_k: float
    shrinkage_method: str
    ci_lower: float | None
    ci_upper: float | None
    variance_metric: float | None
    recent_form_score: float | None
    data_coverage_pct: float
    prediction_uncertainty: float | None
    details: dict[str, Any]


class PlayerReliabilitySummaryResponse(BaseModel):
    player_id: uuid.UUID
    canonical_name: str
    format_code: str
    batting: PlayerReliabilityOut | None
    bowling: PlayerReliabilityOut | None


class PlayerArchetypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    player_id: uuid.UUID
    canonical_name: str | None = None
    format_code: str
    discipline: str
    training_run_id: uuid.UUID
    cluster_id: int
    archetype_label: str
    silhouette_contribution: float | None
    feature_vector: dict[str, Any]
    neighbors: list[dict[str, Any]]
    is_anomaly: bool
    anomaly_score: float | None
    anomaly_reasons: list[str]


class ArchetypesResponse(BaseModel):
    status: str
    message: str | None
    items: list[PlayerArchetypeOut]


class SimilarPlayersResponse(BaseModel):
    status: str
    player_id: uuid.UUID
    discipline: str
    message: str | None
    neighbors: list[dict[str, Any]]


class DeliveryPredictRequest(BaseModel):
    format_code: str = "T20"
    competition_name: str = "UNKNOWN"
    venue_name: str = "UNKNOWN"
    innings_number: int = Field(default=1, ge=1, le=4)
    over_number: int = Field(default=0, ge=0, le=200)
    ball_sequence: int = Field(default=1, ge=1, le=20)
    current_score: int = Field(default=0, ge=0)
    wickets_lost: int = Field(default=0, ge=0, le=10)
    balls_bowled: int = Field(default=0, ge=0)
    balls_remaining: int = Field(default=120, ge=0)
    wickets_remaining: int = Field(default=10, ge=0, le=10)
    current_run_rate: float = Field(default=0.0, ge=0.0)
    required_run_rate: float | None = None
    prev_over_runs: int = Field(default=0, ge=0)
    prev_over_wickets: int = Field(default=0, ge=0, le=6)
    innings_phase: str = "POWERPLAY"
    win_probability_batting: float = Field(default=0.5, ge=0.0, le=1.0)
    batter_pressure_score: float = Field(default=30.0, ge=0.0, le=100.0)
    bowler_pressure_score: float = Field(default=30.0, ge=0.0, le=100.0)
    bps_R: float = 0.5
    bps_W: float = 0.1
    bps_U: float = 0.3
    bps_I: float = 0.35
    bps_M: float = 0.0
    wps_S: float = 0.5
    wps_W: float = 1.0
    wps_U: float = 0.3
    wps_I: float = 0.65
    wps_T: float = 0.0
    season_ordinal: float = 2025.0
    batting_position: float | None = None
    batter_hand: str = "UNKNOWN"
    bowler_type: str = "UNKNOWN"
    batter_prior_balls: float | None = None
    batter_prior_sr: float | None = None
    batter_prior_boundary_pct: float | None = None
    batter_prior_dot_pct: float | None = None
    batter_prior_dismissal_rate: float | None = None
    batter_recent5_sr: float | None = None
    bowler_prior_legal_balls: float | None = None
    bowler_prior_econ: float | None = None
    bowler_prior_wicket_rate: float | None = None
    bowler_prior_dot_pct: float | None = None
    bowler_prior_boundary_pct: float | None = None
    bowler_recent5_econ: float | None = None
    opp_team_prior_rpo_allowed: float | None = None
    bat_team_prior_rpo_scored: float | None = None


class DeliveryPredictResponse(BaseModel):
    model_available: bool
    status: str
    prediction_source: str
    predictions: dict[str, Any]
    notes: str


class PlayerComparisonItem(BaseModel):
    player_id: uuid.UUID
    canonical_name: str
    country: str | None
    primary_role: str | None
    identity_status: str
    batting_overall: dict[str, Any]
    bowling_overall: dict[str, Any]
    batting_high_pressure: dict[str, Any] | None
    bowling_high_pressure: dict[str, Any] | None
    batting_reliability: PlayerReliabilityOut | None
    bowling_reliability: PlayerReliabilityOut | None
    archetypes: list[dict[str, Any]] = Field(default_factory=list)


class PlayerComparisonResponse(BaseModel):
    format_code: str
    players: list[PlayerComparisonItem]
    sample_size_warnings: list[str]
