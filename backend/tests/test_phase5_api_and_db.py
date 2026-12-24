"""Phase 5 database schema, Alembic offline SQL, and OpenAPI endpoint contract tests."""

import subprocess
import sys
from pathlib import Path

import pytest

from app.database.base import Base
import app.models  # noqa: F401


def test_phase5_tables_and_migration_registered() -> None:
    expected = {
        "ml_training_runs",
        "ml_model_registry",
        "player_reliability_profiles",
        "player_archetypes",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))

    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE ml_training_runs" in result.stdout
    assert "CREATE TABLE ml_model_registry" in result.stdout
    assert "CREATE TABLE player_reliability_profiles" in result.stdout
    assert "CREATE TABLE player_archetypes" in result.stdout


@pytest.mark.asyncio
async def test_phase5_openapi_endpoints_registered(async_client) -> None:
    res = await async_client.get("/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]
    for route in (
        "/api/v1/ml/audit",
        "/api/v1/ml/train",
        "/api/v1/ml/runs",
        "/api/v1/ml/models",
        "/api/v1/ml/models/{model_id}/review",
        "/api/v1/ml/reliability/compute",
        "/api/v1/ml/reliability/{player_id}",
        "/api/v1/ml/archetypes",
        "/api/v1/ml/similar/{player_id}",
        "/api/v1/ml/predict/delivery",
        "/api/v1/ml/compare",
    ):
        assert route in paths, f"Missing route {route}"
