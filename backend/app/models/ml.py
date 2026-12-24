"""Phase 5 Machine Learning registry, training audit runs, reliability & archetypes models."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDTimestampMixin


class MLTrainingRun(Base, UUIDTimestampMixin):
    """Audit record for every data-readiness audit or ML training execution."""

    __tablename__ = "ml_training_runs"
    __table_args__ = (
        Index("ix_ml_training_runs_status", "pipeline_status"),
        Index("ix_ml_training_runs_origin", "data_origin"),
    )

    run_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    data_origin: Mapped[str] = mapped_column(String(24), nullable=False, default="REAL_DB")
    pipeline_status: Mapped[str] = mapped_column(String(32), nullable=False, default="AWAITING_DATA")
    feature_version: Mapped[str] = mapped_column(String(32), nullable=False, default="5.0.0")
    format_scope: Mapped[str] = mapped_column(String(24), nullable=False, default="ALL")
    data_audit: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    split_summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MLModelRegistry(Base, UUIDTimestampMixin):
    """Versioned model registry ensuring human review before replacing validated models."""

    __tablename__ = "ml_model_registry"
    __table_args__ = (
        UniqueConstraint("model_name", "model_version", name="uq_ml_model_name_version"),
        Index("ix_ml_registry_task_status", "task_name", "model_status"),
        Index("ix_ml_registry_approval", "approval_status", "is_selected"),
    )

    model_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    task_domain: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    task_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    algorithm: Mapped[str] = mapped_column(String(48), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    feature_version: Mapped[str] = mapped_column(String(32), nullable=False, default="5.0.0")
    training_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ml_training_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    training_data_reference: Mapped[str] = mapped_column(String(240), nullable=False)
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    artifact_path: Mapped[str | None] = mapped_column(String(320), nullable=True)
    artifact_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    baseline_metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    unseen_player_metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    feature_importance: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    model_status: Mapped[str] = mapped_column(String(32), nullable=False, default="CANDIDATE")
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_REVIEW")
    rejection_reason: Mapped[str | None] = mapped_column(String(400), nullable=True)


class PlayerReliabilityProfile(Base, UUIDTimestampMixin):
    """Persisted Empirical Bayes player reliability separating quality, reliability, and confidence."""

    __tablename__ = "player_reliability_profiles"
    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "format_code",
            "discipline",
            "calculation_version",
            name="uq_player_rel_fmt_disc_ver",
        ),
        Index("ix_player_rel_format_disc", "format_code", "discipline"),
    )

    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    format_code: Mapped[str] = mapped_column(String(24), nullable=False, default="ALL")
    discipline: Mapped[str] = mapped_column(String(16), nullable=False)  # BATTING / BOWLING
    calculation_version: Mapped[str] = mapped_column(String(32), nullable=False, default="5.0.0")

    # Three strictly separate pillars (0-100 scale)
    performance_quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    reliability_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidence_confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Empirical Bayes shrinkage audit fields
    raw_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_score: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    adjusted_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    sample_size_n: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    matches_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    high_pressure_balls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shrinkage_k: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    shrinkage_method: Mapped[str] = mapped_column(String(48), nullable=False)
    ci_lower: Mapped[float | None] = mapped_column(Float, nullable=True)
    ci_upper: Mapped[float | None] = mapped_column(Float, nullable=True)
    variance_metric: Mapped[float | None] = mapped_column(Float, nullable=True)
    recent_form_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_coverage_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    prediction_uncertainty: Mapped[float | None] = mapped_column(Float, nullable=True)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class PlayerArchetype(Base, UUIDTimestampMixin):
    """K-Means player archetypes, KNN similar-player links, and Isolation Forest anomalies."""

    __tablename__ = "player_archetypes"
    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "format_code",
            "discipline",
            "training_run_id",
            name="uq_player_archetype_run",
        ),
        Index("ix_player_arch_fmt_disc", "format_code", "discipline"),
        Index("ix_player_arch_anomaly", "is_anomaly"),
    )

    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    format_code: Mapped[str] = mapped_column(String(24), nullable=False)
    discipline: Mapped[str] = mapped_column(String(16), nullable=False)
    training_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ml_training_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cluster_id: Mapped[int] = mapped_column(Integer, nullable=False)
    archetype_label: Mapped[str] = mapped_column(String(80), nullable=False)
    silhouette_contribution: Mapped[float | None] = mapped_column(Float, nullable=True)
    feature_vector: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    neighbors: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    anomaly_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    anomaly_reasons: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
