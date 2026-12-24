"""Phase 5 ML training runs, model registry, player reliability profiles, and archetypes.

Revision ID: 0005_phase5_ml_reliability
Revises: 0004_phase4_pressure_states
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase5_ml_reliability"
down_revision: str | Sequence[str] | None = "0004_phase4_pressure_states"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ml_training_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("run_code", sa.String(length=64), nullable=False),
        sa.Column("data_origin", sa.String(length=24), nullable=False),
        sa.Column("pipeline_status", sa.String(length=32), nullable=False),
        sa.Column("feature_version", sa.String(length=32), nullable=False),
        sa.Column("format_scope", sa.String(length=24), nullable=False),
        sa.Column("data_audit", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("split_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("run_code", name=op.f("uq_ml_training_runs_run_code")),
    )
    op.create_index(op.f("ix_ml_training_runs_run_code"), "ml_training_runs", ["run_code"])
    op.create_index("ix_ml_training_runs_status", "ml_training_runs", ["pipeline_status"])
    op.create_index("ix_ml_training_runs_origin", "ml_training_runs", ["data_origin"])

    op.create_table(
        "ml_model_registry",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("task_domain", sa.String(length=24), nullable=False),
        sa.Column("task_name", sa.String(length=64), nullable=False),
        sa.Column("algorithm", sa.String(length=48), nullable=False),
        sa.Column("model_version", sa.String(length=40), nullable=False),
        sa.Column("feature_version", sa.String(length=32), nullable=False),
        sa.Column("training_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("training_data_reference", sa.String(length=240), nullable=False),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("artifact_path", sa.String(length=320), nullable=True),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=True),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("baseline_metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("unseen_player_metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("feature_importance", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_selected", sa.Boolean(), nullable=False),
        sa.Column("model_status", sa.String(length=32), nullable=False),
        sa.Column("approval_status", sa.String(length=32), nullable=False),
        sa.Column("rejection_reason", sa.String(length=400), nullable=True),
        sa.ForeignKeyConstraint(
            ["training_run_id"],
            ["ml_training_runs.id"],
            name=op.f("fk_ml_model_registry_training_run_id_ml_training_runs"),
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("model_name", "model_version", name="uq_ml_model_name_version"),
    )
    op.create_index(op.f("ix_ml_model_registry_model_name"), "ml_model_registry", ["model_name"])
    op.create_index(op.f("ix_ml_model_registry_task_domain"), "ml_model_registry", ["task_domain"])
    op.create_index(op.f("ix_ml_model_registry_task_name"), "ml_model_registry", ["task_name"])
    op.create_index(op.f("ix_ml_model_registry_training_run_id"), "ml_model_registry", ["training_run_id"])
    op.create_index("ix_ml_registry_task_status", "ml_model_registry", ["task_name", "model_status"])
    op.create_index("ix_ml_registry_approval", "ml_model_registry", ["approval_status", "is_selected"])

    op.create_table(
        "player_reliability_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("format_code", sa.String(length=24), nullable=False),
        sa.Column("discipline", sa.String(length=16), nullable=False),
        sa.Column("calculation_version", sa.String(length=32), nullable=False),
        sa.Column("performance_quality_score", sa.Float(), nullable=True),
        sa.Column("reliability_score", sa.Float(), nullable=True),
        sa.Column("evidence_confidence_score", sa.Float(), nullable=False),
        sa.Column("raw_score", sa.Float(), nullable=True),
        sa.Column("baseline_score", sa.Float(), nullable=False),
        sa.Column("adjusted_score", sa.Float(), nullable=True),
        sa.Column("sample_size_n", sa.Integer(), nullable=False),
        sa.Column("matches_count", sa.Integer(), nullable=False),
        sa.Column("high_pressure_balls", sa.Integer(), nullable=False),
        sa.Column("shrinkage_k", sa.Float(), nullable=False),
        sa.Column("shrinkage_method", sa.String(length=48), nullable=False),
        sa.Column("ci_lower", sa.Float(), nullable=True),
        sa.Column("ci_upper", sa.Float(), nullable=True),
        sa.Column("variance_metric", sa.Float(), nullable=True),
        sa.Column("recent_form_score", sa.Float(), nullable=True),
        sa.Column("data_coverage_pct", sa.Float(), nullable=False),
        sa.Column("prediction_uncertainty", sa.Float(), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name=op.f("fk_player_reliability_profiles_player_id_players"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "player_id",
            "format_code",
            "discipline",
            "calculation_version",
            name="uq_player_rel_fmt_disc_ver",
        ),
    )
    op.create_index(
        op.f("ix_player_reliability_profiles_player_id"),
        "player_reliability_profiles",
        ["player_id"],
    )
    op.create_index(
        "ix_player_rel_format_disc",
        "player_reliability_profiles",
        ["format_code", "discipline"],
    )

    op.create_table(
        "player_archetypes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("format_code", sa.String(length=24), nullable=False),
        sa.Column("discipline", sa.String(length=16), nullable=False),
        sa.Column("training_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("archetype_label", sa.String(length=80), nullable=False),
        sa.Column("silhouette_contribution", sa.Float(), nullable=True),
        sa.Column("feature_vector", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("neighbors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_anomaly", sa.Boolean(), nullable=False),
        sa.Column("anomaly_score", sa.Float(), nullable=True),
        sa.Column("anomaly_reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name=op.f("fk_player_archetypes_player_id_players"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["training_run_id"],
            ["ml_training_runs.id"],
            name=op.f("fk_player_archetypes_training_run_id_ml_training_runs"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "player_id",
            "format_code",
            "discipline",
            "training_run_id",
            name="uq_player_archetype_run",
        ),
    )
    op.create_index(op.f("ix_player_archetypes_player_id"), "player_archetypes", ["player_id"])
    op.create_index(
        op.f("ix_player_archetypes_training_run_id"),
        "player_archetypes",
        ["training_run_id"],
    )
    op.create_index(
        "ix_player_arch_fmt_disc",
        "player_archetypes",
        ["format_code", "discipline"],
    )
    op.create_index("ix_player_arch_anomaly", "player_archetypes", ["is_anomaly"])


def downgrade() -> None:
    op.drop_table("player_archetypes")
    op.drop_table("player_reliability_profiles")
    op.drop_table("ml_model_registry")
    op.drop_table("ml_training_runs")
