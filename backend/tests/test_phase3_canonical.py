"""Unit and contract tests for Phase 3 canonical schema, formats, identity rules, and APIs."""

import subprocess
import sys
from pathlib import Path

import pytest

from app.database.base import Base
import app.models  # noqa: F401
from app.services.cricket_formats import is_bowler_credited_wicket, normalize_format_code
from app.services.identity_resolution import _is_abbreviated_pair, normalize_entity_name


def test_cricket_format_normalization() -> None:
    assert normalize_format_code("T10") == "T10"
    assert normalize_format_code("T20I") == "T20"
    assert normalize_format_code("The Hundred") == "HUNDRED"
    assert normalize_format_code("ODI") == "ODI"
    assert normalize_format_code("Test Match") == "TEST"
    assert normalize_format_code("First-Class") == "FC"
    assert normalize_format_code("List A") == "LIST_A"
    assert normalize_format_code("Beach Exhibition") == "OTHER"


def test_dismissal_bowler_credit_rules() -> None:
    assert is_bowler_credited_wicket("bowled") is True
    assert is_bowler_credited_wicket("caught") is True
    assert is_bowler_credited_wicket("lbw") is True
    assert is_bowler_credited_wicket("stumped") is True
    assert is_bowler_credited_wicket("hit wicket") is True
    assert is_bowler_credited_wicket("run out") is False
    assert is_bowler_credited_wicket("retired hurt") is False
    assert is_bowler_credited_wicket("obstructing the field") is False
    assert is_bowler_credited_wicket("timed out") is False


def test_name_normalization_and_abbreviation_detection() -> None:
    assert normalize_entity_name("  V.   Köhli ") == "v kohli"
    assert _is_abbreviated_pair("v kohli", "virat kohli") is True
    assert _is_abbreviated_pair("r sharma", "rohit sharma") is True
    assert _is_abbreviated_pair("rohit sharma", "rahul sharma") is False


def test_all_phase3_canonical_tables_registered() -> None:
    required_tables = {
        "players",
        "player_aliases",
        "player_external_ids",
        "player_roles",
        "player_batting_styles",
        "player_bowling_styles",
        "competitions",
        "seasons",
        "teams",
        "venues",
        "competition_team_mapping",
        "matches",
        "match_teams",
        "innings",
        "deliveries",
        "dismissals",
        "player_appearances",
        "scorecards",
        "player_match_stats",
        "data_sources",
        "ingestion_jobs",
        "source_schema_mappings",
        "data_quality_reports",
        "cricket_formats",
        "identity_resolution_queue",
    }
    assert required_tables.issubset(set(Base.metadata.tables.keys()))


def test_alembic_phase3_offline_sql_generation() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE player_aliases" in result.stdout
    assert "CREATE TABLE dismissals" in result.stdout
    assert "CREATE TABLE player_match_stats" in result.stdout
    assert "CREATE TABLE identity_resolution_queue" in result.stdout


@pytest.mark.asyncio
async def test_phase3_endpoints_contract(async_client) -> None:
    res = await async_client.get("/openapi.json")
    assert res.status_code == 200
    paths = set(res.json()["paths"].keys())
    assert {
        "/api/v1/identity/formats",
        "/api/v1/identity/players",
        "/api/v1/identity/players/{player_id}",
        "/api/v1/identity/players/resolve-check",
        "/api/v1/identity/queue",
        "/api/v1/identity/queue/{queue_id}/resolve",
        "/api/v1/identity/reconcile/matches/{match_id}",
    }.issubset(paths)
