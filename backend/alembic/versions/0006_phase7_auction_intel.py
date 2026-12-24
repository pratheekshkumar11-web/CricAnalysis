"""Phase 7 auction rules, tenant configs, historical comps, shortlists & candidate extensions.

Revision ID: 0006_phase7_auction_intelligence
Revises: 0005_phase5_ml_reliability
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_phase7_auction_intel"
down_revision: str | Sequence[str] | None = "0005_phase5_ml_reliability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Extend existing auction_candidates with Phase 7 identity-review & provenance columns
    op.add_column("auction_candidates", sa.Column("player_category", sa.String(length=60), nullable=True))
    op.add_column("auction_candidates", sa.Column("registration_ref", sa.String(length=80), nullable=True))
    op.add_column(
        "auction_candidates",
        sa.Column("match_status", sa.String(length=32), nullable=False, server_default="MATCHED_AUTO"),
    )
    op.add_column(
        "auction_candidates",
        sa.Column("availability_status", sa.String(length=32), nullable=False, server_default="REGISTERED"),
    )
    op.add_column(
        "auction_candidates",
        sa.Column(
            "candidate_attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "auction_candidates",
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_auction_candidates_source_id_data_sources"),
        "auction_candidates",
        "data_sources",
        ["source_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_auction_candidates_match_status"), "auction_candidates", ["match_status"])

    op.create_table(
        "auction_season_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("competition_name", sa.String(length=160), nullable=False),
        sa.Column("season_label", sa.String(length=40), nullable=False),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("default_purse", sa.Numeric(14, 2), nullable=False),
        sa.Column("min_squad_size", sa.Integer(), nullable=False),
        sa.Column("max_squad_size", sa.Integer(), nullable=False),
        sa.Column("max_overseas", sa.Integer(), nullable=False),
        sa.Column("min_bid_increment", sa.Numeric(14, 2), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("competition_name", "season_label", name="uq_auction_rule_comp_season"),
    )
    op.create_index(op.f("ix_auction_season_rules_competition_name"), "auction_season_rules", ["competition_name"])
    op.create_index(op.f("ix_auction_season_rules_season_label"), "auction_season_rules", ["season_label"])

    op.create_table(
        "franchise_auction_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("competition_name", sa.String(length=160), nullable=False),
        sa.Column("season_label", sa.String(length=40), nullable=False),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("total_purse_remaining", sa.Numeric(14, 2), nullable=False),
        sa.Column("current_squad_size", sa.Integer(), nullable=False),
        sa.Column("current_overseas_count", sa.Integer(), nullable=False),
        sa.Column("max_squad_size", sa.Integer(), nullable=False),
        sa.Column("min_squad_size", sa.Integer(), nullable=False),
        sa.Column("max_overseas", sa.Integer(), nullable=False),
        sa.Column("players_needed_total", sa.Integer(), nullable=False),
        sa.Column("required_roles", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("priority_positions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("backup_requirements", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("custom_restrictions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_franchise_auction_configs_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "competition_name",
            "season_label",
            name="uq_franchise_cfg_org_comp_season",
        ),
    )
    op.create_index(op.f("ix_franchise_auction_configs_organization_id"), "franchise_auction_configs", ["organization_id"])

    op.create_table(
        "historical_auction_prices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("player_name", sa.String(length=160), nullable=False),
        sa.Column("competition_name", sa.String(length=160), nullable=False),
        sa.Column("season_label", sa.String(length=40), nullable=False),
        sa.Column("role", sa.String(length=60), nullable=True),
        sa.Column("base_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("sold_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("is_overseas", sa.Boolean(), nullable=False),
        sa.Column("sold_status", sa.String(length=24), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name=op.f("fk_historical_auction_prices_player_id_players"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_historical_auction_prices_source_id_data_sources"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(op.f("ix_historical_auction_prices_player_id"), "historical_auction_prices", ["player_id"])
    op.create_index("ix_hist_auction_comp_role", "historical_auction_prices", ["competition_name", "role"])

    op.create_table(
        "franchise_shortlist_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("player_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("auction_candidate_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("competition_name", sa.String(length=160), nullable=False),
        sa.Column("season_label", sa.String(length=40), nullable=False),
        sa.Column("target_role", sa.String(length=60), nullable=True),
        sa.Column("priority_tier", sa.String(length=24), nullable=False),
        sa.Column("is_backup_for_role", sa.String(length=60), nullable=True),
        sa.Column("backup_player_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("human_approval_status", sa.String(length=32), nullable=False),
        sa.Column("human_max_bid_override", sa.Numeric(14, 2), nullable=True),
        sa.Column("approved_by_name", sa.String(length=120), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_franchise_shortlist_items_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name=op.f("fk_franchise_shortlist_items_player_id_players"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["auction_candidate_id"],
            ["auction_candidates.id"],
            name=op.f("fk_franchise_shortlist_items_auction_candidate_id_auction_candidates"),
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "player_id",
            "competition_name",
            "season_label",
            name="uq_shortlist_org_player_comp_season",
        ),
    )
    op.create_index(op.f("ix_franchise_shortlist_items_organization_id"), "franchise_shortlist_items", ["organization_id"])
    op.create_index(op.f("ix_franchise_shortlist_items_player_id"), "franchise_shortlist_items", ["player_id"])
    op.create_index(
        "ix_shortlist_org_comp_season",
        "franchise_shortlist_items",
        ["organization_id", "competition_name", "season_label"],
    )

    op.create_table(
        "auction_audit_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action_type", sa.String(length=60), nullable=False),
        sa.Column("entity_type", sa.String(length=60), nullable=False),
        sa.Column("entity_id", sa.String(length=80), nullable=False),
        sa.Column("actor_label", sa.String(length=120), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_auction_audit_entries_organization_id_organizations"),
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_auction_audit_org", "auction_audit_entries", ["organization_id"])


def downgrade() -> None:
    op.drop_table("auction_audit_entries")
    op.drop_table("franchise_shortlist_items")
    op.drop_table("historical_auction_prices")
    op.drop_table("franchise_auction_configs")
    op.drop_table("auction_season_rules")
    op.drop_index(op.f("ix_auction_candidates_match_status"), table_name="auction_candidates")
    op.drop_constraint(
        op.f("fk_auction_candidates_source_id_data_sources"),
        "auction_candidates",
        type_="foreignkey",
    )
    op.drop_column("auction_candidates", "source_id")
    op.drop_column("auction_candidates", "candidate_attributes")
    op.drop_column("auction_candidates", "availability_status")
    op.drop_column("auction_candidates", "match_status")
    op.drop_column("auction_candidates", "registration_ref")
    op.drop_column("auction_candidates", "player_category")
