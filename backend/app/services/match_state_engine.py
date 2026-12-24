"""Pre-delivery cricket match-state reconstruction across all supported formats."""

from dataclasses import dataclass
from typing import Any

from app.services.cricket_formats import FORMAT_BALLS_PER_OVER, normalize_format_code

DEFAULT_SCHEDULED_BALLS: dict[str, int | None] = {
    "T10": 60,
    "T20": 120,
    "HUNDRED": 100,
    "ODI": 300,
    "LIST_A": 300,
    "TEST": None,
    "FC": None,
    "OTHER": 120,
}

# Format baseline run rates (runs per 6-ball equivalent over) used for par trajectory in 1st innings
DEFAULT_PAR_RPO: dict[str, float] = {
    "T10": 10.5,
    "T20": 8.25,
    "HUNDRED": 8.40,
    "ODI": 5.60,
    "LIST_A": 5.40,
    "TEST": 3.25,
    "FC": 3.20,
    "OTHER": 7.50,
}


@dataclass(frozen=True)
class PreDeliveryState:
    """Immutable state strictly BEFORE a delivery is bowled."""

    delivery_id: Any
    innings_number: int
    format_code: str
    over_number: int
    ball_sequence: int
    current_score: int
    wickets_lost: int
    balls_bowled: int
    balls_remaining: int | None
    wickets_remaining: int
    scheduled_balls: int | None
    target_runs: int | None
    runs_required: int | None
    current_run_rate: float
    required_run_rate: float | None
    expected_par_score: float | None
    innings_phase: str
    prev_over_runs: int
    prev_over_wickets: int
    match_state_label: str


def determine_scheduled_balls(
    format_code: str, match_scheduled_balls: int | None = None
) -> int | None:
    """Return applicable legal-ball limit, honoring shortened matches when specified."""
    fmt = normalize_format_code(format_code)
    if match_scheduled_balls is not None and match_scheduled_balls > 0:
        return int(match_scheduled_balls)
    return DEFAULT_SCHEDULED_BALLS.get(fmt)


def determine_innings_phase(
    format_code: str, balls_bowled: int, scheduled_balls: int | None
) -> str:
    """Determine format-appropriate phase before the delivery is bowled."""
    fmt = normalize_format_code(format_code)
    if fmt in {"TEST", "FC"} or scheduled_balls is None or scheduled_balls <= 0:
        # Multi-day phase by ball count (0-90 new ball, 91-360 middle, 361-480 old ball, 480+ marathon)
        if balls_bowled < 90:
            return "EARLY"
        if balls_bowled < 480:
            return "MIDDLE"
        return "OLD_BALL"

    if fmt == "HUNDRED":
        # The Hundred: 100 legal balls (25 PP / 50 Middle / 25 Death), scaled proportionally if shortened
        pp_end = max(1, round(scheduled_balls * 0.25))
        mid_end = max(pp_end + 1, round(scheduled_balls * 0.75))
    elif fmt in {"ODI", "LIST_A"}:
        # ODI: Overs 1-10 (20% PP), 11-40 (60% Middle), 41-50 (20% Death)
        pp_end = max(1, round(scheduled_balls * 0.20))
        mid_end = max(pp_end + 1, round(scheduled_balls * 0.80))
    else:
        # T20 / T10: Overs 1-6 (30% PP), 7-15 (45% Middle), 16-20 (25% Death)
        pp_end = max(1, round(scheduled_balls * 0.30))
        mid_end = max(pp_end + 1, round(scheduled_balls * 0.75))

    if balls_bowled < pp_end:
        return "POWERPLAY"
    if balls_bowled < mid_end:
        return "MIDDLE"
    return "DEATH"


def reconstruct_innings_states(
    deliveries: list[dict[str, Any]],
    format_code: str,
    innings_number: int = 1,
    target_runs: int | None = None,
    scheduled_legal_balls: int | None = None,
    venue_par_rpo: float | None = None,
) -> list[PreDeliveryState]:
    """Reconstruct strict pre-delivery match states for an ordered list of deliveries.

    Each item in `deliveries` should provide:
      id, over_number, ball_sequence, total_runs, is_legal_ball, is_wicket
    (missing optional fields default safely rather than failing on incomplete data).
    """
    if innings_number < 1 or innings_number > 4:
        raise ValueError(f"Invalid innings_number '{innings_number}'; must be 1..4.")

    fmt = normalize_format_code(format_code)
    bpo = FORMAT_BALLS_PER_OVER.get(fmt, 6)
    sched_balls = determine_scheduled_balls(fmt, scheduled_legal_balls)
    par_rpo = venue_par_rpo if (venue_par_rpo and venue_par_rpo > 0) else DEFAULT_PAR_RPO.get(fmt, 7.5)

    # Sort deterministically by (over_number, ball_sequence) to guarantee chronological order.
    ordered = sorted(
        deliveries,
        key=lambda d: (
            int(d.get("over_number") if d.get("over_number") is not None else 0),
            int(d.get("ball_sequence") if d.get("ball_sequence") is not None else 0),
        ),
    )

    states: list[PreDeliveryState] = []
    score = 0
    wickets = 0
    legal_balls_bowled = 0

    # Track per-over totals so `prev_over_runs` and `prev_over_wickets` reflect over (k - 1).
    over_totals: dict[int, tuple[int, int]] = {}

    for d in ordered:
        over_num = max(0, int(d.get("over_number") if d.get("over_number") is not None else 0))
        ball_seq = max(1, int(d.get("ball_sequence") if d.get("ball_sequence") is not None else 1))
        total_runs = max(0, int(d.get("total_runs") if d.get("total_runs") is not None else 0))
        is_legal = bool(d.get("is_legal_ball", True))
        is_wicket = bool(d.get("is_wicket", False))

        # Clamp wickets_lost to [0, 10] and compute remaining resources cleanly
        wickets_clamped = min(10, max(0, wickets))
        wickets_rem = max(0, 10 - wickets_clamped)

        if sched_balls is not None:
            balls_rem: int | None = max(0, sched_balls - legal_balls_bowled)
        else:
            balls_rem = None

        # Current Run Rate normalized to 6-ball over rate (or bpo-aware when Hundred vs 6-ball)
        if legal_balls_bowled > 0:
            crr = round((score * bpo) / legal_balls_bowled, 4)
        else:
            crr = 0.0

        # Chase metrics vs 1st-innings par trajectory
        runs_req: int | None = None
        rrr: float | None = None
        exp_par: float | None = None

        if target_runs is not None and target_runs > 0:
            runs_req = max(0, int(target_runs) - score)
            if runs_req == 0:
                rrr = 0.0
            elif balls_rem is None:
                rrr = None  # Test/FC chase without fixed ball cap
            elif balls_rem == 0:
                # Zero balls left while runs still needed -> avoid ZeroDivisionError; cap at finite upper bound
                rrr = float(min(36.0, runs_req * bpo))
            else:
                rrr = round((runs_req * bpo) / balls_rem, 4)
        else:
            # First innings (or non-chase): expected par score at current legal_balls_bowled
            if legal_balls_bowled > 0:
                exp_par = round((par_rpo / bpo) * legal_balls_bowled, 2)
            else:
                exp_par = 0.0

        phase = determine_innings_phase(fmt, legal_balls_bowled, sched_balls)

        # Previous over runs & wickets (strictly completed over `over_num - 1`)
        prev_runs, prev_wkts = over_totals.get(over_num - 1, (0, 0))

        # Categorical state label
        if wickets_rem == 0:
            state_label = "ALL_OUT"
        elif target_runs is not None and runs_req == 0:
            state_label = "CHASE_WON"
        elif balls_rem is not None and balls_rem == 0:
            state_label = "BALLS_EXHAUSTED"
        elif target_runs is not None and rrr is not None:
            if rrr <= par_rpo * 0.85:
                state_label = "CHASE_AHEAD"
            elif rrr <= par_rpo * 1.25:
                state_label = "CHASE_BALANCED"
            else:
                state_label = "CHASE_BEHIND"
        else:
            state_label = "FIRST_INNINGS" if innings_number == 1 else "MULTI_INNINGS_BUILD"

        states.append(
            PreDeliveryState(
                delivery_id=d.get("id"),
                innings_number=innings_number,
                format_code=fmt,
                over_number=over_num,
                ball_sequence=ball_seq,
                current_score=score,
                wickets_lost=wickets_clamped,
                balls_bowled=legal_balls_bowled,
                balls_remaining=balls_rem,
                wickets_remaining=wickets_rem,
                scheduled_balls=sched_balls,
                target_runs=int(target_runs) if target_runs is not None else None,
                runs_required=runs_req,
                current_run_rate=crr,
                required_run_rate=rrr,
                expected_par_score=exp_par,
                innings_phase=phase,
                prev_over_runs=prev_runs,
                prev_over_wickets=prev_wkts,
                match_state_label=state_label,
            )
        )

        # Advance state AFTER recording pre-delivery snapshot
        score += total_runs
        if is_wicket:
            wickets += 1
        if is_legal:
            legal_balls_bowled += 1
        prev_o_r, prev_o_w = over_totals.get(over_num, (0, 0))
        over_totals[over_num] = (prev_o_r + total_runs, prev_o_w + (1 if is_wicket else 0))

    return states
