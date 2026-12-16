"""Initial Phase 1 foundation tables.

Revision ID: 0001_initial_foundation
Revises: None
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_foundation"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("organization_type", sa.String(length=40), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("slug", name=op.f("uq_organizations_slug")),
    )
    op.create_index(op.f("ix_organizations_slug"), "organizations", ["slug"])

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"])

    op.create_table(
        "organization_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=50), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_organization_memberships_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_organization_memberships_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_membership_org_user"),
    )
    op.create_index(
        op.f("ix_organization_memberships_organization_id"),
        "organization_memberships",
        ["organization_id"],
    )
    op.create_index(
        op.f("ix_organization_memberships_user_id"),
        "organization_memberships",
        ["user_id"],
    )

    op.create_table(
        "data_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("provider", sa.String(length=120), nullable=True),
        sa.Column("license_name", sa.String(length=120), nullable=True),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.UniqueConstraint("name", name=op.f("uq_data_sources_name")),
    )

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_hash_sha256", sa.String(length=64), nullable=True),
        sa.Column("dataset_type", sa.String(length=60), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("records_total", sa.Integer(), nullable=False),
        sa.Column("records_valid", sa.Integer(), nullable=False),
        sa.Column("records_quarantined", sa.Integer(), nullable=False),
        sa.Column("column_mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["data_sources.id"],
            name=op.f("fk_ingestion_jobs_data_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            ["users.id"],
            name=op.f("fk_ingestion_jobs_uploaded_by_user_id_users"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        op.f("ix_ingestion_jobs_data_source_id"), "ingestion_jobs", ["data_source_id"]
    )
    op.create_index(
        op.f("ix_ingestion_jobs_file_hash_sha256"), "ingestion_jobs", ["file_hash_sha256"]
    )
    op.create_index(op.f("ix_ingestion_jobs_status"), "ingestion_jobs", ["status"])

    op.create_table(
        "competitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("format_code", sa.String(length=24), nullable=False),
        sa.Column("competition_tier", sa.String(length=40), nullable=False),
        sa.Column("country", sa.String(length=80), nullable=True),
        sa.UniqueConstraint("name", name=op.f("uq_competitions_name")),
    )
    op.create_index(op.f("ix_competitions_format_code"), "competitions", ["format_code"])

    op.create_table(
        "seasons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.String(length=40), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["competition_id"],
            ["competitions.id"],
            name=op.f("fk_seasons_competition_id_competitions"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("competition_id", "label", name="uq_seasons_comp_label"),
    )
    op.create_index(op.f("ix_seasons_competition_id"), "seasons", ["competition_id"])

    op.create_table(
        "teams",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("canonical_name", sa.String(length=160), nullable=False),
        sa.Column("short_name", sa.String(length=24), nullable=True),
        sa.Column("team_type", sa.String(length=40), nullable=False),
        sa.UniqueConstraint("canonical_name", name=op.f("uq_teams_canonical_name")),
    )

    op.create_table(
        "players",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("canonical_name", sa.String(length=160), nullable=False),
        sa.Column("country", sa.String(length=80), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("batting_style", sa.String(length=40), nullable=True),
        sa.Column("bowling_style", sa.String(length=60), nullable=True),
        sa.Column("primary_role", sa.String(length=40), nullable=True),
        sa.Column("is_wicketkeeper", sa.Boolean(), nullable=False),
    )
    op.create_index(op.f("ix_players_canonical_name"), "players", ["canonical_name"])
    op.create_index(op.f("ix_players_country"), "players", ["country"])
    op.create_index(op.f("ix_players_primary_role"), "players", ["primary_role"])

    op.create_table(
        "matches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("season_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("format_code", sa.String(length=24), nullable=False),
        sa.Column("match_date", sa.Date(), nullable=False),
        sa.Column("venue_name", sa.String(length=160), nullable=True),
        sa.Column("team1_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team2_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("winner_team_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scheduled_legal_balls", sa.Integer(), nullable=True),
        sa.Column("is_dls_revised", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["competition_id"],
            ["competitions.id"],
            name=op.f("fk_matches_competition_id_competitions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["season_id"],
            ["seasons.id"],
            name=op.f("fk_matches_season_id_seasons"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["team1_id"], ["teams.id"], name=op.f("fk_matches_team1_id_teams"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["team2_id"], ["teams.id"], name=op.f("fk_matches_team2_id_teams"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["winner_team_id"],
            ["teams.id"],
            name=op.f("fk_matches_winner_team_id_teams"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(op.f("ix_matches_competition_id"), "matches", ["competition_id"])
    op.create_index(op.f("ix_matches_format_code"), "matches", ["format_code"])
    op.create_index(op.f("ix_matches_match_date"), "matches", ["match_date"])
    op.create_index(op.f("ix_matches_season_id"), "matches", ["season_id"])

    op.create_table(
        "innings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("match_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("innings_number", sa.Integer(), nullable=False),
        sa.Column("batting_team_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("bowling_team_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_runs", sa.Integer(), nullable=True),
        sa.Column("total_runs", sa.Integer(), nullable=False),
        sa.Column("wickets_lost", sa.Integer(), nullable=False),
        sa.Column("legal_balls", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["batting_team_id"],
            ["teams.id"],
            name=op.f("fk_innings_batting_team_id_teams"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["bowling_team_id"],
            ["teams.id"],
            name=op.f("fk_innings_bowling_team_id_teams"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_innings_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("match_id", "innings_number", name="uq_innings_match_number"),
    )
    op.create_index(op.f("ix_innings_match_id"), "innings", ["match_id"])

    op.create_table(
        "player_appearances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("match_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_captain", sa.Boolean(), nullable=False),
        sa.Column("is_wicketkeeper", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_player_appearances_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name=op.f("fk_player_appearances_player_id_players"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name=op.f("fk_player_appearances_team_id_teams"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("match_id", "player_id", name="uq_appearance_match_player"),
    )
    op.create_index(op.f("ix_player_appearances_match_id"), "player_appearances", ["match_id"])
    op.create_index(
        op.f("ix_player_appearances_player_id"), "player_appearances", ["player_id"]
    )

    op.create_table(
        "deliveries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("innings_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("over_number", sa.Integer(), nullable=False),
        sa.Column("ball_sequence", sa.Integer(), nullable=False),
        sa.Column("batter_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("non_striker_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("bowler_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batter_runs", sa.Integer(), nullable=False),
        sa.Column("extra_runs", sa.Integer(), nullable=False),
        sa.Column("total_runs", sa.Integer(), nullable=False),
        sa.Column("extra_type", sa.String(length=24), nullable=True),
        sa.Column("is_legal_ball", sa.Boolean(), nullable=False),
        sa.Column("is_wicket", sa.Boolean(), nullable=False),
        sa.Column("dismissal_kind", sa.String(length=40), nullable=True),
        sa.Column("dismissed_player_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["batter_id"],
            ["players.id"],
            name=op.f("fk_deliveries_batter_id_players"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["bowler_id"],
            ["players.id"],
            name=op.f("fk_deliveries_bowler_id_players"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["dismissed_player_id"],
            ["players.id"],
            name=op.f("fk_deliveries_dismissed_player_id_players"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["innings_id"],
            ["innings.id"],
            name=op.f("fk_deliveries_innings_id_innings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["non_striker_id"],
            ["players.id"],
            name=op.f("fk_deliveries_non_striker_id_players"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "innings_id", "over_number", "ball_sequence", name="uq_deliveries_innings_seq"
        ),
    )
    op.create_index(op.f("ix_deliveries_batter_id"), "deliveries", ["batter_id"])
    op.create_index(op.f("ix_deliveries_bowler_id"), "deliveries", ["bowler_id"])
    op.create_index(op.f("ix_deliveries_innings_id"), "deliveries", ["innings_id"])


def downgrade() -> None:
    op.drop_table("deliveries")
    op.drop_table("player_appearances")
    op.drop_table("innings")
    op.drop_table("matches")
    op.drop_table("players")
    op.drop_table("teams")
    op.drop_table("seasons")
    op.drop_table("competitions")
    op.drop_table("ingestion_jobs")
    op.drop_table("data_sources")
    op.drop_table("organization_memberships")
    op.drop_table("users")
    op.drop_table("organizations")
