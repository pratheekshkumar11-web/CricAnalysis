"""Pydantic v2 contracts for Phase 8 Auth, MFA, RBAC, Confidential Vault & Security Centre."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=12, max_length=128)
    organization_name: str | None = Field(default=None, max_length=160)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, max_length=16)


class AuthSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    csrf_token: str
    expires_at: datetime
    user_id: uuid.UUID
    email: str
    full_name: str
    mfa_enabled: bool
    active_organization_id: uuid.UUID | None
    role: str | None
    permissions: list[str]


class PasswordResetRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=200)
    new_password: str = Field(..., min_length=12, max_length=128)


class MfaVerifyRequest(BaseModel):
    totp_code: str = Field(..., min_length=6, max_length=8)


class SwitchOrgRequest(BaseModel):
    organization_id: uuid.UUID


class SessionItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    active_organization_id: uuid.UUID | None
    ip_address: str | None
    user_agent: str | None
    expires_at: datetime
    revoked_at: datetime | None
    mfa_verified: bool
    created_at: datetime


class MemberInviteRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    role: Literal["OWNER", "DIRECTOR_OF_CRICKET", "ANALYST", "SCOUT", "COACH"]


class MemberRoleUpdateRequest(BaseModel):
    role: Literal["OWNER", "DIRECTOR_OF_CRICKET", "ANALYST", "SCOUT", "COACH"]


class ScoutingNoteCreateRequest(BaseModel):
    player_id: uuid.UUID | None = None
    note_type: Literal["SCOUTING_REPORT", "INTERNAL_NOTE", "PRIVATE_VALUATION"] = "SCOUTING_REPORT"
    title: str = Field(..., min_length=2, max_length=160)
    content: str = Field(..., min_length=2, max_length=10000)
    is_financial: bool = False


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID | None
    user_id: uuid.UUID | None
    event_type: str
    severity: str
    ip_address: str | None
    resource_type: str | None
    resource_id: str | None
    message: str
    metadata_json: dict[str, Any]
    created_at: datetime
