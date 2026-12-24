"""Phase 7 Auction Intelligence, configurable rules, tenant requirements, shortlists & audit models."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDTimestampMixin


class AuctionSeasonRule(Base, UUIDTimestampMixin):
    """Configurable auction rules per competition and season (never hardcoded permanently)."""

    __tablename__ = "auction_season_rules"
    __table_args__ = (
        UniqueConstraint("competition_name", "season_label", name="uq_auction_rule_comp_season"),
    )

    competition_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    season_label: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="INR_LAKHS")
    default_purse: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=12000.0)
    min_squad_size: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    max_squad_size: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    max_overseas: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    min_bid_increment: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=5.0)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class FranchiseAuctionConfig(Base, UUIDTimestampMixin):
    """Tenant-private franchise auction requirements, purse, squad slots & role priorities."""

    __tablename__ = "franchise_auction_configs"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "competition_name",
            "season_label",
            name="uq_franchise_cfg_org_comp_season",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    competition_name: Mapped[str] = mapped_column(String(160), nullable=False)
    season_label: Mapped[str] = mapped_column(String(40), nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="INR_LAKHS")
    total_purse_remaining: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=5000.0)
    current_squad_size: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    current_overseas_count: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_squad_size: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    min_squad_size: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    max_overseas: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    players_needed_total: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    required_roles: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    priority_positions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    backup_requirements: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    custom_restrictions: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class HistoricalAuctionPrice(Base, UUIDTimestampMixin):
    """Historical auction sale prices used as transparent valuation comparables."""

    __tablename__ = "historical_auction_prices"
    __table_args__ = (
        Index("ix_hist_auction_comp_role", "competition_name", "role"),
    )

    player_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    player_name: Mapped[str] = mapped_column(String(160), nullable=False)
    competition_name: Mapped[str] = mapped_column(String(160), nullable=False)
    season_label: Mapped[str] = mapped_column(String(40), nullable=False)
    role: Mapped[str | None] = mapped_column(String(60), nullable=True)
    base_price: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    sold_price: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="INR_LAKHS")
    is_overseas: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sold_status: Mapped[str] = mapped_column(String(24), nullable=False, default="SOLD")
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )


class FranchiseShortlistItem(Base, UUIDTimestampMixin):
    """Tenant-private franchise shortlist with mandatory human approval gate for bid plans."""

    __tablename__ = "franchise_shortlist_items"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "player_id",
            "competition_name",
            "season_label",
            name="uq_shortlist_org_player_comp_season",
        ),
        Index("ix_shortlist_org_comp_season", "organization_id", "competition_name", "season_label"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    player_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    auction_candidate_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auction_candidates.id", ondelete="SET NULL"),
        nullable=True,
    )
    competition_name: Mapped[str] = mapped_column(String(160), nullable=False)
    season_label: Mapped[str] = mapped_column(String(40), nullable=False)
    target_role: Mapped[str | None] = mapped_column(String(60), nullable=True)
    priority_tier: Mapped[str] = mapped_column(String(24), nullable=False, default="HIGH")
    is_backup_for_role: Mapped[str | None] = mapped_column(String(60), nullable=True)
    backup_player_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    human_approval_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING_REVIEW"
    )
    human_max_bid_override: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    approved_by_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class AuctionAuditEntry(Base, UUIDTimestampMixin):
    """Immutable audit log of auction pool resolutions, shortlist edits, and human approvals."""

    __tablename__ = "auction_audit_entries"
    __table_args__ = (
        Index("ix_auction_audit_org", "organization_id"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    action_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(80), nullable=False)
    actor_label: Mapped[str] = mapped_column(String(120), nullable=False, default="franchise_analyst")
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
