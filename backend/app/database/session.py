"""Async PostgreSQL session management and DuckDB analytical helper."""

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path

import duckdb
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Lazily create and return the async SQLAlchemy engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        connect_args = {"timeout": 2} if "+asyncpg" in settings.database_url else {}
        pool_kwargs = (
            {"poolclass": NullPool}
            if settings.environment == "development"
            else {"pool_pre_ping": True, "pool_size": 5, "max_overflow": 10}
        )
        _engine = create_async_engine(
            settings.database_url,
            connect_args=connect_args,
            **pool_kwargs,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the async session maker bound to the shared engine."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def dispose_engine() -> None:
    """Dispose database connection pool cleanly on application shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a scoped async SQLAlchemy session."""
    factory = get_session_factory()
    async with factory() as session:
        yield session


async def check_postgres_health() -> tuple[bool, str | None]:
    """Verify PostgreSQL connectivity via a fast bounded SELECT 1 probe."""
    try:
        engine = get_engine()

        async def _probe() -> None:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

        await asyncio.wait_for(_probe(), timeout=2.5)
        return True, None
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def check_duckdb_health() -> tuple[bool, int, str | None]:
    """Verify DuckDB execution and count Parquet files in processed lakehouse."""
    settings = get_settings()
    parquet_root = Path(settings.parquet_dir)
    try:
        parquet_root.mkdir(parents=True, exist_ok=True)
        parquet_count = len(list(parquet_root.rglob("*.parquet")))
        with duckdb.connect(database=":memory:") as conn:
            conn.execute("SELECT 1").fetchone()
        return True, parquet_count, None
    except Exception as exc:
        return False, 0, f"{type(exc).__name__}: {exc}"
