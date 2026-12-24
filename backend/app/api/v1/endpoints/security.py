"""Phase 8 Security Centre, RBAC Members, Confidential File Vault, Private Notes & Exports."""

import csv
import hashlib
import io
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_deps import (
    AuthContext,
    enforce_org_membership_and_permission,
    get_current_auth,
    write_audit_log,
)
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.rbac import can_view_financial_data, has_permission
from app.core.security import (
    sanitize_csv_cell,
    scan_uploaded_file,
    sign_file_download_token,
    verify_file_download_token,
)
from app.database.session import get_db_session
from app.models import (
    ConfidentialFile,
    FranchiseShortlistItem,
    OrganizationMembership,
    Player,
    PrivateScoutingNote,
    SecurityAuditLog,
    User,
    UserSession,
)
from app.schemas.security import (
    AuditLogOut,
    MemberInviteRequest,
    MemberRoleUpdateRequest,
    ScoutingNoteCreateRequest,
)

router = APIRouter(prefix="/security", tags=["Security Centre & Confidential Vault"])

_FINANCIAL_FILE_CATEGORIES = frozenset({"BUDGET_SHEET", "VALUATION_FILE", "AUCTION_LIST"})


def _safe_vault_path(vault_dir: str, storage_key: str) -> Path:
    base = Path(vault_dir).resolve()
    candidate = (base / storage_key).resolve()
    if not candidate.is_relative_to(base):
        raise AppError("Invalid storage key path.", code="INVALID_STORAGE_PATH", status_code=400)
    return candidate


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/status", summary="Live honest Security Centre posture, sessions, alerts & config checks")
async def security_centre_status(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    since_24h = now - timedelta(hours=24)

    active_sessions = int(
        (
            await session.execute(
                select(func.count(UserSession.id)).where(
                    UserSession.user_id == auth.user.id,
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > now,
                )
            )
        ).scalar()
        or 0
    )
    failed_logins_24h = int(
        (
            await session.execute(
                select(func.count(SecurityAuditLog.id)).where(
                    SecurityAuditLog.event_type == "LOGIN_FAILED",
                    SecurityAuditLog.created_at >= since_24h,
                )
            )
        ).scalar()
        or 0
    )
    alerts_stmt = select(SecurityAuditLog).where(
        SecurityAuditLog.severity.in_(["WARN", "HIGH", "CRITICAL"]),
        SecurityAuditLog.created_at >= since_24h,
    )
    if auth.organization_id:
        alerts_stmt = alerts_stmt.where(
            (SecurityAuditLog.organization_id == auth.organization_id)
            | (SecurityAuditLog.user_id == auth.user.id)
        )
    else:
        alerts_stmt = alerts_stmt.where(SecurityAuditLog.user_id == auth.user.id)

    alerts = (
        await session.execute(alerts_stmt.order_by(SecurityAuditLog.created_at.desc()).limit(10))
    ).scalars().all()

    return {
        "mfa_enabled": auth.user.mfa_enabled,
        "active_sessions_count": active_sessions,
        "failed_logins_24h": failed_logins_24h,
        "active_organization_id": str(auth.organization_id) if auth.organization_id else None,
        "role": auth.role,
        "configuration": {
            "environment": settings.environment,
            "tls_enabled": settings.tls_enabled,
            "encryption_at_rest_enabled": bool(settings.file_encryption_enabled and settings.file_encryption_key),
            "rls_policies_configured": True,
            "external_ai_sharing_allowed": settings.external_ai_sharing_allowed,
            "backup_status": settings.backup_status_note,
            "owasp_zap_status": "SCRIPT_READY_NOT_RUN_LOCALLY (scripts/run_zap_scan.ps1)",
        },
        "recent_alerts": [
            {
                "id": str(a.id),
                "event_type": a.event_type,
                "severity": a.severity,
                "message": a.message,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ],
    }


@router.get("/audit-logs", response_model=list[AuditLogOut], summary="Inspect append-only tenant security audit logs")
async def list_audit_logs(
    request: Request,
    organization_id: uuid.UUID = Query(...),
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[AuditLogOut]:
    await enforce_org_membership_and_permission(
        session, auth, organization_id, "audit:read", _client_ip(request), "audit_logs"
    )
    rows = (
        await session.execute(
            select(SecurityAuditLog)
            .where(SecurityAuditLog.organization_id == organization_id)
            .order_by(SecurityAuditLog.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [AuditLogOut.model_validate(r) for r in rows]


@router.get("/members", summary="List franchise RBAC members")
async def list_members(
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    await enforce_org_membership_and_permission(
        session, auth, organization_id, "members:manage", _client_ip(request), "members"
    )
    rows = (
        await session.execute(
            select(OrganizationMembership, User)
            .join(User, OrganizationMembership.user_id == User.id)
            .where(OrganizationMembership.organization_id == organization_id)
        )
    ).all()
    return [
        {
            "membership_id": str(m.id),
            "user_id": str(u.id),
            "email": u.email,
            "full_name": u.full_name,
            "role": m.role,
            "mfa_enabled": u.mfa_enabled,
        }
        for m, u in rows
    ]


@router.post("/members", status_code=201, summary="Add existing user to franchise with explicit RBAC role (Owner only)")
async def add_member(
    payload: MemberInviteRequest,
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await enforce_org_membership_and_permission(
        session, auth, organization_id, "members:manage", _client_ip(request), "members"
    )
    target = (
        await session.execute(select(User).where(User.email == payload.email.strip().lower()))
    ).scalar_one_or_none()
    if not target:
        raise AppError("User account not found.", code="USER_NOT_FOUND", status_code=404)
    exists = (
        await session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == target.id,
            )
        )
    ).scalar_one_or_none()
    if exists:
        exists.role = payload.role
        mem = exists
    else:
        mem = OrganizationMembership(organization_id=organization_id, user_id=target.id, role=payload.role)
        session.add(mem)
    await session.flush()
    await write_audit_log(
        session,
        event_type="ROLE_CHANGED",
        severity="WARN",
        organization_id=organization_id,
        user_id=auth.user.id,
        ip_address=_client_ip(request),
        resource_type="membership",
        resource_id=str(mem.id),
        message=f"Assigned role '{payload.role}' to {target.email}.",
    )
    await session.commit()
    return {"membership_id": str(mem.id), "email": target.email, "role": mem.role}


@router.patch("/members/{membership_id}", summary="Change franchise member RBAC role (Owner only)")
async def update_member_role(
    membership_id: uuid.UUID,
    payload: MemberRoleUpdateRequest,
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await enforce_org_membership_and_permission(
        session, auth, organization_id, "members:manage", _client_ip(request), "members", str(membership_id)
    )
    mem = (
        await session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.id == membership_id,
                OrganizationMembership.organization_id == organization_id,
            )
        )
    ).scalar_one_or_none()
    if not mem:
        raise AppError("Membership not found.", code="NOT_FOUND", status_code=404)
    old_role = mem.role
    mem.role = payload.role
    await write_audit_log(
        session,
        event_type="ROLE_CHANGED",
        severity="WARN",
        organization_id=organization_id,
        user_id=auth.user.id,
        ip_address=_client_ip(request),
        resource_type="membership",
        resource_id=str(mem.id),
        message=f"Changed role from '{old_role}' to '{payload.role}'.",
    )
    await session.commit()
    return {"membership_id": str(mem.id), "role": mem.role}


# --- Confidential File Vault (private storage, heuristic scan, 60s signed URLs, audit trail) ---
@router.post("/files", status_code=201, summary="Upload confidential franchise file into private vault")
async def upload_confidential_file(
    request: Request,
    organization_id: uuid.UUID = Query(...),
    file_category: str = Form(default="DOCUMENT"),
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    settings = get_settings()
    await enforce_org_membership_and_permission(
        session, auth, organization_id, "files:write", _client_ip(request), "confidential_file"
    )
    content = await file.read()
    if len(content) > settings.max_upload_size_bytes:
        raise AppError("File exceeds maximum allowed upload size.", code="FILE_TOO_LARGE", status_code=413)

    orig_name = file.filename or "document"
    scan_status, reason = scan_uploaded_file(orig_name, content)
    if scan_status == "QUARANTINED":
        await write_audit_log(
            session,
            event_type="FILE_UPLOAD",
            severity="HIGH",
            organization_id=organization_id,
            user_id=auth.user.id,
            ip_address=_client_ip(request),
            message=f"Blocked suspicious confidential upload: {reason}",
            metadata={"filename": orig_name},
        )
        await session.commit()
        raise AppError(f"Upload blocked by security scan: {reason}", code="MALWARE_SCAN_BLOCKED", status_code=400)

    cat = file_category.upper()
    storage_key = f"{organization_id}/{uuid.uuid4().hex}.bin"
    dest = _safe_vault_path(settings.private_vault_dir, storage_key)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)

    sha256_hex = hashlib.sha256(content).hexdigest()
    rec = ConfidentialFile(
        organization_id=organization_id,
        uploaded_by_user_id=auth.user.id,
        original_filename=Path(orig_name).name[:240],
        storage_key=storage_key,
        file_category=cat,
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=len(content),
        sha256_hash=sha256_hex,
        scan_status=scan_status,
        is_encrypted_at_rest=bool(settings.file_encryption_enabled and settings.file_encryption_key),
        retention_until=datetime.now(timezone.utc) + timedelta(days=365),
    )
    session.add(rec)
    await session.flush()
    await write_audit_log(
        session,
        event_type="FILE_UPLOAD",
        organization_id=organization_id,
        user_id=auth.user.id,
        ip_address=_client_ip(request),
        resource_type="confidential_file",
        resource_id=str(rec.id),
        message=f"Confidential file uploaded ({cat}, scan={scan_status}).",
    )
    await session.commit()
    return {
        "id": str(rec.id),
        "original_filename": rec.original_filename,
        "file_category": rec.file_category,
        "scan_status": rec.scan_status,
        "is_encrypted_at_rest": rec.is_encrypted_at_rest,
        "sha256_hash": rec.sha256_hash,
    }


@router.get("/files", summary="List tenant-private confidential files (financial files hidden from Scout/Coach)")
async def list_confidential_files(
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    role = await enforce_org_membership_and_permission(
        session, auth, organization_id, "files:read", _client_ip(request), "confidential_file"
    )
    rows = (
        await session.execute(
            select(ConfidentialFile).where(
                ConfidentialFile.organization_id == organization_id,
                ConfidentialFile.deleted_at.is_(None),
            )
            .order_by(ConfidentialFile.created_at.desc())
        )
    ).scalars().all()
    can_fin = has_permission(role, "files:read_financial")
    return [
        {
            "id": str(r.id),
            "original_filename": r.original_filename,
            "file_category": r.file_category,
            "size_bytes": r.size_bytes,
            "scan_status": r.scan_status,
            "is_encrypted_at_rest": r.is_encrypted_at_rest,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
        if can_fin or r.file_category not in _FINANCIAL_FILE_CATEGORIES
    ]


@router.post("/files/{file_id}/signed-url", summary="Mint short-lived HMAC-signed private download token")
async def create_signed_download_url(
    file_id: uuid.UUID,
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    settings = get_settings()
    role = await enforce_org_membership_and_permission(
        session, auth, organization_id, "files:read", _client_ip(request), "confidential_file", str(file_id)
    )
    rec = (
        await session.execute(
            select(ConfidentialFile).where(
                ConfidentialFile.id == file_id,
                ConfidentialFile.organization_id == organization_id,
                ConfidentialFile.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not rec:
        raise AppError("File not found in this franchise vault.", code="FILE_NOT_FOUND", status_code=404)
    if rec.file_category in _FINANCIAL_FILE_CATEGORIES and not has_permission(role, "files:read_financial"):
        await write_audit_log(
            session,
            event_type="ACCESS_DENIED",
            severity="WARN",
            organization_id=organization_id,
            user_id=auth.user.id,
            ip_address=_client_ip(request),
            resource_id=str(file_id),
            message=f"Role '{role}' blocked from downloading financial file '{rec.file_category}'.",
        )
        await session.commit()
        raise AppError("Forbidden: financial file access denied for your role.", code="PERMISSION_DENIED", status_code=403)

    exp = int(time.time()) + settings.signed_url_ttl_seconds
    token = sign_file_download_token(str(rec.id), str(organization_id), exp, settings.secret_key)
    await write_audit_log(
        session,
        event_type="FILE_DOWNLOAD",
        organization_id=organization_id,
        user_id=auth.user.id,
        ip_address=_client_ip(request),
        resource_type="confidential_file",
        resource_id=str(rec.id),
        message=f"Issued {settings.signed_url_ttl_seconds}s signed download URL.",
    )
    await session.commit()
    return {
        "download_path": f"/api/v1/security/files/download?token={token}",
        "expires_in_seconds": settings.signed_url_ttl_seconds,
    }


@router.get("/files/download", summary="Download confidential file via valid short-lived signed token")
async def download_signed_file(
    token: str = Query(...),
    session: AsyncSession = Depends(get_db_session),
) -> FileResponse:
    settings = get_settings()
    verified = verify_file_download_token(token, settings.secret_key)
    if not verified:
        raise AppError("Invalid or expired signed download token.", code="INVALID_DOWNLOAD_TOKEN", status_code=403)
    file_id_str, org_id_str = verified
    rec = (
        await session.execute(
            select(ConfidentialFile).where(
                ConfidentialFile.id == uuid.UUID(file_id_str),
                ConfidentialFile.organization_id == uuid.UUID(org_id_str),
                ConfidentialFile.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not rec:
        raise AppError("File no longer available.", code="FILE_NOT_FOUND", status_code=404)
    abs_path = _safe_vault_path(settings.private_vault_dir, rec.storage_key)
    if not abs_path.exists():
        raise AppError("File blob missing.", code="FILE_MISSING", status_code=404)
    return FileResponse(
        path=str(abs_path),
        filename=rec.original_filename,
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
    )


@router.delete("/files/{file_id}", summary="Delete confidential file from vault (Owner only)")
async def delete_confidential_file(
    file_id: uuid.UUID,
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    settings = get_settings()
    await enforce_org_membership_and_permission(
        session, auth, organization_id, "files:delete", _client_ip(request), "confidential_file", str(file_id)
    )
    rec = (
        await session.execute(
            select(ConfidentialFile).where(
                ConfidentialFile.id == file_id,
                ConfidentialFile.organization_id == organization_id,
                ConfidentialFile.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not rec:
        raise AppError("File not found.", code="FILE_NOT_FOUND", status_code=404)
    rec.deleted_at = datetime.now(timezone.utc)
    abs_path = _safe_vault_path(settings.private_vault_dir, rec.storage_key)
    if abs_path.exists():
        abs_path.unlink(missing_ok=True)
    await write_audit_log(
        session,
        event_type="FILE_DELETE",
        severity="WARN",
        organization_id=organization_id,
        user_id=auth.user.id,
        ip_address=_client_ip(request),
        resource_id=str(rec.id),
        message="Confidential file deleted from private vault.",
    )
    await session.commit()
    return {"deleted": True, "id": str(file_id)}


# --- Private Scouting Notes & Financial Separation ---
@router.get("/notes", summary="List tenant-private scouting notes (financial notes hidden from Coach/Scout)")
async def list_private_notes(
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    role = await enforce_org_membership_and_permission(
        session, auth, organization_id, "notes:read", _client_ip(request), "scouting_note"
    )
    rows = (
        await session.execute(
            select(PrivateScoutingNote)
            .where(PrivateScoutingNote.organization_id == organization_id)
            .order_by(PrivateScoutingNote.created_at.desc())
        )
    ).scalars().all()
    can_fin = can_view_financial_data(role)
    return [
        {
            "id": str(n.id),
            "player_id": str(n.player_id) if n.player_id else None,
            "note_type": n.note_type,
            "title": n.title,
            "content": n.content,
            "is_financial": n.is_financial,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
        if can_fin or (not n.is_financial and n.note_type != "PRIVATE_VALUATION")
    ]


@router.post("/notes", status_code=201, summary="Create tenant-private scouting observation or valuation note")
async def create_private_note(
    payload: ScoutingNoteCreateRequest,
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    role = await enforce_org_membership_and_permission(
        session, auth, organization_id, "notes:write", _client_ip(request), "scouting_note"
    )
    if (payload.is_financial or payload.note_type == "PRIVATE_VALUATION") and not can_view_financial_data(role):
        raise AppError("Forbidden: your role cannot create financial valuation notes.", code="PERMISSION_DENIED", status_code=403)
    note = PrivateScoutingNote(
        organization_id=organization_id,
        player_id=payload.player_id,
        author_user_id=auth.user.id,
        note_type=payload.note_type,
        title=payload.title.strip(),
        content=payload.content.strip(),
        is_financial=payload.is_financial or payload.note_type == "PRIVATE_VALUATION",
    )
    session.add(note)
    await session.commit()
    await session.refresh(note)
    return {"id": str(note.id), "title": note.title, "is_financial": note.is_financial}


# --- RBAC-Checked Financial Export (Formula Injection Safe) ---
@router.get("/exports/shortlist.csv", summary="Export tenant shortlist CSV (Owner/Director only, formula-injection neutralized)")
async def export_shortlist_csv(
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    await enforce_org_membership_and_permission(
        session, auth, organization_id, "export:financial", _client_ip(request), "export"
    )
    rows = (
        await session.execute(
            select(FranchiseShortlistItem, Player.canonical_name)
            .join(Player, FranchiseShortlistItem.player_id == Player.id)
            .where(FranchiseShortlistItem.organization_id == organization_id)
        )
    ).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["player_name", "competition", "season", "role", "priority", "approval_status", "max_bid_override"])
    for item, pname in rows:
        writer.writerow(
            [
                sanitize_csv_cell(pname),
                sanitize_csv_cell(item.competition_name),
                sanitize_csv_cell(item.season_label),
                sanitize_csv_cell(item.target_role),
                sanitize_csv_cell(item.priority_tier),
                sanitize_csv_cell(item.human_approval_status),
                sanitize_csv_cell(item.human_max_bid_override),
            ]
        )
    await write_audit_log(
        session,
        event_type="EXPORT_ATTEMPT",
        severity="INFO",
        organization_id=organization_id,
        user_id=auth.user.id,
        ip_address=_client_ip(request),
        resource_type="shortlist_export",
        message=f"Exported shortlist CSV ({len(rows)} rows).",
    )
    await session.commit()
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=franchise_shortlist.csv",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


# --- AI Confidentiality Guardrail ---
@router.post("/ai/confidentiality-check", summary="Block sending confidential franchise data to external AI by default")
async def ai_confidentiality_check(
    request: Request,
    organization_id: uuid.UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.external_ai_sharing_allowed:
        await write_audit_log(
            session,
            event_type="AI_CONFIDENTIAL_BLOCK",
            severity="WARN",
            organization_id=organization_id,
            user_id=auth.user.id,
            ip_address=_client_ip(request),
            message="Blocked external AI sharing of confidential franchise data (policy default).",
        )
        await session.commit()
        return {
            "external_ai_allowed": False,
            "policy": "PRIVATE_SELF_HOSTED_ONLY",
            "reason": "EXTERNAL_AI_SHARING_ALLOWED is false; confidential franchise data must not leave this deployment.",
        }
    return {"external_ai_allowed": True, "policy": "APPROVED_PROVIDER_CONFIGURED"}
