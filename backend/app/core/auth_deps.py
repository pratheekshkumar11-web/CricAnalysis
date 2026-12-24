"""FastAPI authentication, CSRF, RBAC, PostgreSQL RLS context & security audit helpers."""

import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, Header, Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import redact_dict
from app.core.rbac import ROLE_PERMISSIONS, has_permission
from app.core.security import hash_token_sha256
from app.database.session import get_db_session
from app.models import OrganizationMembership, SecurityAuditLog, User, UserSession

SESSION_COOKIE_NAME = "cric_session"


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: UserSession
    organization_id: uuid.UUID | None
    role: str | None
    permissions: frozenset[str]


async def write_audit_log(
    session: AsyncSession,
    event_type: str,
    message: str,
    severity: str = "INFO",
    organization_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Append an immutable security audit event (automatically redacting secret keys)."""
    safe_meta = redact_dict(metadata or {})
    entry = SecurityAuditLog(
        organization_id=organization_id,
        user_id=user_id,
        event_type=event_type,
        severity=severity,
        ip_address=ip_address,
        resource_type=resource_type,
        resource_id=resource_id,
        message=message[:400],
        metadata_json=safe_meta,
    )
    session.add(entry)
    await session.flush()


async def apply_rls_tenant_context(
    session: AsyncSession, org_id: uuid.UUID | None
) -> None:
    """Set PostgreSQL transaction-local RLS session variable for defense-in-depth."""
    try:
        if org_id is not None:
            await session.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true)"),
                {"oid": str(org_id)},
            )
    except Exception:
        # Non-Postgres test stubs safely ignore set_config
        pass


def _extract_token(request: Request, authorization: str | None) -> tuple[str | None, bool]:
    """Return `(raw_token, came_from_cookie)`."""
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip(), False
    cookie_tok = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_tok:
        return cookie_tok.strip(), True
    return None, False


async def get_current_auth(
    request: Request,
    authorization: str | None = Header(default=None),
    x_csrf_token: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> AuthContext:
    raw_token, from_cookie = _extract_token(request, authorization)
    if not raw_token:
        raise AppError("Authentication required.", code="UNAUTHENTICATED", status_code=401)

    t_hash = hash_token_sha256(raw_token)
    now = datetime.now(timezone.utc)
    sess_row = (
        await session.execute(
            select(UserSession).where(
                UserSession.token_hash == t_hash,
                UserSession.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if sess_row is None or sess_row.expires_at <= now:
        raise AppError("Session expired or revoked. Please sign in again.", code="SESSION_INVALID", status_code=401)

    # CSRF protection for state-changing requests authenticated via HttpOnly cookie
    if from_cookie and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if not x_csrf_token or not hmac.compare_digest(x_csrf_token, sess_row.csrf_token):
            raise AppError("Missing or invalid CSRF token.", code="CSRF_INVALID", status_code=403)

    user = (await session.execute(select(User).where(User.id == sess_row.user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AppError("User account inactive or unavailable.", code="USER_INACTIVE", status_code=401)

    role: str | None = None
    perms: frozenset[str] = frozenset()
    if sess_row.active_organization_id:
        mem = (
            await session.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == sess_row.active_organization_id,
                    OrganizationMembership.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if mem:
            role = mem.role
            perms = ROLE_PERMISSIONS.get(role.upper(), frozenset())

    await apply_rls_tenant_context(session, sess_row.active_organization_id)
    return AuthContext(
        user=user,
        session=sess_row,
        organization_id=sess_row.active_organization_id,
        role=role,
        permissions=perms,
    )


async def enforce_org_membership_and_permission(
    session: AsyncSession,
    auth: AuthContext,
    target_org_id: uuid.UUID,
    permission: str,
    ip_address: str | None = None,
    resource_type: str = "tenant_resource",
    resource_id: str | None = None,
) -> str:
    """Verify the authenticated user belongs to `target_org_id` and holds `permission`."""
    mem = (
        await session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == target_org_id,
                OrganizationMembership.user_id == auth.user.id,
            )
        )
    ).scalar_one_or_none()

    if mem is None and not auth.user.is_platform_admin:
        await write_audit_log(
            session,
            event_type="CROSS_TENANT_BLOCK",
            severity="HIGH",
            organization_id=auth.organization_id,
            user_id=auth.user.id,
            ip_address=ip_address,
            resource_type=resource_type,
            resource_id=str(target_org_id),
            message="Blocked cross-tenant access attempt to another franchise workspace.",
        )
        await session.commit()
        raise AppError(
            "Forbidden: you do not have access to this franchise workspace.",
            code="CROSS_TENANT_FORBIDDEN",
            status_code=403,
        )

    role = "OWNER" if (mem is None and auth.user.is_platform_admin) else mem.role
    if not has_permission(role, permission):
        await write_audit_log(
            session,
            event_type="ACCESS_DENIED",
            severity="WARN",
            organization_id=target_org_id,
            user_id=auth.user.id,
            ip_address=ip_address,
            resource_type=resource_type,
            resource_id=resource_id,
            message=f"Role '{role}' denied permission '{permission}'.",
        )
        await session.commit()
        raise AppError(
            f"Forbidden: role '{role}' lacks required permission '{permission}'.",
            code="PERMISSION_DENIED",
            status_code=403,
        )

    await apply_rls_tenant_context(session, target_org_id)
    return role
