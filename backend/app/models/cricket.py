"""Canonical cricket reference, match, innings, appearance, and delivery models."""

import uuid
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, UniqueConstraint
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
    """Ball-by-ball delivery foundation table (mirrored/partitioned into Parquet in Phase 2+)."""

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
