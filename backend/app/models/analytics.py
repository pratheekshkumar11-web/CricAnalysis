"""Derived delivery-level match state and pressure calculation models (Phase 4)."""

import uuid

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDTimestampMixin


class PressureConfig(Base, UUIDTimestampMixin):
    """Versioned, configurable weights and tier thresholds for BPS and WPS."""

    __tablename__ = "pressure_configs"

    version: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    format_code: Mapped[str] = mapped_column(String(24), nullable=False, default="T20", index=True)
    bps_weights: Mapped[dict] = mapped_column(JSONB, nullable=False)
    wps_weights: Mapped[dict] = mapped_column(JSONB, nullable=False)
    tier_thresholds: Mapped[dict] = mapped_column(JSONB, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DeliveryMatchState(Base, UUIDTimestampMixin):
    """Derived pre-delivery match state and separate batter/bowler pressure scores.

    Raw deliveries are never overwritten; all derived features link back via delivery_id
    with calculation_version and source provenance.
    """

    __tablename__ = "delivery_match_states"
    __table_args__ = (
        UniqueConstraint("delivery_id", name="uq_delivery_match_states_delivery_id"),
        Index("ix_dms_match_innings", "match_id", "innings_id"),
        Index("ix_dms_format_comp_season", "format_code", "competition_id", "season_id"),
        Index("ix_dms_batter_tier", "batter_pressure_tier"),
        Index("ix_dms_bowler_tier", "bowler_pressure_tier"),
    )

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deliveries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    innings_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("innings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    format_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    competition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("competitions.id", ondelete="CASCADE"), nullable=False
    )
    season_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False
    )

    # Pre-delivery reconstructed state
    current_score: Mapped[int] = mapped_column(Integer, nullable=False)
    wickets_lost: Mapped[int] = mapped_column(Integer, nullable=False)
    balls_bowled: Mapped[int] = mapped_column(Integer, nullable=False)
    balls_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wickets_remaining: Mapped[int] = mapped_column(Integer, nullable=False)
    scheduled_balls: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_runs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    runs_required: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_run_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    required_run_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    expected_par_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    innings_phase: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    prev_over_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prev_over_wickets: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    match_state_label: Mapped[str] = mapped_column(String(40), nullable=False)
    win_probability_batting: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Separate situation pressure scores & components
    batter_pressure_score: Mapped[float] = mapped_column(Float, nullable=False)
    bowler_pressure_score: Mapped[float] = mapped_column(Float, nullable=False)
    bps_components: Mapped[dict] = mapped_column(JSONB, nullable=False)
    wps_components: Mapped[dict] = mapped_column(JSONB, nullable=False)
    batter_pressure_tier: Mapped[str] = mapped_column(String(24), nullable=False)
    bowler_pressure_tier: Mapped[str] = mapped_column(String(24), nullable=False)

    # Contextual (non-ML) baseline expectations for actual-vs-expected evaluation
    expected_runs: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    expected_wicket_prob: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Versioning & provenance
    calculation_version: Mapped[str] = mapped_column(String(32), nullable=False, default="4.0.0")
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )
