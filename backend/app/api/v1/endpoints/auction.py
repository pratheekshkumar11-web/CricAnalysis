"""Phase 7 Tenant-Isolated Auction Intelligence & Decision Support Endpoints."""

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_deps import (
    AuthContext,
    enforce_org_membership_and_permission,
    get_current_auth,
)
from app.core.exceptions import AppError
from app.core.rbac import can_view_financial_data
from app.database.session import get_db_session
from app.models import (
    AuctionAuditEntry,
    AuctionCandidate,
    AuctionSeasonRule,
    FranchiseAuctionConfig,
    FranchiseShortlistItem,
    Organization,
    OrganizationMembership,
    Player,
)
from app.schemas.auction import (
    CandidateResolveRequest,
    FranchiseConfigOut,
    FranchiseConfigUpsertRequest,
    OrganizationCreateRequest,
    OrganizationOut,
    PoolUploadSummaryResponse,
    SeasonRuleOut,
    SeasonRuleUpsertRequest,
    ShortlistApproveRequest,
    ShortlistCreateRequest,
    ShortlistUpdateRequest,
)
from app.services.auction_service import (
    _ensure_org,
    _slugify,
    compare_auction_candidates,
    get_auction_dashboard,
    get_franchise_shortlist_with_strategy,
    resolve_auction_candidate,
    upload_historical_prices,
    upload_official_auction_list,
)

router = APIRouter(prefix="/auction", tags=["Auction Intelligence & Decision Support"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _resolve_org_id(
    org_id_query: uuid.UUID | None,
    org_id_header: str | None,
    fallback_org_id: uuid.UUID | None = None,
) -> uuid.UUID:
    if org_id_query is not None:
        return org_id_query
    if org_id_header:
        try:
            return uuid.UUID(org_id_header.strip())
        except ValueError as exc:
            raise AppError("Invalid X-Organization-Id header UUID.", code="INVALID_ORG_HEADER", status_code=400) from exc
    if fallback_org_id is not None:
        return fallback_org_id
    raise AppError(
        "organization_id query parameter or X-Organization-Id header is required for tenant-isolated access.",
        code="ORGANIZATION_REQUIRED",
        status_code=400,
    )


def _redact_shortlist_item(item: dict[str, Any]) -> dict[str, Any]:
    """Strip private financial/valuation fields for non-financial roles (e.g., Scout)."""
    redacted = dict(item)
    redacted["human_max_bid_override"] = None
    redacted["valuation"] = None
    strat = dict(item.get("bid_strategy") or {})
    strat["estimated_value_range"] = None
    strat["proposed_max_bid"] = None
    strat["budget_impact_pct"] = None
    strat["stop_bid_condition"] = "Financial bid limits restricted for your role."
    strat["explanation"] = (
        f"{item.get('canonical_name', 'Player')} ({item.get('target_role') or 'General'}) "
        f"suitability and role context visible; financial estimates restricted for your role."
    )
    redacted["bid_strategy"] = strat
    return redacted


# --- Franchise Tenant Workspaces ---
@router.get("/organizations", response_model=list[OrganizationOut], summary="List authenticated user's franchise workspaces")
async def list_organizations(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[OrganizationOut]:
    if auth.user.is_platform_admin:
        rows = (await session.execute(select(Organization).order_by(Organization.name.asc()))).scalars().all()
    else:
        rows = (
            await session.execute(
                select(Organization)
                .join(OrganizationMembership, OrganizationMembership.organization_id == Organization.id)
                .where(OrganizationMembership.user_id == auth.user.id)
                .order_by(Organization.name.asc())
            )
        ).scalars().all()
    return [OrganizationOut.model_validate(r) for r in rows]


@router.post("/organizations", response_model=OrganizationOut, status_code=201, summary="Create a franchise tenant workspace owned by current user")
async def create_organization(
    payload: OrganizationCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> OrganizationOut:
    slug = _slugify(payload.slug or payload.name)
    exists = (await session.execute(select(Organization).where(Organization.slug == slug))).scalar_one_or_none()
    if exists:
        raise AppError(f"Organization slug '{slug}' already exists.", code="ORG_EXISTS", status_code=409)
    org = Organization(name=payload.name.strip(), slug=slug, organization_type=payload.organization_type)
    session.add(org)
    await session.flush()
    session.add(OrganizationMembership(organization_id=org.id, user_id=auth.user.id, role="OWNER"))
    if auth.session.active_organization_id is None:
        auth.session.active_organization_id = org.id
    await session.commit()
    await session.refresh(org)
    return OrganizationOut.model_validate(org)


# --- Configurable Season Auction Rules ---
@router.get("/rules", response_model=list[SeasonRuleOut], summary="List configurable per-season auction rules")
async def list_season_rules(
    competition_name: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> list[SeasonRuleOut]:
    stmt = select(AuctionSeasonRule).order_by(AuctionSeasonRule.season_label.desc(), AuctionSeasonRule.competition_name.asc())
    if competition_name:
        stmt = stmt.where(AuctionSeasonRule.competition_name == competition_name)
    rows = (await session.execute(stmt)).scalars().all()
    return [SeasonRuleOut.model_validate(r) for r in rows]


@router.put("/rules", response_model=SeasonRuleOut, summary="Create or update configurable auction rules for a season")
async def upsert_season_rule(
    payload: SeasonRuleUpsertRequest,
    request: Request,
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> SeasonRuleOut:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "budget:write", _client_ip(request), "season_rule"
    )
    existing = (
        await session.execute(
            select(AuctionSeasonRule).where(
                AuctionSeasonRule.competition_name == payload.competition_name,
                AuctionSeasonRule.season_label == payload.season_label,
            )
        )
    ).scalar_one_or_none()
    if existing:
        for k, v in payload.model_dump().items():
            setattr(existing, k, v)
        rule = existing
    else:
        rule = AuctionSeasonRule(**payload.model_dump())
        session.add(rule)
    await session.commit()
    await session.refresh(rule)
    return SeasonRuleOut.model_validate(rule)


# --- Official Auction Pool Upload & Identity Resolution ---
@router.post("/pool/upload", response_model=PoolUploadSummaryResponse, status_code=201, summary="Upload official auction list CSV/XLSX/JSON")
async def upload_auction_pool_endpoint(
    request: Request,
    file: UploadFile = File(...),
    source_name: str = Form(default="Official Auction Register"),
    provider: str | None = Form(default=None),
    license_name: str | None = Form(default=None),
    source_url: str | None = Form(default=None),
    competition_name: str = Form(default="IPL"),
    season_label: str = Form(default="2025"),
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> PoolUploadSummaryResponse:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "files:write", _client_ip(request), "auction_pool_upload"
    )
    raw = await file.read()
    res = await upload_official_auction_list(
        session=session,
        filename=file.filename or "auction_list.csv",
        content=raw,
        source_name=source_name,
        provider=provider,
        license_name=license_name,
        source_url=source_url,
        default_competition=competition_name,
        default_season=season_label,
    )
    return PoolUploadSummaryResponse(**res)


@router.post("/historical-prices/upload", status_code=201, summary="Upload optional historical auction sale prices for comps")
async def upload_hist_prices_endpoint(
    request: Request,
    file: UploadFile = File(...),
    source_name: str = Form(default="Historical Auction Prices"),
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "files:write", _client_ip(request), "historical_prices_upload"
    )
    raw = await file.read()
    return await upload_historical_prices(session=session, filename=file.filename or "prices.csv", content=raw, source_name=source_name)


@router.get("/pool", summary="List Official Auction Pool candidates for a selected competition & season")
async def list_official_auction_pool(
    competition_name: str = Query(default="IPL"),
    season_label: str = Query(default="2025"),
    match_status: str | None = Query(default=None),
    role: str | None = Query(default=None),
    is_overseas: bool | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = (
        select(AuctionCandidate)
        .where(
            AuctionCandidate.competition_name == competition_name,
            AuctionCandidate.season_label == season_label,
        )
        .order_by(AuctionCandidate.player_name.asc())
    )
    if match_status:
        stmt = stmt.where(AuctionCandidate.match_status == match_status.upper())
    if role:
        stmt = stmt.where(AuctionCandidate.registered_role.ilike(f"%{role.strip()}%"))
    if is_overseas is not None:
        stmt = stmt.where(AuctionCandidate.is_overseas.is_(is_overseas))
    rows = (await session.execute(stmt)).scalars().all()
    return [
        {
            "id": str(c.id),
            "player_id": str(c.player_id) if c.player_id else None,
            "player_name": c.player_name,
            "competition_name": c.competition_name,
            "season_label": c.season_label,
            "country": c.country,
            "registered_role": c.registered_role,
            "player_category": c.player_category,
            "registration_ref": c.registration_ref,
            "base_price": float(c.base_price) if c.base_price is not None else None,
            "currency": c.currency,
            "is_overseas": c.is_overseas,
            "capped_status": c.capped_status,
            "match_status": c.match_status,
            "availability_status": c.availability_status,
            "candidate_attributes": c.candidate_attributes,
        }
        for c in rows
    ]


@router.get("/pool/global", summary="List Global Scouting Pool distinguishing official auction availability")
async def list_global_scouting_pool(
    competition_name: str = Query(default="IPL"),
    season_label: str = Query(default="2025"),
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = select(Player).order_by(Player.canonical_name.asc()).limit(limit)
    if q:
        stmt = stmt.where(Player.canonical_name.ilike(f"%{q.strip()}%"))
    players = (await session.execute(stmt)).scalars().all()
    in_pool_ids = {
        pid
        for (pid,) in (
            await session.execute(
                select(AuctionCandidate.player_id).where(
                    AuctionCandidate.competition_name == competition_name,
                    AuctionCandidate.season_label == season_label,
                    AuctionCandidate.player_id.is_not(None),
                )
            )
        ).all()
    }
    return [
        {
            "player_id": str(p.id),
            "canonical_name": p.canonical_name,
            "country": p.country,
            "primary_role": p.primary_role,
            "identity_status": p.identity_status,
            "in_official_auction_pool": p.id in in_pool_ids,
            "pool_label": "OFFICIAL_POOL" if p.id in in_pool_ids else "GLOBAL_ONLY_NOT_IN_AUCTION",
        }
        for p in players
    ]


@router.post("/pool/{candidate_id}/resolve", summary="Manually resolve unmatched/ambiguous auction candidate")
async def resolve_candidate_endpoint(
    candidate_id: uuid.UUID,
    payload: CandidateResolveRequest,
    request: Request,
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "shortlist:write", _client_ip(request), "auction_candidate", str(candidate_id)
    )
    c = await resolve_auction_candidate(
        session=session,
        candidate_id=candidate_id,
        action=payload.action,
        player_id=payload.player_id,
        actor_label=auth.user.email,
    )
    return {
        "id": str(c.id),
        "player_id": str(c.player_id) if c.player_id else None,
        "match_status": c.match_status,
        "availability_status": c.availability_status,
    }


# --- Tenant-Private Franchise Requirements ---
@router.get("/requirements", response_model=FranchiseConfigOut | None, summary="Get tenant-private franchise auction requirements")
async def get_requirements(
    request: Request,
    competition_name: str = Query(default="IPL"),
    season_label: str = Query(default="2025"),
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> FranchiseConfigOut | None:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "budget:read", _client_ip(request), "franchise_requirements"
    )
    await _ensure_org(session, org_id)
    cfg = (
        await session.execute(
            select(FranchiseAuctionConfig).where(
                FranchiseAuctionConfig.organization_id == org_id,
                FranchiseAuctionConfig.competition_name == competition_name,
                FranchiseAuctionConfig.season_label == season_label,
            )
        )
    ).scalar_one_or_none()
    return FranchiseConfigOut.model_validate(cfg) if cfg else None


@router.put("/requirements", response_model=FranchiseConfigOut, summary="Save tenant-private franchise auction requirements")
async def upsert_requirements(
    payload: FranchiseConfigUpsertRequest,
    request: Request,
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> FranchiseConfigOut:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "budget:write", _client_ip(request), "franchise_requirements"
    )
    await _ensure_org(session, org_id)
    existing = (
        await session.execute(
            select(FranchiseAuctionConfig).where(
                FranchiseAuctionConfig.organization_id == org_id,
                FranchiseAuctionConfig.competition_name == payload.competition_name,
                FranchiseAuctionConfig.season_label == payload.season_label,
            )
        )
    ).scalar_one_or_none()
    if existing:
        for k, v in payload.model_dump().items():
            setattr(existing, k, v)
        cfg = existing
    else:
        cfg = FranchiseAuctionConfig(organization_id=org_id, **payload.model_dump())
        session.add(cfg)
    await session.commit()
    await session.refresh(cfg)
    return FranchiseConfigOut.model_validate(cfg)


# --- Tenant-Private Franchise Shortlist & Human-Approved Bid Strategy ---
@router.get("/shortlist", summary="Get tenant-private shortlist enriched with quality, suitability, valuation & bid strategy")
async def get_shortlist_endpoint(
    request: Request,
    competition_name: str = Query(default="IPL"),
    season_label: str = Query(default="2025"),
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    role = await enforce_org_membership_and_permission(
        session, auth, org_id, "shortlist:read", _client_ip(request), "franchise_shortlist"
    )
    items = await get_franchise_shortlist_with_strategy(session, org_id, competition_name, season_label)
    if not can_view_financial_data(role):
        return [_redact_shortlist_item(i) for i in items]
    return items


@router.post("/shortlist", status_code=201, summary="Add player to tenant-private franchise shortlist")
async def add_to_shortlist(
    payload: ShortlistCreateRequest,
    request: Request,
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "shortlist:write", _client_ip(request), "franchise_shortlist"
    )
    await _ensure_org(session, org_id)
    p = (await session.execute(select(Player).where(Player.id == payload.player_id))).scalar_one_or_none()
    if not p:
        raise AppError("Player not found.", code="PLAYER_NOT_FOUND", status_code=404)

    cand = (
        await session.execute(
            select(AuctionCandidate).where(
                AuctionCandidate.player_id == payload.player_id,
                AuctionCandidate.competition_name == payload.competition_name,
                AuctionCandidate.season_label == payload.season_label,
            )
        )
    ).scalar_one_or_none()

    existing = (
        await session.execute(
            select(FranchiseShortlistItem).where(
                FranchiseShortlistItem.organization_id == org_id,
                FranchiseShortlistItem.player_id == payload.player_id,
                FranchiseShortlistItem.competition_name == payload.competition_name,
                FranchiseShortlistItem.season_label == payload.season_label,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.target_role = payload.target_role or existing.target_role
        existing.priority_tier = payload.priority_tier
        existing.is_backup_for_role = payload.is_backup_for_role
        existing.backup_player_ids = payload.backup_player_ids
        existing.notes = payload.notes
        item = existing
    else:
        item = FranchiseShortlistItem(
            organization_id=org_id,
            player_id=payload.player_id,
            auction_candidate_id=cand.id if cand else None,
            competition_name=payload.competition_name,
            season_label=payload.season_label,
            target_role=payload.target_role or (cand.registered_role if cand else p.primary_role),
            priority_tier=payload.priority_tier,
            is_backup_for_role=payload.is_backup_for_role,
            backup_player_ids=payload.backup_player_ids,
            human_approval_status="PENDING_REVIEW",
            notes=payload.notes,
        )
        session.add(item)
    await session.flush()
    session.add(
        AuctionAuditEntry(
            organization_id=org_id,
            action_type="SHORTLIST_UPSERT",
            entity_type="franchise_shortlist_item",
            entity_id=str(item.id),
            actor_label=auth.user.email,
            details={"player_id": str(payload.player_id), "priority_tier": payload.priority_tier},
        )
    )
    await session.commit()
    return {"id": str(item.id), "organization_id": str(org_id), "in_official_pool": cand is not None}


@router.patch("/shortlist/{item_id}", summary="Update tenant-private shortlist item")
async def update_shortlist_item(
    item_id: uuid.UUID,
    payload: ShortlistUpdateRequest,
    request: Request,
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "shortlist:write", _client_ip(request), "franchise_shortlist", str(item_id)
    )
    item = (
        await session.execute(
            select(FranchiseShortlistItem).where(
                FranchiseShortlistItem.id == item_id,
                FranchiseShortlistItem.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not item:
        raise AppError("Shortlist item not found for this franchise.", code="SHORTLIST_NOT_FOUND", status_code=404)
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(item, k, v)
    await session.commit()
    return {"id": str(item.id), "priority_tier": item.priority_tier}


@router.delete("/shortlist/{item_id}", summary="Remove player from tenant-private franchise shortlist")
async def delete_shortlist_item(
    item_id: uuid.UUID,
    request: Request,
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "shortlist:write", _client_ip(request), "franchise_shortlist", str(item_id)
    )
    item = (
        await session.execute(
            select(FranchiseShortlistItem).where(
                FranchiseShortlistItem.id == item_id,
                FranchiseShortlistItem.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not item:
        raise AppError("Shortlist item not found for this franchise.", code="SHORTLIST_NOT_FOUND", status_code=404)
    await session.delete(item)
    await session.commit()
    return {"deleted": True, "id": str(item_id)}


@router.post("/shortlist/{item_id}/approve", summary="Mandatory human approval gate for a bid plan")
async def approve_shortlist_item(
    item_id: uuid.UUID,
    payload: ShortlistApproveRequest,
    request: Request,
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    await enforce_org_membership_and_permission(
        session, auth, org_id, "strategy:approve", _client_ip(request), "franchise_shortlist", str(item_id)
    )
    item = (
        await session.execute(
            select(FranchiseShortlistItem).where(
                FranchiseShortlistItem.id == item_id,
                FranchiseShortlistItem.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not item:
        raise AppError("Shortlist item not found for this franchise.", code="SHORTLIST_NOT_FOUND", status_code=404)
    item.human_approval_status = payload.status
    item.human_max_bid_override = payload.human_max_bid_override
    item.approved_by_name = payload.approved_by_name
    item.approved_at = datetime.now(timezone.utc)
    if payload.notes is not None:
        item.notes = payload.notes
    session.add(
        AuctionAuditEntry(
            organization_id=org_id,
            action_type=f"BID_PLAN_{payload.status}",
            entity_type="franchise_shortlist_item",
            entity_id=str(item.id),
            actor_label=f"{auth.user.email} ({payload.approved_by_name})",
            details={"override": payload.human_max_bid_override},
        )
    )
    await session.commit()
    return {
        "id": str(item.id),
        "human_approval_status": item.human_approval_status,
        "approved_by_name": item.approved_by_name,
        "auto_bid_enabled": False,
    }


@router.get("/dashboard", summary="Real database KPIs for the franchise auction dashboard")
async def auction_dashboard_endpoint(
    request: Request,
    competition_name: str = Query(default="IPL"),
    season_label: str = Query(default="2025"),
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    role = await enforce_org_membership_and_permission(
        session, auth, org_id, "shortlist:read", _client_ip(request), "auction_dashboard"
    )
    data = await get_auction_dashboard(session, org_id, competition_name, season_label)
    if not can_view_financial_data(role):
        data["budget_remaining"] = None
    return data


@router.get("/compare", summary="Compare 2–3 players with suitability, estimated value range & risk factors")
async def compare_auction_endpoint(
    request: Request,
    player_ids: str = Query(..., description="Comma-separated 2 or 3 player UUIDs"),
    competition_name: str = Query(default="IPL"),
    season_label: str = Query(default="2025"),
    organization_id: uuid.UUID | None = Query(default=None),
    x_organization_id: str | None = Header(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    org_id = _resolve_org_id(organization_id, x_organization_id, auth.organization_id)
    role = await enforce_org_membership_and_permission(
        session, auth, org_id, "analytics:read", _client_ip(request), "auction_compare"
    )
    try:
        pids = [uuid.UUID(p.strip()) for p in player_ids.split(",") if p.strip()]
    except ValueError as exc:
        raise AppError("Invalid UUID in player_ids.", code="INVALID_UUID", status_code=400) from exc
    data = await compare_auction_candidates(session, org_id, pids, competition_name, season_label)
    if not can_view_financial_data(role):
        for p in data.get("players", []):
            p["valuation"] = None
        data["disclaimer"] = "Financial valuations redacted for your role."
    return data
