"""Phase 4 derived delivery match states and versioned pressure configurations.

Revision ID: 0004_phase4_pressure_states
Revises: 0003_phase3_canonical_identity
Create Date: 2026-12-24
"""

import json
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase4_pressure_states"
down_revision: str | Sequence[str] | None = "0003_phase3_canonical_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pressure_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("format_code", sa.String(length=24), nullable=False),
        sa.Column("bps_weights", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("wps_weights", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tier_thresholds", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("version", name=op.f("uq_pressure_configs_version")),
    )
    op.create_index(op.f("ix_pressure_configs_format_code"), "pressure_configs", ["format_code"])

    now_iso = datetime.now(timezone.utc).isoformat()
    seed_id = str(uuid.uuid4())
    bps_json = json.dumps({"R": 0.30, "W": 0.25, "U": 0.20, "I": 0.15, "M": 0.10})
    wps_json = json.dumps({"S": 0.30, "W": 0.20, "U": 0.20, "I": 0.20, "T": 0.10})
    tiers_json = json.dumps(
        {
            "LOW": [0, 29.999],
            "MODERATE": [30, 49.999],
            "HIGH": [50, 69.999],
            "CRITICAL": [70, 100],
        }
    )
    op.execute(
        f"""
        INSERT INTO pressure_configs (
            id, created_at, updated_at, version, format_code,
            bps_weights, wps_weights, tier_thresholds, notes, is_active
        ) VALUES (
            '{seed_id}', '{now_iso}', '{now_iso}', '4.0.0', 'ALL',
            '{bps_json}'::jsonb, '{wps_json}'::jsonb, '{tiers_json}'::jsonb,
            'Initial hypothesis weights with leverage/par calibration and anti-double-counting formulation.',
            TRUE
        )
        """
    )

    op.create_table(
        "delivery_match_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivery_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("match_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("innings_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("format_code", sa.String(length=24), nullable=False),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("season_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("current_score", sa.Integer(), nullable=False),
        sa.Column("wickets_lost", sa.Integer(), nullable=False),
        sa.Column("balls_bowled", sa.Integer(), nullable=False),
        sa.Column("balls_remaining", sa.Integer(), nullable=True),
        sa.Column("wickets_remaining", sa.Integer(), nullable=False),
        sa.Column("scheduled_balls", sa.Integer(), nullable=True),
        sa.Column("target_runs", sa.Integer(), nullable=True),
        sa.Column("runs_required", sa.Integer(), nullable=True),
        sa.Column("current_run_rate", sa.Float(), nullable=False),
        sa.Column("required_run_rate", sa.Float(), nullable=True),
        sa.Column("expected_par_score", sa.Float(), nullable=True),
        sa.Column("innings_phase", sa.String(length=24), nullable=False),
        sa.Column("prev_over_runs", sa.Integer(), nullable=False),
        sa.Column("prev_over_wickets", sa.Integer(), nullable=False),
        sa.Column("match_state_label", sa.String(length=40), nullable=False),
        sa.Column("win_probability_batting", sa.Float(), nullable=True),
        sa.Column("batter_pressure_score", sa.Float(), nullable=False),
        sa.Column("bowler_pressure_score", sa.Float(), nullable=False),
        sa.Column("bps_components", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("wps_components", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("batter_pressure_tier", sa.String(length=24), nullable=False),
        sa.Column("bowler_pressure_tier", sa.String(length=24), nullable=False),
        sa.Column("expected_runs", sa.Float(), nullable=False),
        sa.Column("expected_wicket_prob", sa.Float(), nullable=False),
        sa.Column("calculation_version", sa.String(length=32), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["delivery_id"], ["deliveries.id"], name=op.f("fk_delivery_match_states_delivery_id_deliveries"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], name=op.f("fk_delivery_match_states_match_id_matches"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["innings_id"], ["innings.id"], name=op.f("fk_delivery_match_states_innings_id_innings"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["competition_id"], ["competitions.id"], name=op.f("fk_delivery_match_states_competition_id_competitions"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["season_id"], ["seasons.id"], name=op.f("fk_delivery_match_states_season_id_seasons"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], name=op.f("fk_delivery_match_states_source_id_data_sources"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"], name=op.f("fk_delivery_match_states_ingestion_job_id_ingestion_jobs"), ondelete="SET NULL"),
        sa.UniqueConstraint("delivery_id", name="uq_delivery_match_states_delivery_id"),
    )
    op.create_index(op.f("ix_delivery_match_states_delivery_id"), "delivery_match_states", ["delivery_id"])
    op.create_index(op.f("ix_delivery_match_states_match_id"), "delivery_match_states", ["match_id"])
    op.create_index(op.f("ix_delivery_match_states_innings_id"), "delivery_match_states", ["innings_id"])
    op.create_index(op.f("ix_delivery_match_states_format_code"), "delivery_match_states", ["format_code"])
    op.create_index(op.f("ix_delivery_match_states_innings_phase"), "delivery_match_states", ["innings_phase"])
    op.create_index("ix_dms_match_innings", "delivery_match_states", ["match_id", "innings_id"])
    op.create_index("ix_dms_format_comp_season", "delivery_match_states", ["format_code", "competition_id", "season_id"])
    op.create_index("ix_dms_batter_tier", "delivery_match_states", ["batter_pressure_tier"])
    op.create_index("ix_dms_bowler_tier", "delivery_match_states", ["bowler_pressure_tier"])


def downgrade() -> None:
    op.drop_table("delivery_match_states")
    op.drop_table("pressure_configs")
