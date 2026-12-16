"""System health, overview, and module readiness API endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db_session
from app.schemas.system import HealthResponse, ModuleReadiness, SystemOverviewResponse
from app.services.system_service import (
    MODULE_ROADMAP,
    get_health_status,
    get_system_overview,
)

router = APIRouter(prefix="/system", tags=["System"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Detailed system health check",
    description="Verifies PostgreSQL connectivity and DuckDB/Parquet analytical readiness.",
)
async def system_health() -> HealthResponse:
    """Return detailed database and analytical lakehouse health."""
    return await get_health_status()


@router.get(
    "/overview",
    response_model=SystemOverviewResponse,
    summary="Live platform overview counts",
    description="Queries PostgreSQL for live table counts and reports module readiness.",
)
async def system_overview(
    session: AsyncSession = Depends(get_db_session),
) -> SystemOverviewResponse:
    """Return actual database counts and module status."""
    return await get_system_overview(session)


@router.get(
    "/modules",
    response_model=list[ModuleReadiness],
    summary="List platform modules and phase readiness",
)
async def list_modules() -> list[ModuleReadiness]:
    """Return phase-by-phase module readiness matrix."""
    return MODULE_ROADMAP
