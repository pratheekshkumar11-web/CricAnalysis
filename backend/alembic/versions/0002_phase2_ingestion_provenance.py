"""Phase 2 ingestion provenance, issues, external mappings, and dataset target tables.

Revision ID: 0002_phase2_ingestion_provenance
Revises: 0001_initial_foundation
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase2_ingestion_provenance"
down_revision: str | Sequence[str] | None = "0001_initial_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Enhance data_sources with provenance, terms, and automated connector metadata.
    op.add_column("data_sources", sa.Column("dataset_type", sa.String(length=60), nullable=True))
    op.add_column("data_sources", sa.Column("format_scope", sa.String(length=40), nullable=True))
    op.add_column(
        "data_sources",
        sa.Column("schema_version", sa.String(length=32), nullable=False, server_default="1.0"),
    )
    op.add_column("data_sources", sa.Column("collection_date", sa.Date(), nullable=True))
    op.add_column("data_sources", sa.Column("terms_notes", sa.Text(), nullable=True))
    op.add_column("data_sources", sa.Column("connector_type", sa.String(length=60), nullable=True))
    op.add_column(
        "data_sources",
        sa.Column("is_automated", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "data_sources",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )

    # Enhance ingestion_jobs with batching, storage URIs, schema detection, and quality counters.
    op.add_column("ingestion_jobs", sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("ingestion_jobs", sa.Column("raw_storage_uri", sa.String(length=500), nullable=True))
    op.add_column("ingestion_jobs", sa.Column("staging_parquet_uri", sa.String(length=500), nullable=True))
    op.add_column("ingestion_jobs", sa.Column("quarantine_report_uri", sa.String(length=500), nullable=True))
    op.add_column(
        "ingestion_jobs",
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column("ingestion_jobs", sa.Column("detected_mime_type", sa.String(length=120), nullable=True))
    op.add_column(
        "ingestion_jobs",
        sa.Column("schema_version", sa.String(length=32), nullable=False, server_default="1.0"),
    )
    op.add_column("ingestion_jobs", sa.Column("collection_date", sa.Date(), nullable=True))
    op.add_column(
        "ingestion_jobs",
        sa.Column("records_warning", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("records_rejected", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("records_duplicate", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("unmatched_players", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("unmatched_teams", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("missing_match_records", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("reconciliation_issues", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("detected_schema", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("preview_rows", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("quality_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("provenance_meta", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(op.f("ix_ingestion_jobs_batch_id"), "ingestion_jobs", ["batch_id"])

    # Add source_match_key to matches for cross-dataset match linking.
    op.add_column("matches", sa.Column("source_match_key", sa.String(length=120), nullable=True))
    op.create_index(op.f("ix_matches_source_match_key"), "matches", ["source_match_key"], unique=True)

    # Row-level / file-level validation and quarantine issues.
    op.create_table(
        "ingestion_issues",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=True),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("rule_code", sa.String(length=80), nullable=False),
        sa.Column("field_name", sa.String(length=80), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("raw_record", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(
            ["ingestion_job_id"],
            ["ingestion_jobs.id"],
            name=op.f("fk_ingestion_issues_ingestion_job_id_ingestion_jobs"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(op.f("ix_ingestion_issues_ingestion_job_id"), "ingestion_issues", ["ingestion_job_id"])
    op.create_index(op.f("ix_ingestion_issues_severity"), "ingestion_issues", ["severity"])
    op.create_index(op.f("ix_ingestion_issues_rule_code"), "ingestion_issues", ["rule_code"])

    # External entity mapping log (players/teams/competitions/matches).
    op.create_table(
        "external_source_mappings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("external_key", sa.String(length=160), nullable=False),
        sa.Column("external_name", sa.String(length=200), nullable=True),
        sa.Column("canonical_entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("match_status", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["data_sources.id"],
            name=op.f("fk_external_source_mappings_data_source_id_data_sources"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "data_source_id", "entity_type", "external_key", name="uq_ext_map_source_type_key"
        ),
    )
    op.create_index(
        op.f("ix_external_source_mappings_data_source_id"),
        "external_source_mappings",
        ["data_source_id"],
    )
    op.create_index(
        op.f("ix_external_source_mappings_entity_type"),
        "external_source_mappings",
        ["entity_type"],
    )
    op.create_index(
        op.f("ix_external_source_mappings_external_key"),
        "external_source_mappings",
        ["external_key"],
    )
    op.create_index(
        op.f("ix_external_source_mappings_match_status"),
        "external_source_mappings",
        ["match_status"],
    )
    op.create_index(
        op.f("ix_external_source_mappings_canonical_entity_id"),
        "external_source_mappings",
        ["canonical_entity_id"],
    )

    op.create_table(
        "scorecard_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("match_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("innings_number", sa.Integer(), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("discipline", sa.String(length=24), nullable=False),
        sa.Column("runs", sa.Integer(), nullable=False),
        sa.Column("balls", sa.Integer(), nullable=False),
        sa.Column("wickets", sa.Integer(), nullable=False),
        sa.Column("innings_total", sa.Integer(), nullable=True),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_scorecard_entries_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name=op.f("fk_scorecard_entries_player_id_players"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_job_id"],
            ["ingestion_jobs.id"],
            name=op.f("fk_scorecard_entries_ingestion_job_id_ingestion_jobs"),
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "match_id",
            "innings_number",
            "player_id",
            "discipline",
            name="uq_scorecard_match_inn_player_disc",
        ),
    )
    op.create_index(op.f("ix_scorecard_entries_match_id"), "scorecard_entries", ["match_id"])
    op.create_index(op.f("ix_scorecard_entries_player_id"), "scorecard_entries", ["player_id"])

    op.create_table(
        "player_stat_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("format_code", sa.String(length=24), nullable=False),
        sa.Column("competition_name", sa.String(length=160), nullable=False),
        sa.Column("season_label", sa.String(length=40), nullable=False),
        sa.Column("matches_played", sa.Integer(), nullable=False),
        sa.Column("runs_scored", sa.Integer(), nullable=False),
        sa.Column("wickets_taken", sa.Integer(), nullable=False),
        sa.Column("batting_average", sa.Float(), nullable=True),
        sa.Column("strike_rate", sa.Float(), nullable=True),
        sa.Column("economy_rate", sa.Float(), nullable=True),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name=op.f("fk_player_stat_records_player_id_players"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_job_id"],
            ["ingestion_jobs.id"],
            name=op.f("fk_player_stat_records_ingestion_job_id_ingestion_jobs"),
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "player_id",
            "format_code",
            "competition_name",
            "season_label",
            name="uq_player_stat_scope",
        ),
    )
    op.create_index(op.f("ix_player_stat_records_player_id"), "player_stat_records", ["player_id"])
    op.create_index(op.f("ix_player_stat_records_format_code"), "player_stat_records", ["format_code"])

    op.create_table(
        "auction_candidates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("competition_name", sa.String(length=160), nullable=False),
        sa.Column("season_label", sa.String(length=40), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("player_name", sa.String(length=160), nullable=False),
        sa.Column("country", sa.String(length=80), nullable=True),
        sa.Column("registered_role", sa.String(length=40), nullable=True),
        sa.Column("base_price", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=12), nullable=False),
        sa.Column("is_overseas", sa.Boolean(), nullable=False),
        sa.Column("capped_status", sa.String(length=24), nullable=True),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name=op.f("fk_auction_candidates_player_id_players"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_job_id"],
            ["ingestion_jobs.id"],
            name=op.f("fk_auction_candidates_ingestion_job_id_ingestion_jobs"),
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "competition_name",
            "season_label",
            "player_name",
            name="uq_auction_candidate_comp_season_name",
        ),
    )
    op.create_index(
        op.f("ix_auction_candidates_competition_name"),
        "auction_candidates",
        ["competition_name"],
    )
    op.create_index(
        op.f("ix_auction_candidates_season_label"), "auction_candidates", ["season_label"]
    )
    op.create_index(op.f("ix_auction_candidates_player_id"), "auction_candidates", ["player_id"])


def downgrade() -> None:
    op.drop_table("auction_candidates")
    op.drop_table("player_stat_records")
    op.drop_table("scorecard_entries")
    op.drop_table("external_source_mappings")
    op.drop_table("ingestion_issues")

    op.drop_index(op.f("ix_matches_source_match_key"), table_name="matches")
    op.drop_column("matches", "source_match_key")

    op.drop_index(op.f("ix_ingestion_jobs_batch_id"), table_name="ingestion_jobs")
    for col in [
        "confirmed_at",
        "provenance_meta",
        "quality_report",
        "preview_rows",
        "detected_schema",
        "reconciliation_issues",
        "missing_match_records",
        "unmatched_teams",
        "unmatched_players",
        "records_duplicate",
        "records_rejected",
        "records_warning",
        "collection_date",
        "schema_version",
        "detected_mime_type",
        "file_size_bytes",
        "quarantine_report_uri",
        "staging_parquet_uri",
        "raw_storage_uri",
        "batch_id",
    ]:
        op.drop_column("ingestion_jobs", col)

    for col in [
        "is_active",
        "is_automated",
        "connector_type",
        "terms_notes",
        "collection_date",
        "schema_version",
        "format_scope",
        "dataset_type",
    ]:
        op.drop_column("data_sources", col)
