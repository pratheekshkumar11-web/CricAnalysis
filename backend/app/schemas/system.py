"""Pydantic response schemas for Phase 1 system health and overview endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DatabaseHealth(BaseModel):
    """PostgreSQL connectivity status."""

    connected: bool
    engine: str = "postgresql+asyncpg"
    detail: str | None = None


class LakehouseHealth(BaseModel):
    """DuckDB and Parquet analytical storage status."""

    ready: bool
    parquet_files: int = 0
    detail: str | None = None


class HealthResponse(BaseModel):
    """Health check payload."""

    status: Literal["healthy", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    database: DatabaseHealth
    lakehouse: LakehouseHealth


class DatabaseCounts(BaseModel):
    """Live row counts queried directly from PostgreSQL tables."""

    players: int = 0
    matches: int = 0
    competitions: int = 0
    seasons: int = 0
    teams: int = 0
    deliveries: int = 0
    ingestion_jobs: int = 0
    organizations: int = 0


class ModuleReadiness(BaseModel):
    """Phase-by-phase readiness status for platform modules."""

    key: str
    name: str
    route: str
    phase: int
    status: Literal["active", "foundation_ready", "planned"]
    description: str


class SystemOverviewResponse(BaseModel):
    """Platform overview grounded strictly in real database counts."""

    database_connected: bool
    database_error: str | None = None
    counts: DatabaseCounts = Field(default_factory=DatabaseCounts)
    modules: list[ModuleReadiness]
    timestamp: datetime
