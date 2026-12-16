"""Canonical cricket database, format registry, identity resolution, and reconciliation endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.database.session import get_db_session
from app.models import CricketFormat, IdentityResolutionQueue, Player
from app.schemas.identity import (
    CricketFormatOut,
    DryRunResolveRequest,
    DryRunResolveResponse,
    IdentityQueueItemOut,
    IdentityResolveRequest,
    MatchReconciliationOut,
    PlayerCanonicalDetailOut,
    PlayerCanonicalOut,
    ReconciliationFindingOut,
)
from app.services.identity_resolution import resolve_player_identity, resolve_queue_item
from app.services.reconciliation import reconcile_match

router = APIRouter(prefix="/identity", tags=["Canonical Database & Player Identity"])


@router.get(
    "/formats",
    response_model=list[CricketFormatOut],
    summary="List canonical cricket formats",
)
async def list_formats(
    session: AsyncSession = Depends(get_db_session),
) -> list[CricketFormatOut]:
    rows = (await session.execute(select(CricketFormat).order_by(CricketFormat.code.asc()))).scalars().all()
    return [CricketFormatOut.model_validate(r) for r in rows]


@router.get(
    "/players",
    response_model=list[PlayerCanonicalOut],
    summary="Search canonical players and verification status",
)
async def list_canonical_players(
    q: str | None = Query(default=None, max_length=120),
    identity_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db_session),
) -> list[PlayerCanonicalOut]:
    stmt = select(Player).order_by(Player.canonical_name.asc()).limit(limit)
    if q:
        stmt = stmt.where(Player.canonical_name.ilike(f"%{q.strip()}%"))
    if identity_status:
        stmt = stmt.where(Player.identity_status == identity_status)
    rows = (await session.execute(stmt)).scalars().all()
    return [PlayerCanonicalOut.model_validate(r) for r in rows]


@router.get(
    "/players/{player_id}",
    response_model=PlayerCanonicalDetailOut,
    summary="Inspect canonical player profile with aliases and external IDs",
)
async def get_canonical_player(
    player_id: uuid.UUID,
    session: AsyncSession = Depends(get_db_session),
) -> PlayerCanonicalDetailOut:
    player = (
        await session.execute(
            select(Player)
            .where(Player.id == player_id)
            .options(selectinload(Player.aliases), selectinload(Player.external_ids))
        )
    ).scalar_one_or_none()
    if not player:
        raise AppError("Canonical player not found.", code="PLAYER_NOT_FOUND", status_code=404)
    return PlayerCanonicalDetailOut.model_validate(player)


@router.post(
    "/players/resolve-check",
    response_model=DryRunResolveResponse,
    summary="Dry-run player identity resolution without mutating canonical tables",
)
async def dry_run_player_resolution(
    payload: DryRunResolveRequest,
    session: AsyncSession = Depends(get_db_session),
) -> DryRunResolveResponse:
    res = await resolve_player_identity(
        session=session,
        data_source_id=payload.data_source_id,
        raw_name=payload.raw_name,
        external_id=payload.external_id,
        attributes={
            "country": payload.country,
            "date_of_birth": payload.date_of_birth.isoformat() if payload.date_of_birth else None,
        },
        dry_run=True,
    )
    return DryRunResolveResponse(
        resolution_method=res.resolution_method,
        identity_status=res.identity_status,
        queued_for_review=res.queued_for_review,
        confidence=res.confidence,
        matched_player_id=None if res.was_created else res.player.id,
        matched_canonical_name=None if res.was_created else res.player.canonical_name,
    )


@router.get(
    "/queue",
    response_model=list[IdentityQueueItemOut],
    summary="List ambiguous player identity resolution requests",
)
async def list_identity_queue(
    status: str = Query(default="PENDING"),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db_session),
) -> list[IdentityQueueItemOut]:
    stmt = (
        select(IdentityResolutionQueue)
        .order_by(desc(IdentityResolutionQueue.created_at))
        .limit(limit)
    )
    if status != "ALL":
        stmt = stmt.where(IdentityResolutionQueue.status == status)
    rows = (await session.execute(stmt)).scalars().all()
    return [IdentityQueueItemOut.model_validate(r) for r in rows]


@router.post(
    "/queue/{queue_id}/resolve",
    response_model=IdentityQueueItemOut,
    summary="Manually confirm or link an ambiguous player identity",
)
async def resolve_identity_queue_entry(
    queue_id: uuid.UUID,
    payload: IdentityResolveRequest,
    session: AsyncSession = Depends(get_db_session),
) -> IdentityQueueItemOut:
    item = await resolve_queue_item(
        session=session,
        queue_id=queue_id,
        action=payload.action,
        target_player_id=payload.target_player_id,
    )
    return IdentityQueueItemOut.model_validate(item)


@router.get(
    "/reconcile/matches/{match_id}",
    response_model=MatchReconciliationOut,
    summary="Run canonical match, innings, delivery, and scorecard reconciliation",
)
async def get_match_reconciliation(
    match_id: uuid.UUID,
    session: AsyncSession = Depends(get_db_session),
) -> MatchReconciliationOut:
    rep = await reconcile_match(session, match_id)
    return MatchReconciliationOut(
        match_id=rep.match_id,
        source_match_key=rep.source_match_key,
        is_reconciled=rep.is_reconciled,
        innings_checked=rep.innings_checked,
        deliveries_checked=rep.deliveries_checked,
        findings=[
            ReconciliationFindingOut(
                scope=f.scope,
                severity=f.severity,
                code=f.code,
                message=f.message,
            )
            for f in rep.findings
        ],
    )
