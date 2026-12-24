"""Phase 7 unit & contract tests for Auction Suitability, Valuation, Strategy, DB & OpenAPI."""

import subprocess
import sys
from pathlib import Path

import pytest

from app.database.base import Base
import app.models  # noqa: F401
from app.services.auction_engine import (
    VALUATION_DISCLAIMER,
    build_bid_strategy,
    compute_franchise_suitability,
    compute_player_quality_score,
    estimate_auction_valuation,
)


def test_quality_suitability_valuation_stay_separate_and_respect_overseas_cap() -> None:
    bat_overall = {"balls_faced": 120, "strike_rate": 152.0, "runs_above_expected": 18.0}
    bowl_overall = {"legal_balls": 0}
    q_score, q_src = compute_player_quality_score(bat_overall, bowl_overall, 68.5, None)
    assert q_score == 68.5 and q_src == "EMPIRICAL_BAYES_ADJUSTED"

    # Overseas player when franchise has 0 overseas slots left -> flagged ineligible & PASS_RISK!
    suit = compute_franchise_suitability(
        quality_score=q_score,
        batting_overall=bat_overall,
        bowling_overall=bowl_overall,
        batting_by_phase={"DEATH": {"balls_faced": 40, "strike_rate": 172.0}},
        bowling_by_phase={},
        batting_by_comp={"IPL": bat_overall},
        batting_by_format={"T20": bat_overall},
        pressure_dashboard={"batter": {"high_pressure_balls": 30, "pressure_runs_above_expected": 10.0}, "bowler": {}},
        reliability_score=74.0,
        evidence_confidence=80.0,
        recent_form={"runs_vs_expected": 6.0},
        target_role="Finisher",
        is_overseas=True,
        availability_status="REGISTERED",
        in_official_pool=True,
        franchise_cfg={
            "required_roles": {"Finisher": 2},
            "priority_positions": ["Finisher"],
            "max_overseas": 8,
            "current_overseas_count": 8,  # ZERO slots left!
        },
    )
    assert suit["overseas_eligible"] is False
    assert any("No overseas slots remaining" in r for r in suit["risk_factors"])
    assert suit["suitability_score"] != q_score

    val = estimate_auction_valuation(
        base_price=150.0,
        currency="INR_LAKHS",
        quality_score=q_score,
        suitability_score=suit["suitability_score"],
        evidence_confidence=80.0,
        role_scarcity_count=2,
        historical_comp_prices=[200.0, 350.0, 500.0],
        purse_remaining=600.0,
        players_needed_total=5,
        min_slot_reserve_price=30.0,
    )
    assert val["valuation_type"] == "ESTIMATED_RANGE_SPECULATIVE"
    assert val["disclaimer"] == VALUATION_DISCLAIMER
    # Reserve holds 4 * 30 = 120 -> reserve_safe_max = 480!
    assert val["reserve_safe_max_bid"] == 480.0
    assert val["proposed_max_bid"] <= val["reserve_safe_max_bid"]

    strat = build_bid_strategy(
        player_name="Overseas Finisher",
        target_role="Finisher",
        suitability=suit,
        valuation=val,
        human_max_bid_override=None,
        human_approval_status="PENDING_REVIEW",
        backup_candidates=[],
        in_official_pool=True,
        needed_in_role=2,
    )
    assert strat["recommended_priority"] == "PASS_RISK"
    assert strat["auto_bid_enabled"] is False


def test_global_only_player_flagged_not_in_official_auction_pool() -> None:
    suit = compute_franchise_suitability(
        quality_score=60.0,
        batting_overall={"balls_faced": 50, "strike_rate": 140.0, "runs_above_expected": 5.0},
        bowling_overall={"legal_balls": 0},
        batting_by_phase={},
        bowling_by_phase={},
        batting_by_comp={"Domestic T20": {}},
        batting_by_format={"T20": {}},
        pressure_dashboard={},
        reliability_score=55.0,
        evidence_confidence=40.0,
        recent_form={},
        target_role="Batter",
        is_overseas=False,
        availability_status="NOT_REGISTERED",
        in_official_pool=False,
        franchise_cfg=None,
    )
    assert any("NOT in the Official Auction Pool" in r for r in suit["risk_factors"])
    assert suit["t20_evidence_source"] == "T20 evidence (non-IPL competition)"


def test_phase7_tables_and_migration_registered() -> None:
    expected = {
        "auction_season_rules",
        "franchise_auction_configs",
        "historical_auction_prices",
        "franchise_shortlist_items",
        "auction_audit_entries",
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
    assert "CREATE TABLE auction_season_rules" in result.stdout
    assert "CREATE TABLE franchise_shortlist_items" in result.stdout


@pytest.mark.asyncio
async def test_phase7_auction_endpoints_registered(async_client) -> None:
    res = await async_client.get("/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]
    for route in (
        "/api/v1/auction/organizations",
        "/api/v1/auction/rules",
        "/api/v1/auction/pool/upload",
        "/api/v1/auction/pool",
        "/api/v1/auction/pool/global",
        "/api/v1/auction/pool/{candidate_id}/resolve",
        "/api/v1/auction/requirements",
        "/api/v1/auction/shortlist",
        "/api/v1/auction/shortlist/{item_id}/approve",
        "/api/v1/auction/dashboard",
        "/api/v1/auction/compare",
    ):
        assert route in paths, f"Missing route {route}"
