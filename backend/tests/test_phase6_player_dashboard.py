"""Phase 6 unit & OpenAPI contract tests for player insights, filters, sorting, and 3-level profile."""

import pytest

from app.services.player_insights import generate_strengths_and_weaknesses


def test_strengths_and_weaknesses_respects_sample_thresholds() -> None:
    bat_overall = {"balls_faced": 100, "strike_rate": 132.0, "matches": 8}
    bat_by_phase = {
        "DEATH": {"balls_faced": 28, "innings": 5, "matches": 5, "strike_rate": 168.0, "dot_ball_percentage": 18.0},
        "POWERPLAY": {"balls_faced": 30, "innings": 6, "matches": 6, "strike_rate": 142.0, "boundary_percentage": 23.3},
    }
    bat_vs_bt = {
        "PACE": {"balls_faced": 55, "strike_rate": 148.0, "matches": 8},
        "SPIN": {"balls_faced": 45, "strike_rate": 110.0, "matches": 7},
    }
    bat_phase_bt = {
        "MIDDLE_VS_SPIN": {"balls_faced": 22, "strike_rate": 98.0, "dot_ball_percentage": 46.0, "matches": 5},
    }
    bowl_overall = {"legal_balls": 48, "economy_rate": 6.8, "dot_ball_percentage": 40.0, "matches": 4}
    bowl_by_phase = {
        "DEATH": {"legal_balls": 18, "economy_rate": 7.9, "wickets": 3, "matches": 4},
    }
    pressure_dash = {
        "batter": {
            "high_pressure_balls": 20,
            "high_pressure_innings": 4,
            "pressure_strike_rate": 160.0,
            "pressure_runs_above_expected": 7.5,
            "chase_performance": {"balls_faced": 6, "matches": 1},  # tiny -> must emit LIMITED_EVIDENCE
        },
        "bowler": {
            "pressure_legal_balls": 8,  # tiny -> must emit LIMITED_EVIDENCE
        },
    }

    obs = generate_strengths_and_weaknesses(
        batting_overall=bat_overall,
        batting_by_phase=bat_by_phase,
        batting_vs_bowling_type=bat_vs_bt,
        batting_by_phase_bowl_type=bat_phase_bt,
        bowling_overall=bowl_overall,
        bowling_by_phase=bowl_by_phase,
        pressure_dashboard=pressure_dash,
    )
    titles = {o["title"] for o in obs}
    assert "Strong death-over strike rate" in titles
    assert "Lower output against spin in middle overs" in titles
    assert "Limited chase batting sample" in titles
    assert "Disciplined economy and dot-ball control" in titles
    assert "Effective death-over containment" in titles
    assert "Limited high-pressure bowling sample" in titles


def test_strengths_and_weaknesses_never_hallucinates_on_tiny_sample() -> None:
    obs = generate_strengths_and_weaknesses(
        batting_overall={"balls_faced": 4, "strike_rate": 250.0, "matches": 1},
        batting_by_phase={},
        batting_vs_bowling_type={},
        batting_by_phase_bowl_type={},
        bowling_overall={"legal_balls": 0},
        bowling_by_phase={},
        pressure_dashboard={"batter": {}, "bowler": {}},
    )
    assert len(obs) == 1
    assert obs[0]["category"] == "LIMITED_EVIDENCE"
    assert obs[0]["confidence"] == "LOW"


@pytest.mark.asyncio
async def test_phase6_directory_filter_and_sort_params_in_openapi(async_client) -> None:
    res = await async_client.get("/openapi.json")
    assert res.status_code == 200
    params = {
        p["name"]
        for p in res.json()["paths"]["/api/v1/analytics/players"]["get"]["parameters"]
    }
    for expected in (
        "q",
        "format_code",
        "competition_id",
        "season_id",
        "team_id",
        "country",
        "primary_role",
        "batting_style",
        "bowling_style",
        "auction_status",
        "min_coverage_pct",
        "sort_by",
        "sort_dir",
    ):
        assert expected in params, f"Missing Phase 6 param: {expected}"
