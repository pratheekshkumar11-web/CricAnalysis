"""Evidence-based player strengths, weaknesses & sample-sufficiency insight engine (Phase 6).

Every emitted observation is strictly backed by observed counts and minimum sample
thresholds. Unsupported claims are never generated; small samples yield explicit
`LIMITED_EVIDENCE` disclosures instead.
"""

from typing import Any


def generate_strengths_and_weaknesses(
    batting_overall: dict[str, Any],
    batting_by_phase: dict[str, Any],
    batting_vs_bowling_type: dict[str, Any],
    batting_by_phase_bowl_type: dict[str, Any],
    bowling_overall: dict[str, Any],
    bowling_by_phase: dict[str, Any],
    pressure_dashboard: dict[str, Any],
) -> list[dict[str, Any]]:
    """Return structured, evidence-backed observations with sample counts and confidence."""
    obs: list[dict[str, Any]] = []

    def _conf(balls: int) -> str:
        if balls >= 60:
            return "HIGH"
        if balls >= 24:
            return "MODERATE"
        return "LOW"

    # ---- BATTING OBSERVATIONS ----
    bat_balls = int(batting_overall.get("balls_faced", 0))
    bat_sr = float(batting_overall.get("strike_rate", 0.0))
    if bat_balls >= 12:
        # 1. Death-over batting
        death = batting_by_phase.get("DEATH")
        if death and int(death.get("balls_faced", 0)) >= 12:
            d_balls = int(death["balls_faced"])
            d_sr = float(death["strike_rate"])
            d_inn = int(death.get("innings", 0))
            if d_sr >= 150.0 and d_sr >= bat_sr + 8.0:
                obs.append(
                    {
                        "category": "STRENGTH",
                        "discipline": "BATTING",
                        "title": "Strong death-over strike rate",
                        "detail": f"Scoring at {d_sr:.1f} SR in death overs across {d_inn} innings ({d_balls} balls), above overall {bat_sr:.1f} SR.",
                        "metric_label": f"SR {d_sr:.1f}",
                        "sample_balls": d_balls,
                        "sample_matches": int(death.get("matches", 0)),
                        "confidence": _conf(d_balls),
                    }
                )
            elif d_sr < 120.0:
                obs.append(
                    {
                        "category": "WEAKNESS",
                        "discipline": "BATTING",
                        "title": "Below-par death-over acceleration",
                        "detail": f"Death-over SR is {d_sr:.1f} across {d_inn} innings ({d_balls} balls) with {death['dot_ball_percentage']:.1f}% dots.",
                        "metric_label": f"SR {d_sr:.1f}",
                        "sample_balls": d_balls,
                        "sample_matches": int(death.get("matches", 0)),
                        "confidence": _conf(d_balls),
                    }
                )

        # 2. Powerplay batting
        pp = batting_by_phase.get("POWERPLAY")
        if pp and int(pp.get("balls_faced", 0)) >= 12:
            pp_balls = int(pp["balls_faced"])
            pp_sr = float(pp["strike_rate"])
            pp_bnd = float(pp["boundary_percentage"])
            if pp_sr >= 138.0 or pp_bnd >= 20.0:
                obs.append(
                    {
                        "category": "STRENGTH",
                        "discipline": "BATTING",
                        "title": "Productive powerplay intent",
                        "detail": f"Powerplay SR {pp_sr:.1f} with {pp_bnd:.1f}% boundaries across {pp_balls} balls.",
                        "metric_label": f"SR {pp_sr:.1f} / Bnd {pp_bnd:.1f}%",
                        "sample_balls": pp_balls,
                        "sample_matches": int(pp.get("matches", 0)),
                        "confidence": _conf(pp_balls),
                    }
                )

        # 3. Middle-over vs Spin / Pace
        mid_spin = batting_by_phase_bowl_type.get("MIDDLE_VS_SPIN")
        if mid_spin and int(mid_spin.get("balls_faced", 0)) >= 12:
            ms_balls = int(mid_spin["balls_faced"])
            ms_sr = float(mid_spin["strike_rate"])
            ms_dot = float(mid_spin["dot_ball_percentage"])
            if ms_sr < 110.0 or ms_dot >= 45.0:
                obs.append(
                    {
                        "category": "WEAKNESS",
                        "discipline": "BATTING",
                        "title": "Lower output against spin in middle overs",
                        "detail": f"Averaging {ms_sr:.1f} SR with {ms_dot:.1f}% dot balls vs spin in middle overs ({ms_balls} balls).",
                        "metric_label": f"SR {ms_sr:.1f} / Dot {ms_dot:.1f}%",
                        "sample_balls": ms_balls,
                        "sample_matches": int(mid_spin.get("matches", 0)),
                        "confidence": _conf(ms_balls),
                    }
                )
            elif ms_sr >= 135.0:
                obs.append(
                    {
                        "category": "STRENGTH",
                        "discipline": "BATTING",
                        "title": "Effective against spin in middle overs",
                        "detail": f"Scoring at {ms_sr:.1f} SR with {ms_dot:.1f}% dots vs spin in middle overs ({ms_balls} balls).",
                        "metric_label": f"SR {ms_sr:.1f}",
                        "sample_balls": ms_balls,
                        "sample_matches": int(mid_spin.get("matches", 0)),
                        "confidence": _conf(ms_balls),
                    }
                )

        # 4. Overall Pace vs Spin comparison
        vs_pace = batting_vs_bowling_type.get("PACE")
        vs_spin = batting_vs_bowling_type.get("SPIN")
        if (
            vs_pace
            and vs_spin
            and int(vs_pace.get("balls_faced", 0)) >= 12
            and int(vs_spin.get("balls_faced", 0)) >= 12
        ):
            p_sr, s_sr = float(vs_pace["strike_rate"]), float(vs_spin["strike_rate"])
            if s_sr - p_sr >= 20.0:
                obs.append(
                    {
                        "category": "STRENGTH",
                        "discipline": "BATTING",
                        "title": "Stronger strike rate vs spin than pace",
                        "detail": f"SR {s_sr:.1f} vs spin ({vs_spin['balls_faced']}b) compared to {p_sr:.1f} vs pace ({vs_pace['balls_faced']}b).",
                        "metric_label": f"+{s_sr - p_sr:.1f} SR",
                        "sample_balls": int(vs_spin["balls_faced"]),
                        "sample_matches": int(vs_spin.get("matches", 0)),
                        "confidence": _conf(min(int(vs_pace["balls_faced"]), int(vs_spin["balls_faced"]))),
                    }
                )
            elif p_sr - s_sr >= 20.0:
                obs.append(
                    {
                        "category": "STRENGTH",
                        "discipline": "BATTING",
                        "title": "Stronger strike rate vs pace than spin",
                        "detail": f"SR {p_sr:.1f} vs pace ({vs_pace['balls_faced']}b) compared to {s_sr:.1f} vs spin ({vs_spin['balls_faced']}b).",
                        "metric_label": f"+{p_sr - s_sr:.1f} SR",
                        "sample_balls": int(vs_pace["balls_faced"]),
                        "sample_matches": int(vs_pace.get("matches", 0)),
                        "confidence": _conf(min(int(vs_pace["balls_faced"]), int(vs_spin["balls_faced"]))),
                    }
                )

        # 5. High-pressure chase & collapse response
        b_press = pressure_dashboard.get("batter", {})
        chase = b_press.get("chase_performance") or {}
        chase_balls = int(chase.get("balls_faced", 0))
        hp_balls = int(b_press.get("high_pressure_balls", 0))
        if hp_balls < 15:
            obs.append(
                {
                    "category": "LIMITED_EVIDENCE",
                    "discipline": "BATTING",
                    "title": "Limited evidence under high batting pressure",
                    "detail": f"Only {hp_balls} high/critical BPS deliveries recorded so far; avoid over-interpreting pressure splits.",
                    "metric_label": f"n={hp_balls}b",
                    "sample_balls": hp_balls,
                    "sample_matches": int(b_press.get("high_pressure_innings", 0)),
                    "confidence": "LOW",
                }
            )
        elif float(b_press.get("pressure_runs_above_expected", 0.0)) >= 5.0:
            obs.append(
                {
                    "category": "STRENGTH",
                    "discipline": "BATTING",
                    "title": "Outperforms expectation under pressure",
                    "detail": f"+{b_press['pressure_runs_above_expected']:.2f} runs above baseline expectation across {hp_balls} high/critical BPS balls (SR {b_press['pressure_strike_rate']:.1f}).",
                    "metric_label": f"+{b_press['pressure_runs_above_expected']:.1f} RAE",
                    "sample_balls": hp_balls,
                    "sample_matches": int(b_press.get("high_pressure_innings", 0)),
                    "confidence": _conf(hp_balls),
                }
            )
        elif float(b_press.get("pressure_runs_above_expected", 0.0)) <= -5.0:
            obs.append(
                {
                    "category": "WEAKNESS",
                    "discipline": "BATTING",
                    "title": "Trails expectation under high batting pressure",
                    "detail": f"{b_press['pressure_runs_above_expected']:.2f} runs vs expectation across {hp_balls} high/critical BPS balls (SR {b_press['pressure_strike_rate']:.1f}).",
                    "metric_label": f"{b_press['pressure_runs_above_expected']:.1f} RAE",
                    "sample_balls": hp_balls,
                    "sample_matches": int(b_press.get("high_pressure_innings", 0)),
                    "confidence": _conf(hp_balls),
                }
            )

        if chase_balls < 15:
            obs.append(
                {
                    "category": "LIMITED_EVIDENCE",
                    "discipline": "BATTING",
                    "title": "Limited chase batting sample",
                    "detail": f"Only {chase_balls} balls recorded in 2nd-innings chases; collect more chase data before drawing conclusions.",
                    "metric_label": f"n={chase_balls}b",
                    "sample_balls": chase_balls,
                    "sample_matches": int(chase.get("matches", 0)),
                    "confidence": "LOW",
                }
            )
    elif bat_balls > 0:
        obs.append(
            {
                "category": "LIMITED_EVIDENCE",
                "discipline": "BATTING",
                "title": "Insufficient batting sample size",
                "detail": f"Only {bat_balls} balls faced recorded; no directional batting claims emitted below 12 balls.",
                "metric_label": f"n={bat_balls}b",
                "sample_balls": bat_balls,
                "sample_matches": int(batting_overall.get("matches", 0)),
                "confidence": "LOW",
            }
        )

    # ---- BOWLING OBSERVATIONS ----
    bowl_balls = int(bowling_overall.get("legal_balls", 0))
    if bowl_balls >= 12:
        econ = float(bowling_overall.get("economy_rate", 0.0))
        dot_pct = float(bowling_overall.get("dot_ball_percentage", 0.0))
        if econ <= 7.25 and dot_pct >= 35.0:
            obs.append(
                {
                    "category": "STRENGTH",
                    "discipline": "BOWLING",
                    "title": "Disciplined economy and dot-ball control",
                    "detail": f"Conceding {econ:.2f} RPO with {dot_pct:.1f}% dot balls across {bowl_balls} legal balls.",
                    "metric_label": f"Econ {econ:.2f}",
                    "sample_balls": bowl_balls,
                    "sample_matches": int(bowling_overall.get("matches", 0)),
                    "confidence": _conf(bowl_balls),
                }
            )
        elif econ >= 9.5:
            obs.append(
                {
                    "category": "WEAKNESS",
                    "discipline": "BOWLING",
                    "title": "Elevated overall economy rate",
                    "detail": f"Economy of {econ:.2f} across {bowl_balls} legal balls ({bowling_overall.get('boundaries_conceded', 0)} boundaries conceded).",
                    "metric_label": f"Econ {econ:.2f}",
                    "sample_balls": bowl_balls,
                    "sample_matches": int(bowling_overall.get("matches", 0)),
                    "confidence": _conf(bowl_balls),
                }
            )

        b_death = bowling_by_phase.get("DEATH")
        if b_death and int(b_death.get("legal_balls", 0)) >= 12:
            bd_balls = int(b_death["legal_balls"])
            bd_econ = float(b_death["economy_rate"])
            if bd_econ <= 8.5:
                obs.append(
                    {
                        "category": "STRENGTH",
                        "discipline": "BOWLING",
                        "title": "Effective death-over containment",
                        "detail": f"Death economy of {bd_econ:.2f} with {b_death['wickets']} wicket(s) across {bd_balls} legal balls.",
                        "metric_label": f"Econ {bd_econ:.2f}",
                        "sample_balls": bd_balls,
                        "sample_matches": int(b_death.get("matches", 0)),
                        "confidence": _conf(bd_balls),
                    }
                )
            elif bd_econ >= 11.0:
                obs.append(
                    {
                        "category": "WEAKNESS",
                        "discipline": "BOWLING",
                        "title": "Expensive at the death",
                        "detail": f"Death economy of {bd_econ:.2f} across {bd_balls} legal balls.",
                        "metric_label": f"Econ {bd_econ:.2f}",
                        "sample_balls": bd_balls,
                        "sample_matches": int(b_death.get("matches", 0)),
                        "confidence": _conf(bd_balls),
                    }
                )

        w_press = pressure_dashboard.get("bowler", {})
        w_hp_balls = int(w_press.get("pressure_legal_balls", 0))
        if w_hp_balls < 12:
            obs.append(
                {
                    "category": "LIMITED_EVIDENCE",
                    "discipline": "BOWLING",
                    "title": "Limited high-pressure bowling sample",
                    "detail": f"Only {w_hp_balls} high/critical WPS legal balls recorded; pressure bowling profile remains uncertain.",
                    "metric_label": f"n={w_hp_balls}b",
                    "sample_balls": w_hp_balls,
                    "sample_matches": int(bowling_overall.get("matches", 0)),
                    "confidence": "LOW",
                }
            )
    elif bowl_balls > 0:
        obs.append(
            {
                "category": "LIMITED_EVIDENCE",
                "discipline": "BOWLING",
                "title": "Insufficient bowling sample size",
                "detail": f"Only {bowl_balls} legal balls bowled; no directional bowling claims emitted below 12 legal balls.",
                "metric_label": f"n={bowl_balls}b",
                "sample_balls": bowl_balls,
                "sample_matches": int(bowling_overall.get("matches", 0)),
                "confidence": "LOW",
            }
        )

    if not obs:
        obs.append(
            {
                "category": "LIMITED_EVIDENCE",
                "discipline": "CONTEXT",
                "title": "No qualifying observations yet",
                "detail": "Ingest additional validated match records and run BPS/WPS derivation to surface evidence-backed strengths and weaknesses.",
                "metric_label": "Pending data",
                "sample_balls": bat_balls + bowl_balls,
                "sample_matches": max(
                    int(batting_overall.get("matches", 0)),
                    int(bowling_overall.get("matches", 0)),
                ),
                "confidence": "LOW",
            }
        )

    return obs
