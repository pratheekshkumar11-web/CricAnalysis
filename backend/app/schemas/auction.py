"""Pydantic v2 request/response contracts for Phase 7 Auction Intelligence & Decision Support."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class OrganizationCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    slug: str | None = Field(default=None, max_length=80)
    organization_type: str = Field(default="FRANCHISE", max_length=40)


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    organization_type: str
    is_active: bool


class SeasonRuleUpsertRequest(BaseModel):
    competition_name: str = Field(..., min_length=2, max_length=160)
    season_label: str = Field(..., min_length=2, max_length=40)
    currency: str = Field(default="INR_LAKHS", max_length=16)
    default_purse: float = Field(default=12000.0, ge=0.0)
    min_squad_size: int = Field(default=18, ge=1, le=50)
    max_squad_size: int = Field(default=25, ge=1, le=50)
    max_overseas: int = Field(default=8, ge=0, le=25)
    min_bid_increment: float = Field(default=5.0, ge=0.0)
    notes: str | None = Field(default=None, max_length=500)


class SeasonRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    competition_name: str
    season_label: str
    currency: str
    default_purse: float
    min_squad_size: int
    max_squad_size: int
    max_overseas: int
    min_bid_increment: float
    notes: str | None
    is_active: bool


class FranchiseConfigUpsertRequest(BaseModel):
    competition_name: str = Field(..., min_length=2, max_length=160)
    season_label: str = Field(..., min_length=2, max_length=40)
    currency: str = Field(default="INR_LAKHS", max_length=16)
    total_purse_remaining: float = Field(..., ge=0.0)
    current_squad_size: int = Field(default=15, ge=0, le=50)
    current_overseas_count: int = Field(default=5, ge=0, le=25)
    max_squad_size: int = Field(default=25, ge=1, le=50)
    min_squad_size: int = Field(default=18, ge=1, le=50)
    max_overseas: int = Field(default=8, ge=0, le=25)
    players_needed_total: int = Field(default=5, ge=0, le=40)
    required_roles: dict[str, int] = Field(default_factory=dict)
    priority_positions: list[str] = Field(default_factory=list)
    backup_requirements: dict[str, int] = Field(default_factory=dict)
    custom_restrictions: dict[str, Any] = Field(default_factory=dict)


class FranchiseConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    competition_name: str
    season_label: str
    currency: str
    total_purse_remaining: float
    current_squad_size: int
    current_overseas_count: int
    max_squad_size: int
    min_squad_size: int
    max_overseas: int
    players_needed_total: int
    required_roles: dict[str, Any]
    priority_positions: list[str]
    backup_requirements: dict[str, Any]
    custom_restrictions: dict[str, Any]


class CandidateResolveRequest(BaseModel):
    action: Literal["LINK_PLAYER", "CREATE_PLAYER", "MARK_UNAVAILABLE", "MARK_AVAILABLE"]
    player_id: uuid.UUID | None = None
    actor_label: str = Field(default="franchise_analyst", max_length=120)


class ShortlistCreateRequest(BaseModel):
    player_id: uuid.UUID
    competition_name: str = Field(..., min_length=2, max_length=160)
    season_label: str = Field(..., min_length=2, max_length=40)
    target_role: str | None = Field(default=None, max_length=60)
    priority_tier: Literal["MUST_TARGET", "HIGH", "MEDIUM", "BACKUP", "WATCH"] = "HIGH"
    is_backup_for_role: str | None = Field(default=None, max_length=60)
    backup_player_ids: list[str] = Field(default_factory=list)
    notes: str | None = None


class ShortlistUpdateRequest(BaseModel):
    target_role: str | None = Field(default=None, max_length=60)
    priority_tier: Literal["MUST_TARGET", "HIGH", "MEDIUM", "BACKUP", "WATCH"] | None = None
    is_backup_for_role: str | None = Field(default=None, max_length=60)
    backup_player_ids: list[str] | None = None
    notes: str | None = None


class ShortlistApproveRequest(BaseModel):
    status: Literal["APPROVED", "DEFERRED", "PASSED", "PENDING_REVIEW"]
    human_max_bid_override: float | None = Field(default=None, ge=0.0)
    approved_by_name: str = Field(..., min_length=2, max_length=120)
    notes: str | None = None


class PoolUploadSummaryResponse(BaseModel):
    source_id: uuid.UUID
    competition_name: str
    season_label: str
    total_rows: int
    inserted: int
    skipped_duplicates: int
    matched_verified: int
    matched_auto: int
    ambiguous_review: int
    unmatched: int
    file_stored_privately: bool
