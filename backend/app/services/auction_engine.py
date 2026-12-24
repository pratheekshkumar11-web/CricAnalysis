"""Transparent, auditable Franchise Suitability, Valuation & Bid Strategy Engines (Phase 7).

Core invariants:
1. NEVER collapse Player Quality, Franchise Suitability, and Estimated Market Value
   into a single unexplained score.
2. NEVER present an estimated valuation as an official market price — explicit speculative
   disclaimer, assumptions, and uncertainty level are mandatory.
3. NEVER enable automated bidding (`auto_bid_enabled` is always False; human approval required).
4. Handle missing historical prices, missing base prices, overseas restrictions, and low
   evidence confidence honestly without fabricating data.
"""

from typing import Any

VALUATION_DISCLAIMER = (
    "Estimated auction value range is an analytical decision-support estimate based on "
    "available evidence, base price, role scarcity, and optional historical comps. "
    "It is NOT an official market price or guarantee of bidding outcome."
)


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(val)))


def compute_player_quality_score(
    batting_overall: dict[str, Any],
    bowling_overall: dict[str, Any],
    eb_quality_batting: float | None,
    eb_quality_bowling: float | None,
) -> tuple[float, str]:
    """Compute standalone individual Player Quality Score (0-100), separate from franchise fit."""
    eb_vals = [v for v in (eb_quality_batting, eb_quality_bowling) if v is not None]
    if eb_vals:
        return round(_clamp(max(eb_vals)), 2), "EMPIRICAL_BAYES_ADJUSTED"

    # Provisional transparent fallback when Phase 5 reliability hasn't been computed yet
    bat_balls = int(batting_overall.get("balls_faced", 0))
    bowl_balls = int(bowling_overall.get("legal_balls", 0))
    bat_score = 0.0
    bowl_score = 0.0
    if bat_balls > 0:
        sr = float(batting_overall.get("strike_rate", 0.0))
        rae = float(batting_overall.get("runs_above_expected", 0.0)) / max(1, bat_balls)
        bat_score = _clamp(50.0 + (sr - 125.0) * 0.35 + rae * 25.0)
    if bowl_balls > 0:
        econ = float(bowling_overall.get("economy_rate", 8.5))
        saved = float(bowling_overall.get("runs_saved_vs_expected", 0.0)) / max(1, bowl_balls)
        bowl_score = _clamp(50.0 + (8.25 - econ) * 6.0 + saved * 25.0)

    if bat_balls == 0 and bowl_balls == 0:
        return 40.0, "INSUFFICIENT_HISTORY_PRIOR"
    return round(max(bat_score, bowl_score), 2), "PROVISIONAL_NO_EB"


def _role_skill_score(
    target_role: str | None,
    batting_by_phase: dict[str, Any],
    bowling_by_phase: dict[str, Any],
    batting_overall: dict[str, Any],
    bowling_overall: dict[str, Any],
) -> tuple[float, str]:
    role = (target_role or "").lower()
    if any(k in role for k in ("finisher", "middle")):
        d = batting_by_phase.get("DEATH") or {}
        if int(d.get("balls_faced", 0)) >= 6:
            sr = float(d["strike_rate"])
            return round(_clamp(40.0 + (sr - 120.0) * 0.8), 2), f"Death batting SR {sr:.1f}"
        return 50.0, "Insufficient death-over batting sample"
    if any(k in role for k in ("open", "top")):
        pp = batting_by_phase.get("POWERPLAY") or {}
        if int(pp.get("balls_faced", 0)) >= 6:
            sr = float(pp["strike_rate"])
            return round(_clamp(40.0 + (sr - 115.0) * 0.8), 2), f"Powerplay batting SR {sr:.1f}"
        return 50.0, "Insufficient powerplay batting sample"
    if any(k in role for k in ("death", "pace", "fast", "seam")):
        db = bowling_by_phase.get("DEATH") or bowling_overall
        if int(db.get("legal_balls", 0)) >= 6:
            econ = float(db["economy_rate"])
            return round(_clamp(55.0 + (9.5 - econ) * 8.0), 2), f"Bowling econ {econ:.2f}"
        return 50.0, "Insufficient bowling sample"
    if "spin" in role:
        mb = bowling_by_phase.get("MIDDLE") or bowling_overall
        if int(mb.get("legal_balls", 0)) >= 6:
            econ = float(mb["economy_rate"])
            return round(_clamp(55.0 + (8.0 - econ) * 10.0), 2), f"Middle/overall econ {econ:.2f}"
        return 50.0, "Insufficient spin bowling sample"
    if "all" in role:
        has_bat = int(batting_overall.get("balls_faced", 0)) >= 6
        has_bowl = int(bowling_overall.get("legal_balls", 0)) >= 6
        if has_bat and has_bowl:
            return 78.0, "Dual-discipline batting & bowling contribution"
        return 50.0, "Single-discipline evidence only"
    return 55.0, "General role baseline (no specialized phase filter)"


def compute_franchise_suitability(
    quality_score: float,
    batting_overall: dict[str, Any],
    bowling_overall: dict[str, Any],
    batting_by_phase: dict[str, Any],
    bowling_by_phase: dict[str, Any],
    batting_by_comp: dict[str, Any],
    batting_by_format: dict[str, Any],
    pressure_dashboard: dict[str, Any],
    reliability_score: float | None,
    evidence_confidence: float | None,
    recent_form: dict[str, Any],
    target_role: str | None,
    is_overseas: bool,
    availability_status: str,
    in_official_pool: bool,
    franchise_cfg: dict[str, Any] | None,
) -> dict[str, Any]:
    """Calculate transparent Franchise Suitability Score (0-100) separate from Quality."""
    cfg = franchise_cfg or {}
    req_roles: dict[str, int] = cfg.get("required_roles") or {}
    priority_positions: list[str] = [str(p).lower() for p in (cfg.get("priority_positions") or [])]
    max_overseas = int(cfg.get("max_overseas", 8))
    cur_overseas = int(cfg.get("current_overseas_count", 0))
    overseas_slots_left = max(0, max_overseas - cur_overseas)

    # 1. Pressure performance (16%)
    b_press = pressure_dashboard.get("batter") or {}
    w_press = pressure_dashboard.get("bowler") or {}
    p_score = 50.0
    if int(b_press.get("high_pressure_balls", 0)) >= 6:
        p_score = max(p_score, _clamp(50.0 + float(b_press.get("pressure_runs_above_expected", 0.0)) * 2.5))
    if int(w_press.get("pressure_legal_balls", 0)) >= 6:
        p_score = max(p_score, _clamp(50.0 + float(w_press.get("pressure_runs_saved_vs_expected", 0.0)) * 2.5))

    # 2. Consistency & reliability (12%)
    cons_score = float(reliability_score) if reliability_score is not None else 45.0

    # 3. Role-specific skills (14%)
    role_skill, role_note = _role_skill_score(
        target_role, batting_by_phase, bowling_by_phase, batting_overall, bowling_overall
    )

    # 4. IPL / T20 competition suitability (10%) — explicitly distinguishes IPL vs other T20 vs non-T20
    ipl_evidence = any("ipl" in k.lower() or "indian premier league" in k.lower() for k in batting_by_comp.keys())
    t20_evidence = "T20" in batting_by_format
    if ipl_evidence:
        t20_score, t20_source = 90.0, "Direct IPL competition evidence"
    elif t20_evidence:
        t20_score, t20_source = 72.0, "T20 evidence (non-IPL competition)"
    else:
        t20_score, t20_source = 45.0, "Limited/no T20 format evidence"

    # 5. Recent form (6%)
    rec_delta = float(recent_form.get("runs_vs_expected", 0.0)) if recent_form else 0.0
    form_score = _clamp(50.0 + rec_delta * 2.0)

    # 6. Team role requirement & priority fit (10%)
    role_clean = (target_role or "").strip()
    needed_count = 0
    for rk, rv in req_roles.items():
        if role_clean and (rk.lower() in role_clean.lower() or role_clean.lower() in rk.lower()):
            needed_count = max(needed_count, int(rv))
    is_priority = any(role_clean.lower() in pp or pp in role_clean.lower() for pp in priority_positions) if role_clean else False
    if needed_count > 0 and is_priority:
        req_score = 95.0
    elif needed_count > 0:
        req_score = 80.0
    elif is_priority:
        req_score = 72.0
    else:
        req_score = 45.0

    # 7. Squad balance & overseas restriction compliance (5%)
    overseas_eligible = (not is_overseas) or (overseas_slots_left > 0)
    squad_score = 85.0 if overseas_eligible else 15.0

    # 8. Data confidence & availability evidence (5%)
    conf_val = float(evidence_confidence) if evidence_confidence is not None else 35.0
    avail_mult = 1.0 if (in_official_pool and availability_status in {"REGISTERED", "VERIFIED_AVAILABLE"}) else (0.3 if not in_official_pool else 0.1)
    avail_score = _clamp(conf_val * 0.6 + avail_mult * 40.0)

    components = {
        "player_quality": round(quality_score, 2),
        "pressure_performance": round(p_score, 2),
        "consistency_reliability": round(cons_score, 2),
        "role_specific_skill": round(role_skill, 2),
        "ipl_t20_suitability": round(t20_score, 2),
        "recent_form": round(form_score, 2),
        "team_role_requirement": round(req_score, 2),
        "squad_overseas_compliance": round(squad_score, 2),
        "confidence_and_availability": round(avail_score, 2),
    }

    weights = {
        "player_quality": 0.22,
        "pressure_performance": 0.16,
        "consistency_reliability": 0.12,
        "role_specific_skill": 0.14,
        "ipl_t20_suitability": 0.10,
        "recent_form": 0.06,
        "team_role_requirement": 0.10,
        "squad_overseas_compliance": 0.05,
        "confidence_and_availability": 0.05,
    }
    suitability = round(_clamp(sum(components[k] * weights[k] for k in weights)), 2)

    risks: list[str] = []
    if not in_official_pool:
        risks.append("Player is NOT in the Official Auction Pool for this season (Global Scouting Pool only).")
    if in_official_pool and availability_status in {"WITHDRAWN", "UNAVAILABLE"}:
        risks.append(f"Availability flagged as {availability_status}.")
    if is_overseas and not overseas_eligible:
        risks.append(f"No overseas slots remaining ({cur_overseas}/{max_overseas} used).")
    if conf_val < 35.0:
        risks.append(f"Low evidence confidence ({conf_val:.1f}/100) — small historical sample.")
    if not ipl_evidence and t20_evidence:
        risks.append("Non-IPL T20 evidence only; competition strength adjustment recommended.")
    if not t20_evidence:
        risks.append("No T20 deliveries recorded for this player.")

    return {
        "suitability_score": suitability,
        "components": components,
        "weights": weights,
        "role_note": role_note,
        "t20_evidence_source": t20_source,
        "overseas_eligible": overseas_eligible,
        "overseas_slots_remaining": overseas_slots_left,
        "risk_factors": risks,
    }


def estimate_auction_valuation(
    base_price: float | None,
    currency: str,
    quality_score: float,
    suitability_score: float,
    evidence_confidence: float | None,
    role_scarcity_count: int,
    historical_comp_prices: list[float],
    purse_remaining: float,
    players_needed_total: int,
    min_slot_reserve_price: float = 30.0,
) -> dict[str, Any]:
    """Produce a transparent, speculative Estimated Market Value Range & reserve-safe cap."""
    assumptions: list[str] = []

    if base_price is not None and base_price > 0:
        anchor = float(base_price)
        assumptions.append(f"Anchored to official registered base price: {anchor:.2f} {currency}.")
    else:
        anchor = 30.0
        assumptions.append(
            f"No official base price registered; using neutral floor anchor {anchor:.2f} {currency} (high uncertainty)."
        )

    if historical_comp_prices:
        comp_median = sorted(historical_comp_prices)[len(historical_comp_prices) // 2]
        assumptions.append(
            f"Blended with median of {len(historical_comp_prices)} historical comparable sale(s): {comp_median:.2f} {currency}."
        )
        base_est = 0.45 * anchor + 0.55 * comp_median
        has_comps = True
    else:
        base_est = anchor
        has_comps = False
        assumptions.append("No historical auction sale comps uploaded; estimate derived from base price & performance tier.")

    # Quality & suitability uplift (kept conservative)
    perf_mult = 0.85 + (quality_score / 100.0) * 1.45  # 0.85x to 2.30x
    scarcity_mult = 1.25 if role_scarcity_count <= 2 else (1.12 if role_scarcity_count <= 5 else 1.0)
    assumptions.append(
        f"Role scarcity multiplier {scarcity_mult:.2f}x ({role_scarcity_count} pool candidate(s) in role)."
    )

    midpoint = max(anchor, base_est * perf_mult * scarcity_mult)
    conf_val = float(evidence_confidence) if evidence_confidence is not None else 25.0
    spread_pct = 0.35 if (not has_comps or conf_val < 40.0) else 0.22
    uncertainty = "HIGH" if (not has_comps or base_price is None or conf_val < 40.0) else ("MODERATE" if conf_val < 70.0 else "LOW")

    low_est = round(max(anchor, midpoint * (1.0 - spread_pct)), 2)
    high_est = round(max(low_est, midpoint * (1.0 + spread_pct)), 2)
    midpoint = round(midpoint, 2)

    # Reserve-safe max bid respects remaining squad slots & opportunity cost!
    other_slots = max(0, players_needed_total - 1)
    reserve_needed = other_slots * min_slot_reserve_price
    reserve_safe_max = round(max(0.0, purse_remaining - reserve_needed), 2)
    assumptions.append(
        f"Purse reserve holds {reserve_needed:.2f} {currency} for {other_slots} other needed slot(s) at {min_slot_reserve_price:.2f} each."
    )

    # Proposed max bid: conservative blend of high estimate and franchise suitability, capped by reserve-safe purse
    fit_cap = midpoint * (0.95 + (suitability_score / 100.0) * 0.30)
    proposed_max = round(min(reserve_safe_max, max(anchor if reserve_safe_max >= anchor else reserve_safe_max, fit_cap)), 2)
    budget_impact_pct = round((proposed_max / purse_remaining) * 100.0, 2) if purse_remaining > 0 else 0.0

    return {
        "valuation_type": "ESTIMATED_RANGE_SPECULATIVE",
        "currency": currency,
        "base_price": round(base_price, 2) if base_price is not None else None,
        "low_estimate": low_est,
        "midpoint_estimate": midpoint,
        "high_estimate": high_est,
        "proposed_max_bid": proposed_max,
        "reserve_safe_max_bid": reserve_safe_max,
        "budget_impact_pct": budget_impact_pct,
        "uncertainty_level": uncertainty,
        "has_historical_comps": has_comps,
        "comparable_count": len(historical_comp_prices),
        "assumptions": assumptions,
        "disclaimer": VALUATION_DISCLAIMER,
    }


def build_bid_strategy(
    player_name: str,
    target_role: str | None,
    suitability: dict[str, Any],
    valuation: dict[str, Any],
    human_max_bid_override: float | None,
    human_approval_status: str,
    backup_candidates: list[dict[str, Any]],
    in_official_pool: bool,
    needed_in_role: int,
) -> dict[str, Any]:
    """Assemble explainable bid strategy with mandatory human approval & never auto-bid."""
    s_score = float(suitability["suitability_score"])
    eligible = bool(suitability["overseas_eligible"]) and in_official_pool
    effective_cap = (
        round(float(human_max_bid_override), 2)
        if human_max_bid_override is not None
        else float(valuation["proposed_max_bid"])
    )

    if not eligible:
        rec_priority = "PASS_RISK"
    elif s_score >= 75.0 and needed_in_role > 0:
        rec_priority = "MUST_TARGET"
    elif s_score >= 65.0:
        rec_priority = "HIGH"
    elif s_score >= 50.0:
        rec_priority = "MEDIUM"
    else:
        rec_priority = "BACKUP"

    role_importance = (
        f"Critical gap ({needed_in_role} needed)" if needed_in_role > 0 else "Depth / backup slot"
    )
    backup_label = backup_candidates[0]["canonical_name"] if backup_candidates else "next available pool option"
    stop_bid = (
        f"Do not bid: {'; '.join(suitability['risk_factors'][:1])}"
        if not eligible
        else (
            f"Stop bidding above {effective_cap:.2f} {valuation['currency']} "
            f"(reserve-safe cap {valuation['reserve_safe_max_bid']:.2f}, high est {valuation['high_estimate']:.2f}); "
            f"pivot to {backup_label}."
        )
    )
    explanation = (
        f"{player_name} ({target_role or 'General'}) scores {s_score:.1f}/100 franchise suitability "
        f"({suitability['t20_evidence_source']}; {suitability['role_note']}). "
        f"Estimated speculative range {valuation['low_estimate']:.2f}–{valuation['high_estimate']:.2f} {valuation['currency']} "
        f"(uncertainty: {valuation['uncertainty_level']}). Human approval required before any auction action."
    )

    return {
        "recommended_priority": rec_priority,
        "estimated_value_range": {
            "low": valuation["low_estimate"],
            "midpoint": valuation["midpoint_estimate"],
            "high": valuation["high_estimate"],
            "currency": valuation["currency"],
        },
        "proposed_max_bid": effective_cap,
        "uses_human_override": human_max_bid_override is not None,
        "human_approval_status": human_approval_status,
        "budget_impact_pct": valuation["budget_impact_pct"],
        "role_importance": role_importance,
        "backup_candidates": backup_candidates[:3],
        "stop_bid_condition": stop_bid,
        "explanation": explanation,
        "auto_bid_enabled": False,
    }
