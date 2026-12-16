"""Canonical cricket reference, match, innings, scorecard, auction, and delivery models."""

import uuid
from datetime import date

from sqlalchemy import (
    Boolean,
    Date,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDTimestampMixin


class Competition(Base, UUIDTimestampMixin):
    """Cricket competition/league separated explicitly from format."""

    __tablename__ = "competitions"

    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    format_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    competition_tier: Mapped[str] = mapped_column(
        String(40), nullable=False, default="DOMESTIC"
    )
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)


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
    short_name: Mapped[str | None] = mapped_column(String(24), nullable=True)
    team_type: Mapped[str] = mapped_column(String(40), nullable=False, default="FRANCHISE")


class Player(Base, UUIDTimestampMixin):
    """Canonical player profile resolved across external datasets."""

    __tablename__ = "players"

    canonical_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    batting_style: Mapped[str | None] = mapped_column(String(40), nullable=True)
    bowling_style: Mapped[str | None] = mapped_column(String(60), nullable=True)
    primary_role: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    is_wicketkeeper: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Match(Base, UUIDTimestampMixin):
    """Canonical cricket match metadata."""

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
        UUID(as_uuid=True), ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False
    )
    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    is_captain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_wicketkeeper: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Delivery(Base, UUIDTimestampMixin):
    """Ball-by-ball delivery foundation table (mirrored/partitioned into Parquet)."""

    __tablename__ = "deliveries"
    __table_args__ = (
        UniqueConstraint(
            "innings_id", "over_number", "ball_sequence", name="uq_deliveries_innings_seq"
        ),
    )

    innings_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("innings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    over_number: Mapped[int] = mapped_column(Integer, nullable=False)
    ball_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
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
    total_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extra_type: Mapped[str | None] = mapped_column(String(24), nullable=True)
    is_legal_ball: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_wicket: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dismissal_kind: Mapped[str | None] = mapped_column(String(40), nullable=True)
    dismissed_player_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="RESTRICT"), nullable=True
    )


class ScorecardEntry(Base, UUIDTimestampMixin):
    """Imported match scorecard line item used for delivery reconciliation."""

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
    discipline: Mapped[str] = mapped_column(String(24), nullable=False)  # BATTING, BOWLING
    runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    balls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wickets: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    innings_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )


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
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
