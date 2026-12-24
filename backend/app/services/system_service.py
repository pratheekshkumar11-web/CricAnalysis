"""System health, readiness, and overview business logic."""

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.session import check_duckdb_health, check_postgres_health
from app.repositories.system_repository import SystemRepository
from app.schemas.system import (
    DatabaseCounts,
    DatabaseHealth,
    HealthResponse,
    LakehouseHealth,
    ModuleReadiness,
    SystemOverviewResponse,
)

MODULE_ROADMAP: list[ModuleReadiness] = [
    ModuleReadiness(
        key="overview",
        name="Overview",
        route="/",
        phase=1,
        status="active",
        description="Live database health, platform counts, and module readiness.",
    ),
    ModuleReadiness(
        key="data_management",
        name="Data Management",
        route="/data-management",
        phase=2,
        status="active",
        description="Schema detection, multi-format uploads, validation, and provenance tracking.",
    ),
    ModuleReadiness(
        key="player_explorer",
        name="Player Explorer",
        route="/players",
        phase=6,
        status="active",
        description="11-facet player search, auction-pool status, coverage filter, and sortable statistics.",
    ),
    ModuleReadiness(
        key="player_intelligence",
        name="Player Intelligence",
        route="/intelligence",
        phase=6,
        status="active",
        description="3-level player profiles, pressure dashboards, consistency heatmap, evidence & insights.",
    ),
    ModuleReadiness(
        key="player_comparison",
        name="Player Comparison",
        route="/compare",
        phase=5,
        status="active",
        description="Side-by-side comparison of 2–3 players with reliability, CIs, and disparity warnings.",
    ),
    ModuleReadiness(
        key="ml_reliability_engine",
        name="ML & Reliability",
        route="/ml",
        phase=5,
        status="active",
        description="Data readiness audit, multi-algorithm model registry, SHAP explainability, archetypes & anomalies.",
    ),
    ModuleReadiness(
        key="auction_strategy",
        name="Auction Strategy",
        route="/auction",
        phase=7,
        status="active",
        description="Three player pools, configurable season rules, valuation ranges, shortlist & human bid approval.",
    ),
    ModuleReadiness(
        key="security_centre",
        name="Security Centre",
        route="/security",
        phase=8,
        status="active",
        description="Auth sessions, TOTP MFA, 5-role RBAC, RLS, private file vault, audit logs & OWASP posture.",
    ),
    ModuleReadiness(
        key="settings",
        name="Settings",
        route="/settings",
        phase=1,
        status="active",
        description="Environment diagnostics, theme preferences, and workspace settings.",
    ),
]


async def get_health_status() -> HealthResponse:
    """Compute live health diagnostics for PostgreSQL and DuckDB/Parquet."""
    settings = get_settings()
    pg_ok, pg_err = await check_postgres_health()
    duck_ok, parquet_count, duck_err = check_duckdb_health()

    overall_status = "healthy" if (pg_ok and duck_ok) else "degraded"
    return HealthResponse(
        status=overall_status,
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp=datetime.now(timezone.utc),
        database=DatabaseHealth(connected=pg_ok, detail=pg_err),
        lakehouse=LakehouseHealth(
            ready=duck_ok, parquet_files=parquet_count, detail=duck_err
        ),
    )


async def get_system_overview(session: AsyncSession) -> SystemOverviewResponse:
    """Return live database counts without fabricating placeholder analytics."""
    pg_ok, pg_err = await check_postgres_health()
    if not pg_ok:
        return SystemOverviewResponse(
            database_connected=False,
            database_error=pg_err,
            counts=DatabaseCounts(),
            modules=MODULE_ROADMAP,
            timestamp=datetime.now(timezone.utc),
        )

    repo = SystemRepository(session)
    try:
        counts = await repo.get_entity_counts()
        return SystemOverviewResponse(
            database_connected=True,
            database_error=None,
            counts=counts,
            modules=MODULE_ROADMAP,
            timestamp=datetime.now(timezone.utc),
        )
    except Exception as exc:
        return SystemOverviewResponse(
            database_connected=False,
            database_error=f"{type(exc).__name__}: {exc}",
            counts=DatabaseCounts(),
            modules=MODULE_ROADMAP,
            timestamp=datetime.now(timezone.utc),
        )
