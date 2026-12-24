"""Separate, versioned, and calibrated Batter Pressure (BPS) & Bowler Pressure (WPS) engines.

Design & Collinearity Notes (Phase 4 Sections 4-6):
- BPS and WPS share the initial hypothesis structure:
    BPS = 100 * (0.30*R + 0.25*W + 0.20*U + 0.15*I + 0.10*M)
    WPS = 100 * (0.30*S + 0.20*W + 0.20*U + 0.20*I + 0.10*T)
- Anti-double-counting formulation:
    * `I` captures structural innings phase risk (`POWERPLAY`, `MIDDLE`, `DEATH`).
    * `U` avoids duplicating raw `balls_bowled / scheduled_balls`; instead, in chases `U`
      measures *runs-per-ball scarcity gated by match-alive leverage* (so dead rubbers with
      win_prob < 2% do not artificially peak), and in 1st innings `U` measures acceleration
      necessity given remaining balls and wickets in hand.
    * `R` in chases measures RRR pressure relative to format par RPO; in 1st innings, `R`
      uses the deficit against expected par score for the current balls bowled.
    * For `WPS`, `S` (opposition scoring threat) is non-monotonic with RRR: a very high RRR
      with low batting win probability makes the bowler's task *easier*, whereas an
      attainable RRR with wickets in hand maximizes bowling threat.
"""

import math
from dataclasses import dataclass
from typing import Any

from app.services.cricket_formats import FORMAT_BALLS_PER_OVER
from app.services.match_state_engine import DEFAULT_PAR_RPO, PreDeliveryState


def _clamp01(val: float) -> float:
    return max(0.0, min(1.0, float(val)))


def _sigmoid(x: float) -> float:
    # Clamp exponent argument to avoid overflow on extreme inputs
    x_c = max(-30.0, min(30.0, x))
    return 1.0 / (1.0 + math.exp(-x_c))


@dataclass(frozen=True)
class PressureSettings:
    version: str = "4.0.0"
    bps_weights: dict[str, float] | None = None
    wps_weights: dict[str, float] | None = None
    tier_thresholds: dict[str, tuple[float, float]] | None = None

    def effective_bps_weights(self) -> dict[str, float]:
        return self.bps_weights or {"R": 0.30, "W": 0.25, "U": 0.20, "I": 0.15, "M": 0.10}

    def effective_wps_weights(self) -> dict[str, float]:
        return self.wps_weights or {"S": 0.30, "W": 0.20, "U": 0.20, "I": 0.20, "T": 0.10}

    def classify_tier(self, score: float) -> str:
        s = max(0.0, min(100.0, score))
        thresholds = self.tier_thresholds or {
            "LOW": (0.0, 29.999),
            "MODERATE": (30.0, 49.999),
            "HIGH": (50.0, 69.999),
            "CRITICAL": (70.0, 100.0),
        }
        if s < thresholds["MODERATE"][0]:
            return "LOW"
        if s < thresholds["HIGH"][0]:
            return "MODERATE"
        if s < thresholds["CRITICAL"][0]:
            return "HIGH"
        return "CRITICAL"


@dataclass(frozen=True)
class PressureEvaluation:
    batter_pressure_score: float
    bowler_pressure_score: float
    batter_pressure_tier: str
    bowler_pressure_tier: str
    bps_components: dict[str, float]
    wps_components: dict[str, float]
    win_probability_batting: float
    expected_runs: float
    expected_wicket_prob: float


def estimate_batting_win_probability(state: PreDeliveryState) -> float:
    """Calibrated logistic win-probability estimate (used for bowling threat & leverage)."""
    fmt = state.format_code
    par_rpo = DEFAULT_PAR_RPO.get(fmt, 7.5)
    bpo = FORMAT_BALLS_PER_OVER.get(fmt, 6)

    if state.target_runs is not None and state.target_runs > 0:
        if state.runs_required == 0:
            return 1.0
        if state.wickets_remaining == 0:
            return 0.0
        if state.balls_remaining is not None and state.balls_remaining == 0:
            return 0.0
        if state.required_run_rate is None:
            # Multi-day chase: driven primarily by wickets in hand and runs remaining
            z = (state.wickets_remaining - 4.0) * 0.45 - (state.runs_required or 0) / 140.0
            return round(_clamp01(_sigmoid(z)), 4)

        # Limited-overs chase logistic curve: compares RRR vs par RPO adjusted by wickets in hand
        wickets_bonus = (state.wickets_remaining - 5.0) * 0.38
        rrr_gap = (par_rpo * 1.08) - state.required_run_rate
        z = 0.55 * rrr_gap + wickets_bonus
        return round(_clamp01(_sigmoid(z)), 4)

    # First innings: win probability shifts smoothly from 0.50 with par surplus and wickets in hand
    par_now = state.expected_par_score or 0.0
    surplus = state.current_score - par_now
    scale = max(12.0, (state.scheduled_balls or 120) * 0.14)
    wickets_term = (state.wickets_remaining - 6.5) * 0.18
    z = (surplus / scale) + wickets_term
    return round(_clamp01(_sigmoid(z)), 4)


def _phase_scores(phase: str) -> tuple[float, float]:
    """Return (batter_phase_I, bowler_phase_I) strictly in [0, 1]."""
    batter_map = {
        "POWERPLAY": 0.35,
        "EARLY": 0.45,
        "MIDDLE": 0.50,
        "OLD_BALL": 0.65,
        "DEATH": 0.85,
    }
    bowler_map = {
        "POWERPLAY": 0.65,
        "EARLY": 0.55,
        "MIDDLE": 0.40,
        "OLD_BALL": 0.60,
        "DEATH": 0.90,
    }
    return batter_map.get(phase, 0.50), bowler_map.get(phase, 0.50)


def _baseline_expected_outcomes(state: PreDeliveryState) -> tuple[float, float]:
    """Compute contextual non-ML baseline (expected_runs, expected_wicket_prob) per ball.

    Provides an auditable Phase 4 benchmark before ML models are trained in later phases.
    """
    par_rpo = DEFAULT_PAR_RPO.get(state.format_code, 7.5)
    bpo = FORMAT_BALLS_PER_OVER.get(state.format_code, 6)
    base_rpb = par_rpo / bpo

    phase_mult = {
        "POWERPLAY": 1.05,
        "EARLY": 0.90,
        "MIDDLE": 0.92,
        "OLD_BALL": 0.95,
        "DEATH": 1.28,
    }.get(state.innings_phase, 1.0)

    wicket_damp = 0.72 + 0.03 * state.wickets_remaining  # fewer batters left -> slightly lower scoring expectation
    exp_runs = round(max(0.15, base_rpb * phase_mult * wicket_damp), 4)

    base_wkt = {
        "T10": 0.065,
        "T20": 0.052,
        "HUNDRED": 0.054,
        "ODI": 0.033,
        "LIST_A": 0.034,
        "TEST": 0.022,
        "FC": 0.022,
    }.get(state.format_code, 0.048)
    death_wkt_mult = 1.45 if state.innings_phase == "DEATH" else (1.10 if state.innings_phase == "POWERPLAY" else 0.90)
    exp_wkt = round(min(0.35, base_wkt * death_wkt_mult), 4)
    return exp_runs, exp_wkt


def calculate_delivery_pressure(
    state: PreDeliveryState, config: PressureSettings | None = None
) -> PressureEvaluation:
    """Compute separate, bounded Batter Pressure Score (BPS) and Bowler Pressure Score (WPS)."""
    cfg = config or PressureSettings()
    bps_w = cfg.effective_bps_weights()
    wps_w = cfg.effective_wps_weights()

    par_rpo = DEFAULT_PAR_RPO.get(state.format_code, 7.5)
    bpo = FORMAT_BALLS_PER_OVER.get(state.format_code, 6)
    win_prob_bat = estimate_batting_win_probability(state)

    # Leverage dampener: near-zero in decided chases (win_prob < 2% or > 98%) to prevent dead-rubber inflation
    if state.target_runs is not None and state.target_runs > 0:
        leverage = _clamp01(4.0 * win_prob_bat * (1.0 - win_prob_bat))
        # Keep moderate floor during active chase unless literally won or hopeless
        effective_leverage = max(0.20, leverage) if (0.02 < win_prob_bat < 0.98) else 0.05
    else:
        effective_leverage = 1.0

    # --- Common Wicket Pressure / Resources ---
    # Batting wicket pressure increases nonlinearly as wickets fall
    w_batter = _clamp01((state.wickets_lost / 10.0) ** 1.35 + (0.12 if state.wickets_lost >= 6 else 0.0))
    # Bowling wicket resource pressure: more wickets in opposition hand = harder to contain
    w_bowler = _clamp01(state.wickets_remaining / 10.0)

    i_batter, i_bowler = _phase_scores(state.innings_phase)

    # --- BPS Components (R, W, U, I, M) ---
    if state.target_runs is not None and state.target_runs > 0:
        # Chase mode
        if state.runs_required == 0 or state.wickets_remaining == 0:
            r_batter = 0.0 if state.runs_required == 0 else 1.0
            u_batter = 0.0 if state.runs_required == 0 else 1.0
        elif state.required_run_rate is None:
            r_batter = _clamp01((state.runs_required or 0) / 300.0)
            u_batter = _clamp01((state.wickets_lost / 10.0) * 0.7)
        else:
            # Smooth curve centered around par_rpo * 1.15
            r_batter = _clamp01(_sigmoid((state.required_run_rate - par_rpo * 1.05) / (par_rpo * 0.35)))
            # Chase urgency: ratio of required scoring to remaining balls, modulated by match-alive leverage
            rem_b = max(1, state.balls_remaining or 1)
            req_rpb = (state.runs_required or 0) / rem_b
            par_rpb = par_rpo / bpo
            raw_urgency = _clamp01((req_rpb / max(0.5, par_rpb * 2.1)))
            u_batter = _clamp01(raw_urgency * (0.45 + 0.55 * effective_leverage))
    else:
        # First innings / building mode: par-deficit pressure instead of chase RRR
        par_now = state.expected_par_score or 0.0
        deficit = par_now - state.current_score
        scale = max(12.0, (state.scheduled_balls or 120) * 0.14)
        r_batter = _clamp01(_sigmoid(deficit / scale))

        if state.scheduled_balls and state.balls_remaining is not None:
            progress = 1.0 - (state.balls_remaining / max(1, state.scheduled_balls))
            # Late-innings acceleration need when setting a competitive score
            u_batter = _clamp01(progress * (0.5 + 0.5 * r_batter))
        else:
            u_batter = _clamp01(0.25 + 0.35 * r_batter)

    # M: Recent squeeze / collapse context
    m_batter = 0.0
    if state.prev_over_wickets >= 1:
        m_batter += 0.40 * min(2, state.prev_over_wickets) / 1.5
    if state.balls_bowled >= bpo and state.prev_over_runs < max(4, round(par_rpo * 0.6)):
        m_batter += 0.25
    if state.innings_phase in {"POWERPLAY", "EARLY"} and state.wickets_lost >= 3:
        m_batter += 0.35
    m_batter = _clamp01(m_batter)

    bps_components = {
        "R": round(r_batter, 4),
        "W": round(w_batter, 4),
        "U": round(u_batter, 4),
        "I": round(i_batter, 4),
        "M": round(m_batter, 4),
    }
    bps_raw = 100.0 * sum(bps_w[k] * bps_components[k] for k in ("R", "W", "U", "I", "M"))
    bps_score = round(max(0.0, min(100.0, bps_raw)), 2)

    # --- WPS Components (S, W, U, I, T) ---
    if state.target_runs is not None and state.target_runs > 0:
        if state.runs_required == 0 or state.wickets_remaining == 0:
            s_bowler = 0.0 if state.wickets_remaining == 0 else 1.0
            u_bowler = 0.0
        elif state.required_run_rate is None:
            s_bowler = _clamp01(win_prob_bat)
            u_bowler = _clamp01(1.0 - (state.runs_required or 0) / max(1, state.target_runs))
        else:
            # Non-monotonic scoring threat: peaks when RRR is attainable & batting win probability is high/contested;
            # drops sharply when RRR is absurdly high (> 2x par) and batting team is nearly out of the game.
            attainability = _clamp01(_sigmoid((par_rpo * 1.65 - state.required_run_rate) / (par_rpo * 0.35)))
            s_bowler = _clamp01(0.55 * win_prob_bat + 0.45 * attainability)
            # Bowling defense urgency increases when target is getting close & balls remain
            closeness = 1.0 - ((state.runs_required or 0) / max(1, state.target_runs))
            u_bowler = _clamp01(0.60 * closeness + 0.40 * effective_leverage)
    else:
        # First innings bowling threat: opposition scoring faster than par
        crr_ratio = state.current_run_rate / max(1.0, par_rpo)
        s_bowler = _clamp01(_sigmoid((crr_ratio - 1.0) * 2.2))
        if state.scheduled_balls and state.balls_remaining is not None:
            progress = 1.0 - (state.balls_remaining / max(1, state.scheduled_balls))
            u_bowler = _clamp01(progress * (0.4 + 0.6 * w_bowler))
        else:
            u_bowler = _clamp01(0.30 + 0.35 * s_bowler)

    # T: Recent scoring threat from previous over minus wicket relief
    high_over_ref = max(10.0, par_rpo * 2.0)
    t_bowler = _clamp01((state.prev_over_runs / high_over_ref) - (0.25 * state.prev_over_wickets))

    wps_components = {
        "S": round(s_bowler, 4),
        "W": round(w_bowler, 4),
        "U": round(u_bowler, 4),
        "I": round(i_bowler, 4),
        "T": round(t_bowler, 4),
    }
    wps_raw = 100.0 * sum(wps_w[k] * wps_components[k] for k in ("S", "W", "U", "I", "T"))
    wps_score = round(max(0.0, min(100.0, wps_raw)), 2)

    exp_runs, exp_wkt = _baseline_expected_outcomes(state)

    return PressureEvaluation(
        batter_pressure_score=bps_score,
        bowler_pressure_score=wps_score,
        batter_pressure_tier=cfg.classify_tier(bps_score),
        bowler_pressure_tier=cfg.classify_tier(wps_score),
        bps_components=bps_components,
        wps_components=wps_components,
        win_probability_batting=win_prob_bat,
        expected_runs=exp_runs,
        expected_wicket_prob=exp_wkt,
    )
