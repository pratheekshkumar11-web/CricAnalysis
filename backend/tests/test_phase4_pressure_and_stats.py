"""Comprehensive unit tests for Phase 4 match-state reconstruction, BPS/WPS pressure, and schema."""

import subprocess
import sys
from pathlib import Path

import pytest

from app.database.base import Base
import app.models  # noqa: F401
from app.services.match_state_engine import reconstruct_innings_states
from app.services.pressure_engine import PressureSettings, calculate_delivery_pressure


def _assert_bounds(ev) -> None:
    assert 0.0 <= ev.batter_pressure_score <= 100.0
    assert 0.0 <= ev.bowler_pressure_score <= 100.0
    assert ev.batter_pressure_tier in {"LOW", "MODERATE", "HIGH", "CRITICAL"}
    assert ev.bowler_pressure_tier in {"LOW", "MODERATE", "HIGH", "CRITICAL"}
    for key, val in ev.bps_components.items():
        assert 0.0 <= val <= 1.0, (key, val)
    for key, val in ev.wps_components.items():
        assert 0.0 <= val <= 1.0, (key, val)
    assert 0.0 <= ev.win_probability_batting <= 1.0


def test_t20_first_innings_phases_and_par_pressure() -> None:
    # Build 100 deliveries spanning Powerplay (0-35), Middle (36-89), and Death (90+)
    deliveries = [
        {
            "id": f"d-{i}",
            "over_number": i // 6,
            "ball_sequence": (i % 6) + 1,
            "total_runs": 1,
            "is_legal_ball": True,
            "is_wicket": i in {5, 11, 17, 45},
        }
        for i in range(100)
    ]
    states = reconstruct_innings_states(deliveries, format_code="T20", innings_number=1, target_runs=None)
    assert len(states) == 100
    assert states[0].innings_phase == "POWERPLAY"
    assert states[0].balls_remaining == 120
    assert states[0].current_score == 0
    assert states[36].innings_phase == "MIDDLE"
    assert states[90].innings_phase == "DEATH"
    assert states[90].expected_par_score is not None and states[90].expected_par_score > 100
    assert states[90].required_run_rate is None

    ev_pp = calculate_delivery_pressure(states[18])
    ev_death = calculate_delivery_pressure(states[95])
    _assert_bounds(ev_pp)
    _assert_bounds(ev_death)
    # Struggling behind par (95 off 95 vs ~130 par) with 4 down in death creates higher batter pressure
    assert ev_death.batter_pressure_score > ev_pp.batter_pressure_score


def test_t20_chase_wides_noballs_and_prev_over_tracking() -> None:
    # Over 0: 1 wide (1 run), 1 noball (5 runs), 6 legal balls (6 runs) => over 0 total = 12 runs, 6 legal balls
    deliveries = [
        {"id": "w1", "over_number": 0, "ball_sequence": 1, "total_runs": 1, "is_legal_ball": False, "is_wicket": False},
        {"id": "nb1", "over_number": 0, "ball_sequence": 2, "total_runs": 5, "is_legal_ball": False, "is_wicket": False},
    ] + [
        {"id": f"l{i}", "over_number": 0, "ball_sequence": i + 3, "total_runs": 1, "is_legal_ball": True, "is_wicket": i == 5}
        for i in range(6)
    ] + [
        {"id": "ov1_b1", "over_number": 1, "ball_sequence": 1, "total_runs": 4, "is_legal_ball": True, "is_wicket": False}
    ]

    states = reconstruct_innings_states(deliveries, format_code="T20", innings_number=2, target_runs=160)
    # Delivery 1 (after wide): score=1, balls_bowled still 0 (wide is illegal!)
    assert states[1].current_score == 1
    assert states[1].balls_bowled == 0
    assert states[1].balls_remaining == 120
    # Delivery 2 (after noball): score=6, balls_bowled still 0
    assert states[2].current_score == 6
    assert states[2].balls_bowled == 0
    # Over 1 Ball 1: pre-delivery score=12, wickets=1, balls_bowled=6, prev_over_runs=12, prev_over_wickets=1
    last = states[-1]
    assert last.current_score == 12
    assert last.wickets_lost == 1
    assert last.balls_bowled == 6
    assert last.balls_remaining == 114
    assert last.runs_required == 148
    assert last.prev_over_runs == 12
    assert last.prev_over_wickets == 1
    _assert_bounds(calculate_delivery_pressure(last))


def test_shortened_innings_revised_target_and_the_hundred() -> None:
    # Shortened 5-over T20 (30 legal balls) with revised target 55
    deliveries = [
        {"id": f"s-{i}", "over_number": i // 6, "ball_sequence": (i % 6) + 1, "total_runs": 2, "is_legal_ball": True, "is_wicket": False}
        for i in range(25)
    ]
    states = reconstruct_innings_states(
        deliveries, format_code="T20", innings_number=2, target_runs=55, scheduled_legal_balls=30
    )
    assert states[0].scheduled_balls == 30
    assert states[0].innings_phase == "POWERPLAY"
    assert states[10].innings_phase == "MIDDLE"
    assert states[24].innings_phase == "DEATH"
    assert states[24].balls_remaining == 6

    # The Hundred: 100 legal balls, 5 balls per over/set (not 6!)
    hundred_deliveries = [
        {"id": f"h-{i}", "over_number": i // 5, "ball_sequence": (i % 5) + 1, "total_runs": 1, "is_legal_ball": True, "is_wicket": False}
        for i in range(80)
    ]
    h_states = reconstruct_innings_states(hundred_deliveries, format_code="HUNDRED", innings_number=1)
    assert h_states[0].scheduled_balls == 100
    assert h_states[24].innings_phase == "POWERPLAY"
    assert h_states[25].innings_phase == "MIDDLE"
    assert h_states[75].innings_phase == "DEATH"
    # CRR in The Hundred uses 5-ball set rate: 25 runs in 25 balls = 5.0 per 5-ball set
    assert h_states[25].current_run_rate == 5.0


def test_all_out_zero_balls_remaining_and_invalid_states() -> None:
    # Zero balls remaining & all-out edge cases must never raise ZeroDivisionError
    deliveries = [
        {"id": f"e-{i}", "over_number": i // 6, "ball_sequence": (i % 6) + 1, "total_runs": 1, "is_legal_ball": True, "is_wicket": i < 10}
        for i in range(122)
    ]
    states = reconstruct_innings_states(deliveries, format_code="T20", innings_number=2, target_runs=200)
    assert states[10].wickets_remaining == 0
    assert states[10].match_state_label == "ALL_OUT"
    assert states[120].balls_remaining == 0
    assert states[120].match_state_label == "ALL_OUT"
    for st in (states[10], states[120], states[121]):
        _assert_bounds(calculate_delivery_pressure(st))

    # Missing delivery fields handled gracefully
    sparse = reconstruct_innings_states([{"id": "x"}], format_code="T20", innings_number=1)
    assert len(sparse) == 1
    _assert_bounds(calculate_delivery_pressure(sparse[0]))

    # Invalid innings number rejected cleanly
    with pytest.raises(ValueError):
        reconstruct_innings_states(deliveries[:1], format_code="T20", innings_number=5)


def test_non_monotonic_bowler_pressure_on_extreme_rrr() -> None:
    # Tight attainable chase: needing 24 off 12 balls (RRR=12) with 7 wickets in hand -> high bowler pressure
    tight_state = reconstruct_innings_states(
        [
            {"id": f"t-{i}", "over_number": i // 6, "ball_sequence": (i % 6) + 1, "total_runs": 1 if i < 108 else 2, "is_legal_ball": True, "is_wicket": i in {10, 30, 50}}
            for i in range(109)
        ],
        format_code="T20",
        innings_number=2,
        target_runs=132,
    )[-1]

    # Impossible chase: needing 120 off 12 balls (RRR=60 -> capped) with 1 wicket in hand -> easy for bowler!
    hopeless_state = reconstruct_innings_states(
        [
            {"id": f"hp-{i}", "over_number": i // 6, "ball_sequence": (i % 6) + 1, "total_runs": 1 if i < 108 else 0, "is_legal_ball": True, "is_wicket": i < 9}
            for i in range(109)
        ],
        format_code="T20",
        innings_number=2,
        target_runs=228,
    )[-1]

    ev_tight = calculate_delivery_pressure(tight_state)
    ev_hopeless = calculate_delivery_pressure(hopeless_state)
    _assert_bounds(ev_tight)
    _assert_bounds(ev_hopeless)
    assert ev_tight.bowler_pressure_score > ev_hopeless.bowler_pressure_score
    assert ev_tight.wps_components["S"] > ev_hopeless.wps_components["S"]


def test_manual_pressure_formula_bounds_and_weights() -> None:
    cfg = PressureSettings()
    assert abs(sum(cfg.effective_bps_weights().values()) - 1.0) < 1e-9
    assert abs(sum(cfg.effective_wps_weights().values()) - 1.0) < 1e-9
    assert cfg.classify_tier(0.0) == "LOW"
    assert cfg.classify_tier(29.9) == "LOW"
    assert cfg.classify_tier(30.0) == "MODERATE"
    assert cfg.classify_tier(50.0) == "HIGH"
    assert cfg.classify_tier(70.0) == "CRITICAL"


def test_phase4_tables_and_migration_registered() -> None:
    assert {"pressure_configs", "delivery_match_states"}.issubset(set(Base.metadata.tables.keys()))
    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE delivery_match_states" in result.stdout
    assert "CREATE TABLE pressure_configs" in result.stdout


@pytest.mark.asyncio
async def test_phase4_openapi_endpoints_registered(async_client) -> None:
    res = await async_client.get("/openapi.json")
    assert res.status_code == 200
    paths = set(res.json()["paths"].keys())
    assert {
        "/api/v1/analytics/pressure/config",
        "/api/v1/analytics/compute-pressure",
        "/api/v1/analytics/matches/{match_id}/states",
        "/api/v1/analytics/players",
        "/api/v1/analytics/players/{player_id}",
    }.issubset(paths)
