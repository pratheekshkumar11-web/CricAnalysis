"""Pydantic schemas for Phase 3 canonical cricket entities, formats, identity queue, and reconciliation."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class CricketFormatOut(BaseModel):
    code: str
    name: str
    balls_per_over: int
    default_scheduled_balls: int | None = None
    is_multi_innings: bool

    model_config = {"from_attributes": True}


class PlayerAliasOut(BaseModel):
    id: uuid.UUID
    alias_name: str
    normalized_alias: str
    alias_type: str
    is_verified: bool

    model_config = {"from_attributes": True}


class PlayerExternalIdOut(BaseModel):
    id: uuid.UUID
    data_source_id: uuid.UUID
    external_id: str
    external_name: str | None = None
    is_verified: bool

    model_config = {"from_attributes": True}


class PlayerCanonicalOut(BaseModel):
    id: uuid.UUID
    canonical_name: str
    normalized_name: str | None = None
    country: str | None = None
    date_of_birth: date | None = None
    batting_style: str | None = None
    bowling_style: str | None = None
    primary_role: str | None = None
    is_wicketkeeper: bool
    identity_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PlayerCanonicalDetailOut(PlayerCanonicalOut):
    aliases: list[PlayerAliasOut] = Field(default_factory=list)
    external_ids: list[PlayerExternalIdOut] = Field(default_factory=list)


class IdentityQueueItemOut(BaseModel):
    id: uuid.UUID
    data_source_id: uuid.UUID
    ingestion_job_id: uuid.UUID | None = None
    raw_name: str
    normalized_name: str
    external_key: str | None = None
    provisional_player_id: uuid.UUID | None = None
    raw_attributes: dict[str, Any] | None = None
    candidate_matches: list[dict[str, Any]] = Field(default_factory=list)
    resolution_reason: str
    status: str
    resolved_player_id: uuid.UUID | None = None
    resolved_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class IdentityResolveRequest(BaseModel):
    action: Literal["LINK_EXISTING", "CREATE_NEW"]
    target_player_id: uuid.UUID | None = None


class DryRunResolveRequest(BaseModel):
    data_source_id: uuid.UUID
    raw_name: str = Field(..., min_length=1, max_length=160)
    external_id: str | None = None
    country: str | None = None
    date_of_birth: date | None = None


class DryRunResolveResponse(BaseModel):
    resolution_method: str
    identity_status: str
    queued_for_review: bool
    confidence: float
    matched_player_id: uuid.UUID | None = None
    matched_canonical_name: str | None = None


class ReconciliationFindingOut(BaseModel):
    scope: str
    severity: str
    code: str
    message: str


class MatchReconciliationOut(BaseModel):
    match_id: uuid.UUID
    source_match_key: str | None = None
    is_reconciled: bool
    innings_checked: int
    deliveries_checked: int
    findings: list[ReconciliationFindingOut] = Field(default_factory=list)
