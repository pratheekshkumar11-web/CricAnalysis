"""Phase 4 Cricket Statistics, Pre-Delivery Match State & BPS/WPS Pressure Endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.database.session import get_db_session
from app.models import Delivery, DeliveryMatchState, Innings, PressureConfig
from app.schemas.analytics import (
    ComputePressureRequest,
    ComputePressureResponse,
    DeliveryMatchStateOut,
    PlayerAnalyticsDirectoryResponse,
    PlayerIntelligenceResponse,
    PressureConfigOut,
)
from app.services.cricket_analytics import (
    get_player_intelligence_analytics,
    list_player_analytics_directory,
)
from app.services.derived_state_pipeline import compute_and_store_match_states

router = APIRouter(prefix="/analytics", tags=["Cricket Statistics & Pressure Engine"])


@router.get(
    "/pressure/config",
    response_model=list[PressureConfigOut],
    summary="Inspect active versioned BPS/WPS weights and pressure tier thresholds",
)
async def get_pressure_configs(
    session: AsyncSession = Depends(get_db_session),
) -> list[PressureConfigOut]:
    rows = (
        await session.execute(
            select(PressureConfig).where(PressureConfig.is_active.is_(True))
        )
    ).scalars().all()
    return [PressureConfigOut.model_validate(r) for r in rows]


@router.post(
    "/compute-pressure",
    response_model=ComputePressureResponse,
    summary="Compute or recompute pre-delivery match states and BPS/WPS into derived storage",
)
async def compute_pressure_states(
    payload: ComputePressureRequest,
    session: AsyncSession = Depends(get_db_session),
) -> ComputePressureResponse:
    res = await compute_and_store_match_states(session, match_id=payload.match_id)
    return ComputePressureResponse(**res)


@router.get(
    "/matches/{match_id}/states",
    response_model=list[DeliveryMatchStateOut],
    summary="Inspect derived pre-delivery match states and BPS/WPS scores for a match",
)
async def get_match_delivery_states(
    match_id: uuid.UUID,
    innings_number: int | None = Query(default=None, ge=1, le=4),
    limit: int = Query(default=300, ge=1, le=1000),
    session: AsyncSession = Depends(get_db_session),
) -> list[DeliveryMatchStateOut]:
    stmt = (
        select(DeliveryMatchState)
        .join(Delivery, DeliveryMatchState.delivery_id == Delivery.id)
        .join(Innings, DeliveryMatchState.innings_id == Innings.id)
        .where(DeliveryMatchState.match_id == match_id)
        .order_by(Innings.innings_number.asc(), Delivery.over_number.asc(), Delivery.ball_sequence.asc())
        .limit(limit)
    )
    if innings_number is not None:
        stmt = stmt.where(Innings.innings_number == innings_number)
    rows = (await session.execute(stmt)).scalars().all()
    if not rows:
        raise AppError(
            "No derived match states found for this match. Trigger /analytics/compute-pressure first.",
            code="DERIVED_STATES_NOT_FOUND",
            status_code=404,
        )
    return [DeliveryMatchStateOut.model_validate(r) for r in rows]


@router.get(
    "/players",
    response_model=PlayerAnalyticsDirectoryResponse,
    summary="Search, filter & sort players with aggregated format/competition/season batting & bowling stats",
)
async def search_players_analytics(
    q: str | None = Query(default=None, max_length=120),
    format_code: str | None = Query(default=None),
    competition_id: uuid.UUID | None = Query(default=None),
    season_id: uuid.UUID | None = Query(default=None),
    team_id: uuid.UUID | None = Query(default=None),
    country: str | None = Query(default=None),
    primary_role: str | None = Query(default=None),
    batting_style: str | None = Query(default=None),
    bowling_style: str | None = Query(default=None),
    auction_status: str | None = Query(default=None, description="ALL | OFFICIAL_POOL | GLOBAL_ONLY"),
    min_coverage_pct: float = Query(default=0.0, ge=0.0, le=100.0),
    min_balls: int = Query(default=0, ge=0),
    sort_by: str = Query(default="canonical_name"),
    sort_dir: str = Query(default="asc", pattern="^(asc|desc)$"),
    limit: int = Query(default=100, ge=1, le=500),
    session: AsyncSession = Depends(get_db_session),
) -> PlayerAnalyticsDirectoryResponse:
    data = await list_player_analytics_directory(
        session=session,
        q=q,
        format_code=format_code,
        competition_id=competition_id,
        season_id=season_id,
        team_id=team_id,
        country=country,
        primary_role=primary_role,
        batting_style=batting_style,
        bowling_style=bowling_style,
        auction_status=auction_status,
        min_coverage_pct=min_coverage_pct,
        min_balls=min_balls,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
    )
    return PlayerAnalyticsDirectoryResponse(**data)


@router.get(
    "/players/{player_id}",
    response_model=PlayerIntelligenceResponse,
    summary="Full batting, bowling, phase, pace/spin, and pressure performance breakdown",
)
async def get_player_analytics_detail(
    player_id: uuid.UUID,
    format_code: str | None = Query(default=None),
    competition_id: uuid.UUID | None = Query(default=None),
    season_id: uuid.UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> PlayerIntelligenceResponse:
    data = await get_player_intelligence_analytics(
        session=session,
        player_id=player_id,
        format_code=format_code,
        competition_id=competition_id,
        season_id=season_id,
    )
    return PlayerIntelligenceResponse(**data)
