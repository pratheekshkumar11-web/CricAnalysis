"""Tests for password hashing, model metadata completeness, and Alembic offline SQL."""

from pathlib import Path
import subprocess
import sys

import pytest

from app.core.security import hash_password, verify_password
from app.database.base import Base
import app.models  # noqa: F401


def test_argon2_password_hashing_and_verification() -> None:
    hashed = hash_password("CricAnalysis!2026Strong")
    assert hashed.startswith("$argon2id$")
    assert verify_password("CricAnalysis!2026Strong", hashed) is True
    assert verify_password("WrongPassword123", hashed) is False


def test_short_password_rejected() -> None:
    with pytest.raises(ValueError):
        hash_password("short")


def test_all_planned_foundation_tables_registered() -> None:
    expected_tables = {
        "organizations",
        "users",
        "organization_memberships",
        "data_sources",
        "ingestion_jobs",
        "competitions",
        "seasons",
        "teams",
        "players",
        "matches",
        "innings",
        "player_appearances",
        "deliveries",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))


def test_alembic_offline_sql_generation() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE deliveries" in result.stdout
    assert "CREATE TABLE organization_memberships" in result.stdout
