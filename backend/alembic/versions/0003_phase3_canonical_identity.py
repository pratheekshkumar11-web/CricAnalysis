"""Phase 3 canonical cricket schema, player identity, dismissals, scorecards, and provenance.

Revision ID: 0003_phase3_canonical_identity
Revises: 0002_phase2_ingestion_provenance
Create Date: 2026-12-16
"""

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase3_canonical_identity"
down_revision: str | Sequence[str] | None = "0002_phase2_ingestion_provenance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Reference formats table seeded with all supported cricket formats
    cricket_formats = op.create_table(
        "cricket_formats",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("balls_per_over", sa.Integer(), nullable=False),
        sa.Column("default_scheduled_balls", sa.Integer(), nullable=True),
        sa.Column("is_multi_innings", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("code", name=op.f("uq_cricket_formats_code")),
    )
    now = datetime.now(timezone.utc)
    op.bulk_insert(
        cricket_formats,
        [
            {"id": uuid.uuid4(), "created_at": now, "updated_at": now, "code": "T10", "name": "T10", "balls_per_over": 6, "default_scheduled_balls": 60, "is_multi_innings": False},
            {"id": uuid.uuid4(), "created_at": now, "updated_at": now, "code": "T20", "name": "T20", "balls_per_over": 6, "default_scheduled_balls": 120, "is_multi_innings": False},
            {"id": uuid.uuid4(), "created_at": now, "updated_at": now, "code": "HUNDRED", "name": "The Hundred", "balls_per_over": 5, "default_scheduled_balls": 100, "is_multi_innings": False},
            {"id": uuid.uuid4(), "created_at": now, "updated_at": now, "code": "ODI", "name": "ODI", "balls_per_over": 6, "default_scheduled_balls": 300, "is_multi_innings": False},
            {"id": uuid.uuid4(), "created_at": now, "updated_at": now, "code": "TEST", "name": "Test", "balls_per_over": 6, "default_scheduled_balls": None, "is_multi_innings": True},
            {"id": uuid.uuid4(), "created_at": now, "updated_at": now, "code": "FC", "name": "First Class", "balls_per_over": 6, "default_scheduled_balls": None, "is_multi_innings": True},
            {"id": uuid.uuid4(), "created_at": now, "updated_at": now, "code": "LIST_A", "name": "List A", "balls_per_over": 6, "default_scheduled_balls": 300, "is_multi_innings": False},
            {"id": uuid.uuid4(), "created_at": now, "updated_at": now, "code": "OTHER", "name": "Other", "balls_per_over": 6, "default_scheduled_balls": None, "is_multi_innings": False},
        ],
    )

    # 2. Venues & Competition-Team Mapping
    op.create_table(
        "venues",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("canonical_name", sa.String(length=160), nullable=False),
        sa.Column("normalized_name", sa.String(length=160), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("country", sa.String(length=80), nullable=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], name=op.f("fk_venues_source_id_data_sources"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"], name=op.f("fk_venues_ingestion_job_id_ingestion_jobs"), ondelete="SET NULL"),
        sa.UniqueConstraint("normalized_name", "city", name="uq_venues_norm_city"),
    )
    op.create_index(op.f("ix_venues_normalized_name"), "venues", ["normalized_name"])

    op.create_table(
        "competition_team_mapping",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("season_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["competition_id"], ["competitions.id"], name=op.f("fk_competition_team_mapping_competition_id_competitions"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["season_id"], ["seasons.id"], name=op.f("fk_competition_team_mapping_season_id_seasons"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], name=op.f("fk_competition_team_mapping_team_id_teams"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], name=op.f("fk_competition_team_mapping_source_id_data_sources"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"], name=op.f("fk_competition_team_mapping_ingestion_job_id_ingestion_jobs"), ondelete="SET NULL"),
        sa.UniqueConstraint("competition_id", "season_id", "team_id", name="uq_comp_season_team"),
    )
    op.create_index(op.f("ix_competition_team_mapping_competition_id"), "competition_team_mapping", ["competition_id"])
    op.create_index(op.f("ix_competition_team_mapping_season_id"), "competition_team_mapping", ["season_id"])
    op.create_index(op.f("ix_competition_team_mapping_team_id"), "competition_team_mapping", ["team_id"])

    # 3. Enhance existing reference/match/delivery tables with provenance & normalized fields
    for tbl in ("competitions", "teams"):
        op.add_column(tbl, sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.add_column(tbl, sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key(op.f(f"fk_{tbl}_source_id_data_sources"), tbl, "data_sources", ["source_id"], ["id"], ondelete="SET NULL")
        op.create_foreign_key(op.f(f"fk_{tbl}_ingestion_job_id_ingestion_jobs"), tbl, "ingestion_jobs", ["ingestion_job_id"], ["id"], ondelete="SET NULL")

    op.add_column("competitions", sa.Column("transformation_version", sa.String(length=32), nullable=False, server_default="1.0"))
    op.add_column("competitions", sa.Column("validation_status", sa.String(length=40), nullable=False, server_default="VALIDATED"))
    op.add_column("teams", sa.Column("normalized_name", sa.String(length=160), nullable=True))
    op.create_index(op.f("ix_teams_normalized_name"), "teams", ["normalized_name"])

    op.add_column("players", sa.Column("normalized_name", sa.String(length=160), nullable=True))
    op.add_column("players", sa.Column("identity_status", sa.String(length=32), nullable=False, server_default="PROVISIONAL"))
    op.add_column("players", sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("players", sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("players", sa.Column("transformation_version", sa.String(length=32), nullable=False, server_default="1.0"))
    op.add_column("players", sa.Column("validation_status", sa.String(length=40), nullable=False, server_default="VALIDATED"))
    op.create_index(op.f("ix_players_normalized_name"), "players", ["normalized_name"])
    op.create_index(op.f("ix_players_identity_status"), "players", ["identity_status"])
    op.create_foreign_key(op.f("fk_players_source_id_data_sources"), "players", "data_sources", ["source_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key(op.f("fk_players_ingestion_job_id_ingestion_jobs"), "players", "ingestion_jobs", ["ingestion_job_id"], ["id"], ondelete="SET NULL")

    op.add_column("matches", sa.Column("venue_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("matches", sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("matches", sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("matches", sa.Column("original_record_ref", sa.String(length=160), nullable=True))
    op.add_column("matches", sa.Column("transformation_version", sa.String(length=32), nullable=False, server_default="1.0"))
    op.add_column("matches", sa.Column("validation_status", sa.String(length=40), nullable=False, server_default="VALIDATED"))
    op.create_index(op.f("ix_matches_venue_id"), "matches", ["venue_id"])
    op.create_foreign_key(op.f("fk_matches_venue_id_venues"), "matches", "venues", ["venue_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key(op.f("fk_matches_source_id_data_sources"), "matches", "data_sources", ["source_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key(op.f("fk_matches_ingestion_job_id_ingestion_jobs"), "matches", "ingestion_jobs", ["ingestion_job_id"], ["id"], ondelete="SET NULL")

    op.add_column("innings", sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("innings", sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("innings", sa.Column("transformation_version", sa.String(length=32), nullable=False, server_default="1.0"))
    op.add_column("innings", sa.Column("validation_status", sa.String(length=40), nullable=False, server_default="VALIDATED"))
    op.create_foreign_key(op.f("fk_innings_source_id_data_sources"), "innings", "data_sources", ["source_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key(op.f("fk_innings_ingestion_job_id_ingestion_jobs"), "innings", "ingestion_jobs", ["ingestion_job_id"], ["id"], ondelete="SET NULL")

    op.add_column("player_appearances", sa.Column("batting_position", sa.Integer(), nullable=True))
    op.add_column("player_appearances", sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("player_appearances", sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index(op.f("ix_player_appearances_team_id"), "player_appearances", ["team_id"])
    op.create_foreign_key(op.f("fk_player_appearances_source_id_data_sources"), "player_appearances", "data_sources", ["source_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key(op.f("fk_player_appearances_ingestion_job_id_ingestion_jobs"), "player_appearances", "ingestion_jobs", ["ingestion_job_id"], ["id"], ondelete="SET NULL")

    op.add_column("deliveries", sa.Column("legal_ball_index", sa.Integer(), nullable=True))
    op.add_column("deliveries", sa.Column("penalty_runs", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("deliveries", sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("deliveries", sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("deliveries", sa.Column("original_record_ref", sa.String(length=160), nullable=True))
    op.add_column("deliveries", sa.Column("transformation_version", sa.String(length=32), nullable=False, server_default="1.0"))
    op.add_column("deliveries", sa.Column("validation_status", sa.String(length=40), nullable=False, server_default="VALIDATED"))
    op.create_index("ix_deliveries_innings_legal", "deliveries", ["innings_id", "is_legal_ball"])
    op.create_index("ix_deliveries_batter_bowler", "deliveries", ["batter_id", "bowler_id"])
    op.create_foreign_key(op.f("fk_deliveries_source_id_data_sources"), "deliveries", "data_sources", ["source_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key(op.f("fk_deliveries_ingestion_job_id_ingestion_jobs"), "deliveries", "ingestion_jobs", ["ingestion_job_id"], ["id"], ondelete="SET NULL")

    # 4. Normalized Player Identity & Attributes
    op.create_table(
        "player_aliases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("alias_name", sa.String(length=160), nullable=False),
        sa.Column("normalized_alias", sa.String(length=160), nullable=False),
        sa.Column("alias_type", sa.String(length=32), nullable=False),
        sa.Column("data_source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], name=op.f("fk_player_aliases_player_id_players"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"], name=op.f("fk_player_aliases_data_source_id_data_sources"), ondelete="SET NULL"),
        sa.UniqueConstraint("player_id", "normalized_alias", name="uq_player_alias_norm"),
    )
    op.create_index(op.f("ix_player_aliases_player_id"), "player_aliases", ["player_id"])
    op.create_index(op.f("ix_player_aliases_normalized_alias"), "player_aliases", ["normalized_alias"])

    op.create_table(
        "player_external_ids",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("data_source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("external_id", sa.String(length=160), nullable=False),
        sa.Column("external_name", sa.String(length=160), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], name=op.f("fk_player_external_ids_player_id_players"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"], name=op.f("fk_player_external_ids_data_source_id_data_sources"), ondelete="CASCADE"),
        sa.UniqueConstraint("data_source_id", "external_id", name="uq_player_ext_source_id"),
    )
    op.create_index(op.f("ix_player_external_ids_player_id"), "player_external_ids", ["player_id"])
    op.create_index(op.f("ix_player_external_ids_data_source_id"), "player_external_ids", ["data_source_id"])
    op.create_index(op.f("ix_player_external_ids_external_id"), "player_external_ids", ["external_id"])

    op.create_table(
        "player_roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_code", sa.String(length=40), nullable=False),
        sa.Column("format_code", sa.String(length=24), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], name=op.f("fk_player_roles_player_id_players"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], name=op.f("fk_player_roles_source_id_data_sources"), ondelete="SET NULL"),
        sa.UniqueConstraint("player_id", "role_code", "format_code", name="uq_player_role_fmt"),
    )
    op.create_index(op.f("ix_player_roles_player_id"), "player_roles", ["player_id"])

    op.create_table(
        "player_batting_styles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batting_hand", sa.String(length=16), nullable=False),
        sa.Column("batting_style", sa.String(length=60), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], name=op.f("fk_player_batting_styles_player_id_players"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], name=op.f("fk_player_batting_styles_source_id_data_sources"), ondelete="SET NULL"),
        sa.UniqueConstraint("player_id", "batting_style", name="uq_player_bat_style"),
    )
    op.create_index(op.f("ix_player_batting_styles_player_id"), "player_batting_styles", ["player_id"])

    op.create_table(
        "player_bowling_styles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("bowling_arm", sa.String(length=16), nullable=True),
        sa.Column("bowling_type", sa.String(length=16), nullable=False),
        sa.Column("bowling_style", sa.String(length=80), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], name=op.f("fk_player_bowling_styles_player_id_players"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], name=op.f("fk_player_bowling_styles_source_id_data_sources"), ondelete="SET NULL"),
        sa.UniqueConstraint("player_id", "bowling_style", name="uq_player_bowl_style"),
    )
    op.create_index(op.f("ix_player_bowling_styles_player_id"), "player_bowling_styles", ["player_id"])

    # 5. Match Teams, Dismissals, Scorecards, Player Match Stats
    op.create_table(
        "match_teams",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("match_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_slot", sa.Integer(), nullable=False),
        sa.Column("is_winner", sa.Boolean(), nullable=False),
        sa.Column("is_toss_winner", sa.Boolean(), nullable=False),
        sa.Column("toss_decision", sa.String(length=16), nullable=True),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], name=op.f("fk_match_teams_match_id_matches"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], name=op.f("fk_match_teams_team_id_teams"), ondelete="RESTRICT"),
        sa.UniqueConstraint("match_id", "team_id", name="uq_match_teams_match_team"),
        sa.CheckConstraint("team_slot IN (1, 2)", name="ck_match_team_slot"),
    )
    op.create_index(op.f("ix_match_teams_match_id"), "match_teams", ["match_id"])
    op.create_index(op.f("ix_match_teams_team_id"), "match_teams", ["team_id"])

    op.create_table(
        "dismissals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivery_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("match_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("innings_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dismissed_player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("bowler_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("fielder_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("dismissal_kind", sa.String(length=40), nullable=False),
        sa.Column("is_bowler_wicket", sa.Boolean(), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["delivery_id"], ["deliveries.id"], name=op.f("fk_dismissals_delivery_id_deliveries"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], name=op.f("fk_dismissals_match_id_matches"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["innings_id"], ["innings.id"], name=op.f("fk_dismissals_innings_id_innings"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["dismissed_player_id"], ["players.id"], name=op.f("fk_dismissals_dismissed_player_id_players"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["bowler_id"], ["players.id"], name=op.f("fk_dismissals_bowler_id_players"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["fielder_id"], ["players.id"], name=op.f("fk_dismissals_fielder_id_players"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], name=op.f("fk_dismissals_source_id_data_sources"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"], name=op.f("fk_dismissals_ingestion_job_id_ingestion_jobs"), ondelete="SET NULL"),
        sa.UniqueConstraint("delivery_id", name="uq_dismissals_delivery_id"),
    )
    op.create_index(op.f("ix_dismissals_delivery_id"), "dismissals", ["delivery_id"])
    op.create_index(op.f("ix_dismissals_match_id"), "dismissals", ["match_id"])
    op.create_index(op.f("ix_dismissals_innings_id"), "dismissals", ["innings_id"])
    op.create_index(op.f("ix_dismissals_dismissed_player_id"), "dismissals", ["dismissed_player_id"])
    op.create_index(op.f("ix_dismissals_bowler_id"), "dismissals", ["bowler_id"])

    op.create_table(
        "scorecards",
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
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("transformation_version", sa.String(length=32), nullable=False),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], name=op.f("fk_scorecards_match_id_matches"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], name=op.f("fk_scorecards_player_id_players"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], name=op.f("fk_scorecards_source_id_data_sources"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"], name=op.f("fk_scorecards_ingestion_job_id_ingestion_jobs"), ondelete="SET NULL"),
        sa.UniqueConstraint("match_id", "innings_number", "player_id", "discipline", name="uq_scorecards_match_inn_player_disc"),
    )
    op.create_index(op.f("ix_scorecards_match_id"), "scorecards", ["match_id"])
    op.create_index(op.f("ix_scorecards_player_id"), "scorecards", ["player_id"])

    op.create_table(
        "player_match_stats",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("match_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("runs_scored", sa.Integer(), nullable=False),
        sa.Column("balls_faced", sa.Integer(), nullable=False),
        sa.Column("fours", sa.Integer(), nullable=False),
        sa.Column("sixes", sa.Integer(), nullable=False),
        sa.Column("dismissals_suffered", sa.Integer(), nullable=False),
        sa.Column("balls_bowled", sa.Integer(), nullable=False),
        sa.Column("runs_conceded", sa.Integer(), nullable=False),
        sa.Column("wickets_credited", sa.Integer(), nullable=False),
        sa.Column("maidens", sa.Integer(), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("transformation_version", sa.String(length=32), nullable=False),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], name=op.f("fk_player_match_stats_match_id_matches"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], name=op.f("fk_player_match_stats_player_id_players"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], name=op.f("fk_player_match_stats_team_id_teams"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], name=op.f("fk_player_match_stats_source_id_data_sources"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"], name=op.f("fk_player_match_stats_ingestion_job_id_ingestion_jobs"), ondelete="SET NULL"),
        sa.UniqueConstraint("match_id", "player_id", name="uq_player_match_stats_mp"),
    )
    op.create_index(op.f("ix_player_match_stats_match_id"), "player_match_stats", ["match_id"])
    op.create_index(op.f("ix_player_match_stats_player_id"), "player_match_stats", ["player_id"])

    # 6. Data Management Governance Tables (Schema Mappings, Quality Reports, Identity Queue)
    op.create_table(
        "source_schema_mappings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dataset_type", sa.String(length=60), nullable=False),
        sa.Column("schema_version", sa.String(length=32), nullable=False),
        sa.Column("column_mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"], name=op.f("fk_source_schema_mappings_data_source_id_data_sources"), ondelete="CASCADE"),
        sa.UniqueConstraint("data_source_id", "dataset_type", "schema_version", name="uq_source_schema_ver"),
    )
    op.create_index(op.f("ix_source_schema_mappings_data_source_id"), "source_schema_mappings", ["data_source_id"])
    op.create_index(op.f("ix_source_schema_mappings_dataset_type"), "source_schema_mappings", ["dataset_type"])

    op.create_table(
        "data_quality_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("accepted_rows", sa.Integer(), nullable=False),
        sa.Column("rejected_rows", sa.Integer(), nullable=False),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False),
        sa.Column("missing_fields", sa.Integer(), nullable=False),
        sa.Column("unmatched_players", sa.Integer(), nullable=False),
        sa.Column("unmatched_teams", sa.Integer(), nullable=False),
        sa.Column("missing_match_records", sa.Integer(), nullable=False),
        sa.Column("reconciliation_issues", sa.Integer(), nullable=False),
        sa.Column("report_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"], name=op.f("fk_data_quality_reports_ingestion_job_id_ingestion_jobs"), ondelete="CASCADE"),
        sa.UniqueConstraint("ingestion_job_id", name="uq_quality_report_job"),
    )
    op.create_index(op.f("ix_data_quality_reports_ingestion_job_id"), "data_quality_reports", ["ingestion_job_id"])

    op.create_table(
        "identity_resolution_queue",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("raw_name", sa.String(length=160), nullable=False),
        sa.Column("normalized_name", sa.String(length=160), nullable=False),
        sa.Column("external_key", sa.String(length=160), nullable=True),
        sa.Column("provisional_player_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("raw_attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("candidate_matches", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("resolution_reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("resolved_player_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"], name=op.f("fk_identity_resolution_queue_data_source_id_data_sources"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"], name=op.f("fk_identity_resolution_queue_ingestion_job_id_ingestion_jobs"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["provisional_player_id"], ["players.id"], name=op.f("fk_identity_resolution_queue_provisional_player_id_players"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resolved_player_id"], ["players.id"], name=op.f("fk_identity_resolution_queue_resolved_player_id_players"), ondelete="SET NULL"),
    )
    op.create_index(op.f("ix_identity_resolution_queue_data_source_id"), "identity_resolution_queue", ["data_source_id"])
    op.create_index(op.f("ix_identity_resolution_queue_ingestion_job_id"), "identity_resolution_queue", ["ingestion_job_id"])
    op.create_index(op.f("ix_identity_resolution_queue_raw_name"), "identity_resolution_queue", ["raw_name"])
    op.create_index(op.f("ix_identity_resolution_queue_normalized_name"), "identity_resolution_queue", ["normalized_name"])
    op.create_index(op.f("ix_identity_resolution_queue_status"), "identity_resolution_queue", ["status"])


def downgrade() -> None:
    op.drop_table("identity_resolution_queue")
    op.drop_table("data_quality_reports")
    op.drop_table("source_schema_mappings")
    op.drop_table("player_match_stats")
    op.drop_table("scorecards")
    op.drop_table("dismissals")
    op.drop_table("match_teams")
    op.drop_table("player_bowling_styles")
    op.drop_table("player_batting_styles")
    op.drop_table("player_roles")
    op.drop_table("player_external_ids")
    op.drop_table("player_aliases")

    op.drop_constraint(op.f("fk_deliveries_ingestion_job_id_ingestion_jobs"), "deliveries", type_="foreignkey")
    op.drop_constraint(op.f("fk_deliveries_source_id_data_sources"), "deliveries", type_="foreignkey")
    op.drop_index("ix_deliveries_batter_bowler", table_name="deliveries")
    op.drop_index("ix_deliveries_innings_legal", table_name="deliveries")
    for col in ("validation_status", "transformation_version", "original_record_ref", "ingestion_job_id", "source_id", "penalty_runs", "legal_ball_index"):
        op.drop_column("deliveries", col)

    op.drop_constraint(op.f("fk_player_appearances_ingestion_job_id_ingestion_jobs"), "player_appearances", type_="foreignkey")
    op.drop_constraint(op.f("fk_player_appearances_source_id_data_sources"), "player_appearances", type_="foreignkey")
    op.drop_index(op.f("ix_player_appearances_team_id"), table_name="player_appearances")
    for col in ("ingestion_job_id", "source_id", "batting_position"):
        op.drop_column("player_appearances", col)

    op.drop_constraint(op.f("fk_innings_ingestion_job_id_ingestion_jobs"), "innings", type_="foreignkey")
    op.drop_constraint(op.f("fk_innings_source_id_data_sources"), "innings", type_="foreignkey")
    for col in ("validation_status", "transformation_version", "ingestion_job_id", "source_id"):
        op.drop_column("innings", col)

    op.drop_constraint(op.f("fk_matches_ingestion_job_id_ingestion_jobs"), "matches", type_="foreignkey")
    op.drop_constraint(op.f("fk_matches_source_id_data_sources"), "matches", type_="foreignkey")
    op.drop_constraint(op.f("fk_matches_venue_id_venues"), "matches", type_="foreignkey")
    op.drop_index(op.f("ix_matches_venue_id"), table_name="matches")
    for col in ("validation_status", "transformation_version", "original_record_ref", "ingestion_job_id", "source_id", "venue_id"):
        op.drop_column("matches", col)

    op.drop_constraint(op.f("fk_players_ingestion_job_id_ingestion_jobs"), "players", type_="foreignkey")
    op.drop_constraint(op.f("fk_players_source_id_data_sources"), "players", type_="foreignkey")
    op.drop_index(op.f("ix_players_identity_status"), table_name="players")
    op.drop_index(op.f("ix_players_normalized_name"), table_name="players")
    for col in ("validation_status", "transformation_version", "ingestion_job_id", "source_id", "identity_status", "normalized_name"):
        op.drop_column("players", col)

    op.drop_index(op.f("ix_teams_normalized_name"), table_name="teams")
    op.drop_column("teams", "normalized_name")
    op.drop_column("competitions", "validation_status")
    op.drop_column("competitions", "transformation_version")

    for tbl in ("teams", "competitions"):
        op.drop_constraint(op.f(f"fk_{tbl}_ingestion_job_id_ingestion_jobs"), tbl, type_="foreignkey")
        op.drop_constraint(op.f(f"fk_{tbl}_source_id_data_sources"), tbl, type_="foreignkey")
        op.drop_column(tbl, "ingestion_job_id")
        op.drop_column(tbl, "source_id")

    op.drop_table("competition_team_mapping")
    op.drop_table("venues")
    op.drop_table("cricket_formats")
