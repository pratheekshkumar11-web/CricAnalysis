"""Parameterized PostgreSQL queries for system-level record counts."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Competition,
    Delivery,
    IngestionJob,
    Match,
    Organization,
    Player,
    Season,
    Team,
)
from app.schemas.system import DatabaseCounts


class SystemRepository:
    """Read-only repository querying live database entity counts."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_entity_counts(self) -> DatabaseCounts:
        """Return actual row counts across core foundational tables."""
        models_map = {
            "players": Player,
            "matches": Match,
            "competitions": Competition,
            "seasons": Season,
            "teams": Team,
            "deliveries": Delivery,
            "ingestion_jobs": IngestionJob,
            "organizations": Organization,
        }
        counts: dict[str, int] = {}
        for key, model in models_map.items():
            result = await self._session.execute(select(func.count()).select_from(model))
            counts[key] = int(result.scalar_one() or 0)
        return DatabaseCounts(**counts)
