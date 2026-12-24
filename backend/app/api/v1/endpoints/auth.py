"""Phase 8 Authentication, Sessions, Password Reset, Organization Switch & TOTP MFA Endpoints."""

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_deps import (
    SESSION_COOKIE_NAME,
    AuthContext,
    get_current_auth,
    write_audit_log,
)
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.rbac import ROLE_PERMISSIONS
from app.core.security import (
    build_totp_uri,
    generate_opaque_token,
    generate_recovery_codes,
    generate_totp_secret,
    hash_password,
    hash_token_sha256,
    rate_limiter,
    verify_password,
    verify_totp_code,
)
from app.database.session import get_db_session
from app.models import (
    Organization,
    OrganizationMembership,
    PasswordResetToken,
    User,
    UserSession,
)
from app.schemas.security import (
    AuthSessionResponse,
    LoginRequest,
    MfaVerifyRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegisterRequest,
    SessionItemOut,
    SwitchOrgRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication & Sessions"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return s or f"org-{uuid.uuid4().hex[:6]}"


async def _issue_session(
    session: AsyncSession,
    response: Response,
    request: Request,
    user: User,
    active_org_id: uuid.UUID | None,
    mfa_verified: bool,
) -> tuple[str, str, datetime, str | None]:
    settings = get_settings()
    raw_token = generate_opaque_token(48)
    csrf_token = generate_opaque_token(24)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.session_ttl_hours)

    sess_row = UserSession(
        user_id=user.id,
        active_organization_id=active_org_id,
        token_hash=hash_token_sha256(raw_token),
        csrf_token=csrf_token,
        ip_address=_client_ip(request),
        user_agent=(request.headers.get("User-Agent") or "")[:300],
        expires_at=expires_at,
        mfa_verified=mfa_verified,
    )
    session.add(sess_row)
    await session.flush()

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )

    role: str | None = None
    if active_org_id:
        mem = (
            await session.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == active_org_id,
                    OrganizationMembership.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        role = mem.role if mem else None

    return raw_token, csrf_token, expires_at, role


@router.post("/register", response_model=AuthSessionResponse, status_code=201, summary="Register user (and optional owned franchise workspace)")
async def register_user(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> AuthSessionResponse:
    settings = get_settings()
    if not settings.allow_public_registration:
        raise AppError("Public registration is disabled.", code="REGISTRATION_DISABLED", status_code=403)

    email = payload.email.strip().lower()
    if "@" not in email:
        raise AppError("Valid email address is required.", code="INVALID_EMAIL", status_code=400)

    exists = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if exists:
        raise AppError("An account with this email already exists.", code="EMAIL_EXISTS", status_code=409)

    try:
        pw_hash = hash_password(payload.password)
    except ValueError as exc:
        raise AppError(str(exc), code="WEAK_PASSWORD", status_code=400) from exc

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=pw_hash,
        is_active=True,
        mfa_enabled=False,
    )
    session.add(user)
    await session.flush()

    active_org_id: uuid.UUID | None = None
    if payload.organization_name and payload.organization_name.strip():
        base_slug = _slugify(payload.organization_name)
        slug = base_slug
        if (await session.execute(select(Organization).where(Organization.slug == slug))).scalar_one_or_none():
            slug = f"{base_slug}-{uuid.uuid4().hex[:4]}"
        org = Organization(name=payload.organization_name.strip(), slug=slug, organization_type="FRANCHISE")
        session.add(org)
        await session.flush()
        session.add(OrganizationMembership(organization_id=org.id, user_id=user.id, role="OWNER"))
        active_org_id = org.id

    tok, csrf, exp, role = await _issue_session(
        session, response, request, user, active_org_id, mfa_verified=False
    )
    await write_audit_log(
        session,
        event_type="REGISTER",
        severity="INFO",
        organization_id=active_org_id,
        user_id=user.id,
        ip_address=_client_ip(request),
        message="New user account registered.",
    )
    await session.commit()

    return AuthSessionResponse(
        access_token=tok,
        csrf_token=csrf,
        expires_at=exp,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        mfa_enabled=user.mfa_enabled,
        active_organization_id=active_org_id,
        role=role,
        permissions=sorted(ROLE_PERMISSIONS.get((role or "").upper(), frozenset())),
    )


@router.post("/login", response_model=AuthSessionResponse, summary="Authenticate with Argon2id password (+ TOTP MFA if enabled)")
async def login_user(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> AuthSessionResponse:
    settings = get_settings()
    ip = _client_ip(request)
    if not rate_limiter.check(f"login:{ip}", max_requests=settings.rate_limit_login_per_min, window_seconds=60):
        raise AppError("Too many login attempts. Please retry shortly.", code="RATE_LIMITED", status_code=429)

    email = payload.email.strip().lower()
    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    now = datetime.now(timezone.utc)

    if user is None or not user.is_active:
        await write_audit_log(
            session, event_type="LOGIN_FAILED", severity="WARN", ip_address=ip, message="Login failed: unknown or inactive email."
        )
        await session.commit()
        raise AppError("Invalid email or password.", code="INVALID_CREDENTIALS", status_code=401)

    if user.locked_until and user.locked_until > now:
        await write_audit_log(
            session,
            event_type="LOGIN_FAILED",
            severity="HIGH",
            user_id=user.id,
            ip_address=ip,
            message="Login blocked: account temporarily locked after repeated failures.",
        )
        await session.commit()
        raise AppError("Account temporarily locked due to failed attempts.", code="ACCOUNT_LOCKED", status_code=423)

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.max_failed_login_attempts:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
        await write_audit_log(
            session,
            event_type="LOGIN_FAILED",
            severity="WARN",
            user_id=user.id,
            ip_address=ip,
            message="Login failed: invalid password.",
            metadata={"failed_attempts": user.failed_login_attempts},
        )
        await session.commit()
        raise AppError("Invalid email or password.", code="INVALID_CREDENTIALS", status_code=401)

    mfa_ok = False
    if user.mfa_enabled:
        code = (payload.totp_code or "").strip()
        if not code:
            raise AppError("MFA TOTP code required for this account.", code="MFA_REQUIRED", status_code=401)
        code_hash = hash_token_sha256(code.upper())
        if user.mfa_secret and verify_totp_code(user.mfa_secret, code):
            mfa_ok = True
        elif code_hash in (user.mfa_recovery_hashes or []):
            # Consume one-time recovery code
            user.mfa_recovery_hashes = [h for h in user.mfa_recovery_hashes if h != code_hash]
            mfa_ok = True
        else:
            await write_audit_log(
                session, event_type="LOGIN_FAILED", severity="HIGH", user_id=user.id, ip_address=ip, message="MFA verification failed."
            )
            await session.commit()
            raise AppError("Invalid MFA code.", code="INVALID_MFA_CODE", status_code=401)

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now

    first_mem = (
        await session.execute(select(OrganizationMembership).where(OrganizationMembership.user_id == user.id).limit(1))
    ).scalar_one_or_none()
    active_org_id = first_mem.organization_id if first_mem else None

    tok, csrf, exp, role = await _issue_session(
        session, response, request, user, active_org_id, mfa_verified=mfa_ok
    )
    await write_audit_log(
        session,
        event_type="LOGIN_SUCCESS",
        severity="INFO",
        organization_id=active_org_id,
        user_id=user.id,
        ip_address=ip,
        message="User signed in successfully.",
        metadata={"mfa_verified": mfa_ok},
    )
    await session.commit()

    return AuthSessionResponse(
        access_token=tok,
        csrf_token=csrf,
        expires_at=exp,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        mfa_enabled=user.mfa_enabled,
        active_organization_id=active_org_id,
        role=role,
        permissions=sorted(ROLE_PERMISSIONS.get((role or "").upper(), frozenset())),
    )


@router.post("/logout", summary="Revoke active session and clear cookie")
async def logout_user(
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    auth.session.revoked_at = datetime.now(timezone.utc)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    await write_audit_log(
        session,
        event_type="LOGOUT",
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        ip_address=_client_ip(request),
        message="Session logged out and revoked.",
    )
    await session.commit()
    return {"logged_out": True}


@router.get("/me", summary="Inspect current user identity, organizations, role & permissions")
async def get_me(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    mems = (
        await session.execute(
            select(OrganizationMembership, Organization)
            .join(Organization, OrganizationMembership.organization_id == Organization.id)
            .where(OrganizationMembership.user_id == auth.user.id)
        )
    ).all()
    return {
        "user_id": str(auth.user.id),
        "email": auth.user.email,
        "full_name": auth.user.full_name,
        "mfa_enabled": auth.user.mfa_enabled,
        "active_organization_id": str(auth.organization_id) if auth.organization_id else None,
        "role": auth.role,
        "permissions": sorted(auth.permissions),
        "organizations": [
            {"id": str(o.id), "name": o.name, "role": m.role} for m, o in mems
        ],
    }


@router.post("/switch-organization", summary="Switch active franchise workspace (membership enforced)")
async def switch_organization(
    payload: SwitchOrgRequest,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    mem = (
        await session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == payload.organization_id,
                OrganizationMembership.user_id == auth.user.id,
            )
        )
    ).scalar_one_or_none()
    if mem is None and not auth.user.is_platform_admin:
        raise AppError("You do not belong to the requested organization.", code="CROSS_TENANT_FORBIDDEN", status_code=403)
    auth.session.active_organization_id = payload.organization_id
    await session.commit()
    return {"active_organization_id": str(payload.organization_id), "role": mem.role if mem else "OWNER"}


@router.get("/sessions", response_model=list[SessionItemOut], summary="List user sessions")
async def list_sessions(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[SessionItemOut]:
    rows = (
        await session.execute(
            select(UserSession)
            .where(UserSession.user_id == auth.user.id)
            .order_by(UserSession.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    return [SessionItemOut.model_validate(r) for r in rows]


@router.delete("/sessions/{session_id}", summary="Revoke a specific active session immediately")
async def revoke_session(
    session_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    row = (
        await session.execute(
            select(UserSession).where(UserSession.id == session_id, UserSession.user_id == auth.user.id)
        )
    ).scalar_one_or_none()
    if not row:
        raise AppError("Session not found.", code="SESSION_NOT_FOUND", status_code=404)
    row.revoked_at = datetime.now(timezone.utc)
    await write_audit_log(
        session,
        event_type="SESSION_REVOKED",
        user_id=auth.user.id,
        organization_id=auth.organization_id,
        ip_address=_client_ip(request),
        resource_id=str(session_id),
        message="User revoked an active session.",
    )
    await session.commit()
    return {"revoked": True, "session_id": str(session_id)}


@router.post("/password-reset/request", summary="Initiate password reset (single-use hashed token)")
async def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    settings = get_settings()
    email = payload.email.strip().lower()
    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    dev_token: str | None = None
    if user:
        raw_tok = generate_opaque_token(32)
        session.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token_sha256(raw_tok),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
            )
        )
        await write_audit_log(
            session,
            event_type="PASSWORD_RESET_REQUEST",
            user_id=user.id,
            ip_address=_client_ip(request),
            message="Password reset token generated.",
        )
        await session.commit()
        if settings.environment == "development":
            dev_token = raw_tok

    # Always return generic message to avoid user enumeration
    resp: dict[str, Any] = {
        "message": "If the account exists, password reset instructions have been issued.",
    }
    if dev_token is not None:
        resp["dev_reset_token"] = dev_token
        resp["note"] = "Returned only in development environment because SMTP is not configured."
    return resp


@router.post("/password-reset/confirm", summary="Complete password reset and revoke all active sessions")
async def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    t_hash = hash_token_sha256(payload.token.strip())
    rec = (
        await session.execute(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == t_hash,
                PasswordResetToken.used_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if rec is None or rec.expires_at <= now:
        raise AppError("Invalid or expired password reset token.", code="INVALID_RESET_TOKEN", status_code=400)

    user = (await session.execute(select(User).where(User.id == rec.user_id))).scalar_one_or_none()
    if user is None:
        raise AppError("Account not found.", code="USER_NOT_FOUND", status_code=404)

    try:
        user.password_hash = hash_password(payload.new_password)
    except ValueError as exc:
        raise AppError(str(exc), code="WEAK_PASSWORD", status_code=400) from exc

    user.failed_login_attempts = 0
    user.locked_until = None
    rec.used_at = now

    # Revoke ALL existing sessions immediately after password reset
    active_sessions = (
        await session.execute(
            select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        )
    ).scalars().all()
    for s in active_sessions:
        s.revoked_at = now

    await write_audit_log(
        session,
        event_type="PASSWORD_RESET_COMPLETE",
        user_id=user.id,
        ip_address=_client_ip(request),
        message="Password reset completed; all active sessions revoked.",
    )
    await session.commit()
    return {"password_reset": True, "sessions_revoked": len(active_sessions)}


@router.post("/mfa/setup", summary="Generate RFC 6238 TOTP secret for MFA enrollment")
async def setup_mfa(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    secret = generate_totp_secret()
    auth.user.mfa_secret = secret
    auth.user.mfa_enabled = False
    await session.commit()
    return {
        "secret": secret,
        "otpauth_uri": build_totp_uri(secret, auth.user.email),
        "note": "Scan with Google Authenticator / Authy / 1Password and verify a 6-digit code via /mfa/verify-enable.",
    }


@router.post("/mfa/verify-enable", summary="Verify TOTP code to enable MFA and receive one-time recovery codes")
async def verify_enable_mfa(
    payload: MfaVerifyRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if not auth.user.mfa_secret:
        raise AppError("Call /mfa/setup first.", code="MFA_NOT_SETUP", status_code=400)
    if not verify_totp_code(auth.user.mfa_secret, payload.totp_code):
        raise AppError("Invalid TOTP verification code.", code="INVALID_MFA_CODE", status_code=400)

    plain_codes, hashed_codes = generate_recovery_codes(6)
    auth.user.mfa_enabled = True
    auth.user.mfa_recovery_hashes = hashed_codes
    auth.session.mfa_verified = True
    await write_audit_log(
        session,
        event_type="MFA_ENABLED",
        user_id=auth.user.id,
        organization_id=auth.organization_id,
        ip_address=_client_ip(request),
        message="TOTP MFA enabled for user account.",
    )
    await session.commit()
    return {
        "mfa_enabled": True,
        "recovery_codes": plain_codes,
        "warning": "Store recovery codes offline securely. They are shown only once.",
    }


@router.post("/mfa/disable", summary="Disable MFA (requires valid TOTP code)")
async def disable_mfa(
    payload: MfaVerifyRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if not auth.user.mfa_enabled or not auth.user.mfa_secret:
        return {"mfa_enabled": False}
    if not verify_totp_code(auth.user.mfa_secret, payload.totp_code):
        raise AppError("Valid TOTP code required to disable MFA.", code="INVALID_MFA_CODE", status_code=400)
    auth.user.mfa_enabled = False
    auth.user.mfa_secret = None
    auth.user.mfa_recovery_hashes = []
    await write_audit_log(
        session,
        event_type="MFA_DISABLED",
        severity="WARN",
        user_id=auth.user.id,
        organization_id=auth.organization_id,
        ip_address=_client_ip(request),
        message="TOTP MFA disabled for user account.",
    )
    await session.commit()
    return {"mfa_enabled": False}
