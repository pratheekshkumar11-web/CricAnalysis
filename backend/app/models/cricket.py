"""Canonical cricket reference, player identity, match, dismissal, and stats models."""

import uuid
from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDTimestampMixin


class CricketFormat(Base, UUIDTimestampMixin):
    """Supported cricket formats stored separately from competitions."""

    __tablename__ = "cricket_formats"

    code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    balls_per_over: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    default_scheduled_balls: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_multi_innings: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Competition(Base, UUIDTimestampMixin):
    """Cricket competition/league separated explicitly from format."""

    __tablename__ = "competitions"

    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    format_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    competition_tier: Mapped[str] = mapped_column(
        String(40), nullable=False, default="DOMESTIC"
    )
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )
    transformation_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="VALIDATED")


class Season(Base, UUIDTimestampMixin):
    """Season instance within a competition."""

    __tablename__ = "seasons"
    __table_args__ = (
        UniqueConstraint("competition_id", "label", name="uq_seasons_comp_label"),
    )

    competition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("competitions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(40), nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class Team(Base, UUIDTimestampMixin):
    """Canonical international, franchise, or domestic cricket team."""

    __tablename__ = "teams"

    canonical_name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    normalized_name: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    short_name: Mapped[str | None] = mapped_column(String(24), nullable=True)
    team_type: Mapped[str] = mapped_column(String(40), nullable=False, default="FRANCHISE")
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )


class Venue(Base, UUIDTimestampMixin):
    """Canonical cricket ground/stadium."""

    __tablename__ = "venues"
    __table_args__ = (
        UniqueConstraint("normalized_name", "city", name="uq_venues_norm_city"),
    )

    canonical_name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )


class CompetitionTeamMapping(Base, UUIDTimestampMixin):
    """Links teams participating in a specific competition and season."""

    __tablename__ = "competition_team_mapping"
    __table_args__ = (
        UniqueConstraint(
            "competition_id", "season_id", "team_id", name="uq_comp_season_team"
        ),
    )

    competition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("competitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    season_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )


class Player(Base, UUIDTimestampMixin):
    """Canonical player profile resolved across external datasets."""

    __tablename__ = "players"

    canonical_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    normalized_name: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    batting_style: Mapped[str | None] = mapped_column(String(40), nullable=True)
    bowling_style: Mapped[str | None] = mapped_column(String(60), nullable=True)
    primary_role: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    is_wicketkeeper: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    identity_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PROVISIONAL", index=True
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )
    transformation_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="VALIDATED")

    aliases: Mapped[list["PlayerAlias"]] = relationship(
        back_populates="player", cascade="all, delete-orphan"
    )
    external_ids: Mapped[list["PlayerExternalId"]] = relationship(
        back_populates="player", cascade="all, delete-orphan"
    )
    roles: Mapped[list["PlayerRole"]] = relationship(
        back_populates="player", cascade="all, delete-orphan"
    )
    batting_styles: Mapped[list["PlayerBattingStyle"]] = relationship(
        back_populates="player", cascade="all, delete-orphan"
    )
    bowling_styles: Mapped[list["PlayerBowlingStyle"]] = relationship(
        back_populates="player", cascade="all, delete-orphan"
    )


class PlayerAlias(Base, UUIDTimestampMixin):
    """Spelling variants, nicknames, and abbreviated forms linked to canonical players."""

    __tablename__ = "player_aliases"
    __table_args__ = (
        UniqueConstraint("player_id", "normalized_alias", name="uq_player_alias_norm"),
    )

    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alias_name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    alias_type: Mapped[str] = mapped_column(String(32), nullable=False, default="SPELLING")
    data_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    player: Mapped["Player"] = relationship(back_populates="aliases")


class PlayerExternalId(Base, UUIDTimestampMixin):
    """Verified or provisional source-specific external IDs for a canonical player."""

    __tablename__ = "player_external_ids"
    __table_args__ = (
        UniqueConstraint("data_source_id", "external_id", name="uq_player_ext_source_id"),
    )

    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    data_source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_id: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    external_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    player: Mapped["Player"] = relationship(back_populates="external_ids")


class PlayerRole(Base, UUIDTimestampMixin):
    """Normalized playing roles per player (and optional format)."""

    __tablename__ = "player_roles"
    __table_args__ = (
        UniqueConstraint("player_id", "role_code", "format_code", name="uq_player_role_fmt"),
    )

    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_code: Mapped[str] = mapped_column(String(40), nullable=False)
    format_code: Mapped[str] = mapped_column(String(24), nullable=False, default="ALL")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )

    player: Mapped["Player"] = relationship(back_populates="roles")


class PlayerBattingStyle(Base, UUIDTimestampMixin):
    """Normalized batting hand and style per player."""

    __tablename__ = "player_batting_styles"
    __table_args__ = (
        UniqueConstraint("player_id", "batting_style", name="uq_player_bat_style"),
    )

    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batting_hand: Mapped[str] = mapped_column(String(16), nullable=False)  # LHB / RHB
    batting_style: Mapped[str] = mapped_column(String(60), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )

    player: Mapped["Player"] = relationship(back_populates="batting_styles")


class PlayerBowlingStyle(Base, UUIDTimestampMixin):
    """Normalized bowling arm, pace/spin classification, and bowling style per player."""

    __tablename__ = "player_bowling_styles"
    __table_args__ = (
        UniqueConstraint("player_id", "bowling_style", name="uq_player_bowl_style"),
    )

    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bowling_arm: Mapped[str | None] = mapped_column(String(16), nullable=True)  # LEFT / RIGHT
    bowling_type: Mapped[str] = mapped_column(String(16), nullable=False)  # PACE / SPIN
    bowling_style: Mapped[str] = mapped_column(String(80), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )

    player: Mapped["Player"] = relationship(back_populates="bowling_styles")


class Match(Base, UUIDTimestampMixin):
    """Canonical cricket match metadata with full provenance."""

    __tablename__ = "matches"

    source_match_key: Mapped[str | None] = mapped_column(
        String(120), unique=True, nullable=True, index=True
    )
    competition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("competitions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    season_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seasons.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    format_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    match_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    venue_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True, index=True
    )
    venue_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    team1_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False
    )
    team2_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False
    )
    winner_team_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    scheduled_legal_balls: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_dls_revised: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )
    original_record_ref: Mapped[str | None] = mapped_column(String(160), nullable=True)
    transformation_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="VALIDATED")


class MatchTeam(Base, UUIDTimestampMixin):
    """Normalized participating teams per match (supports toss/winner queries)."""

    __tablename__ = "match_teams"
    __table_args__ = (
        UniqueConstraint("match_id", "team_id", name="uq_match_teams_match_team"),
        CheckConstraint("team_slot IN (1, 2)", name="ck_match_team_slot"),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    team_slot: Mapped[int] = mapped_column(Integer, nullable=False)
    is_winner: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_toss_winner: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    toss_decision: Mapped[str | None] = mapped_column(String(16), nullable=True)


class Innings(Base, UUIDTimestampMixin):
    """Match innings summary."""

    __tablename__ = "innings"
    __table_args__ = (
        UniqueConstraint("match_id", "innings_number", name="uq_innings_match_number"),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    innings_number: Mapped[int] = mapped_column(Integer, nullable=False)
    batting_team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False
    )
    bowling_team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False
    )
    target_runs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wickets_lost: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    legal_balls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )
    transformation_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="VALIDATED")


class PlayerAppearance(Base, UUIDTimestampMixin):
    """Playing XI / squad appearance record for a match."""

    __tablename__ = "player_appearances"
    __table_args__ = (
        UniqueConstraint("match_id", "player_id", name="uq_appearance_match_player"),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    batting_position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_captain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_wicketkeeper: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )


class Delivery(Base, UUIDTimestampMixin):
    """Ball-by-ball delivery canonical table with extras breakdown and provenance."""

    __tablename__ = "deliveries"
    __table_args__ = (
        UniqueConstraint(
            "innings_id", "over_number", "ball_sequence", name="uq_deliveries_innings_seq"
        ),
        Index("ix_deliveries_innings_legal", "innings_id", "is_legal_ball"),
        Index("ix_deliveries_batter_bowler", "batter_id", "bowler_id"),
    )

    innings_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("innings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    over_number: Mapped[int] = mapped_column(Integer, nullable=False)
    ball_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    legal_ball_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    batter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    non_striker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="RESTRICT"), nullable=True
    )
    bowler_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    batter_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extra_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    penalty_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extra_type: Mapped[str | None] = mapped_column(String(24), nullable=True)
    is_legal_ball: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_wicket: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dismissal_kind: Mapped[str | None] = mapped_column(String(40), nullable=True)
    dismissed_player_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="RESTRICT"), nullable=True
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )
    original_record_ref: Mapped[str | None] = mapped_column(String(160), nullable=True)
    transformation_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="VALIDATED")


class Dismissal(Base, UUIDTimestampMixin):
    """Normalized dismissal record separating bowler-credited wickets from non-bowler dismissals."""

    __tablename__ = "dismissals"
    __table_args__ = (
        UniqueConstraint("delivery_id", name="uq_dismissals_delivery_id"),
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
    dismissed_player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    bowler_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    fielder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="RESTRICT"), nullable=True
    )
    dismissal_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    is_bowler_wicket: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )


class ScorecardEntry(Base, UUIDTimestampMixin):
    """Legacy Phase 2 scorecard line item (kept for backward compatibility)."""

    __tablename__ = "scorecard_entries"
    __table_args__ = (
        UniqueConstraint(
            "match_id",
            "innings_number",
            "player_id",
            "discipline",
            name="uq_scorecard_match_inn_player_disc",
        ),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    innings_number: Mapped[int] = mapped_column(Integer, nullable=False)
    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    discipline: Mapped[str] = mapped_column(String(24), nullable=False)
    runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    balls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wickets: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    innings_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )


class Scorecard(Base, UUIDTimestampMixin):
    """Canonical imported match scorecard table used for delivery reconciliation."""

    __tablename__ = "scorecards"
    __table_args__ = (
        UniqueConstraint(
            "match_id",
            "innings_number",
            "player_id",
            "discipline",
            name="uq_scorecards_match_inn_player_disc",
        ),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    innings_number: Mapped[int] = mapped_column(Integer, nullable=False)
    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    discipline: Mapped[str] = mapped_column(String(24), nullable=False)  # BATTING / BOWLING
    runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    balls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wickets: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    innings_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )
    transformation_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="VALIDATED")


class PlayerMatchStats(Base, UUIDTimestampMixin):
    """Canonical per-match player batting & bowling summary reconciled from deliveries."""

    __tablename__ = "player_match_stats"
    __table_args__ = (
        UniqueConstraint("match_id", "player_id", name="uq_player_match_stats_mp"),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    runs_scored: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    balls_faced: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fours: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sixes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dismissals_suffered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    balls_bowled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    runs_conceded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wickets_credited: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    maidens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True
    )
    transformation_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="VALIDATED")


class PlayerStatRecord(Base, UUIDTimestampMixin):
    """Imported aggregate player statistics summary with source provenance."""

    __tablename__ = "player_stat_records"
    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "format_code",
            "competition_name",
            "season_label",
            name="uq_player_stat_scope",
        ),
    )

    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    format_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    competition_name: Mapped[str] = mapped_column(String(160), nullable=False)
    season_label: Mapped[str] = mapped_column(String(40), nullable=False)
    matches_played: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    runs_scored: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wickets_taken: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    batting_average: Mapped[float | None] = mapped_column(Float, nullable=True)
    strike_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    economy_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )


class AuctionCandidate(Base, UUIDTimestampMixin):
    """Official auction register entry imported from verified auction lists."""

    __tablename__ = "auction_candidates"
    __table_args__ = (
        UniqueConstraint(
            "competition_name",
            "season_label",
            "player_name",
            name="uq_auction_candidate_comp_season_name",
        ),
    )

    competition_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    season_label: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    player_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    player_name: Mapped[str] = mapped_column(String(160), nullable=False)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    registered_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    base_price: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(12), nullable=False, default="INR")
    is_overseas: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    capped_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    player_category: Mapped[str | None] = mapped_column(String(60), nullable=True)
    registration_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    match_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="MATCHED_AUTO", index=True
    )
    availability_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="REGISTERED"
    )
    candidate_attributes: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
