"""Empirical Bayes Player Reliability Engine (Phase 5 Section 8).

Separates three distinct concepts (never collapsed into one opaque score or single SVM label):
  A. Performance Quality (0-100): How well the player performs relative to format baseline,
     adjusted using Empirical Bayes shrinkage:
         Adjusted = (n / (n + k)) * PlayerScore + (k / (n + k)) * BaselineScore
     where `k = sigma_within^2 / sigma_between^2` is estimated directly from match-level
     variance across the player pool rather than arbitrarily fixed.
  B. Reliability (0-100): Match-to-match consistency (lower spread/variance across matches,
     repeatability in high-pressure situations, and recent-form stability).
  C. Evidence Confidence (0-100): How much trustworthy data supports the assessment
     (sample size, matches played, high-pressure deliveries, data coverage, recency,
     and inverse CI width).
"""

import math
from typing import Any

import numpy as np
import pandas as pd

RELIABILITY_VERSION = "5.0.0"


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(val)))


def estimate_shrinkage_k(
    match_scores_df: pd.DataFrame,
    player_col: str = "player_id",
    score_col: str = "match_score",
    weight_col: str = "balls",
) -> tuple[float, str, dict[str, float | None]]:
    """Estimate Empirical Bayes shrinkage parameter `k` via method-of-moments variance ratio.

    Returns `(k, method, diagnostics)`. Falls back transparently with an explicit method
    label when there are too few multi-match players to estimate between-player variance.
    """
    if match_scores_df.empty:
        return 120.0, "INSUFFICIENT_DATA_FALLBACK", {"sigma_within_sq": None, "sigma_between_sq": None}

    # Keep players with >= 2 matches to measure within-player variance honestly
    counts = match_scores_df.groupby(player_col)[score_col].count()
    multi = match_scores_df[match_scores_df[player_col].isin(counts[counts >= 2].index)]
    if multi[player_col].nunique() < 3 or len(multi) < 8:
        return 120.0, "INSUFFICIENT_VARIANCE_FALLBACK", {"sigma_within_sq": None, "sigma_between_sq": None}

    # Ball-level within-player variance proxy scaled by avg match balls
    avg_balls = float(multi[weight_col].mean())
    within_vars = multi.groupby(player_col)[score_col].var(ddof=1).dropna()
    sigma_w_match_sq = float(within_vars.median()) if not within_vars.empty else 150.0
    sigma_w_ball_sq = max(1.0, sigma_w_match_sq * max(1.0, avg_balls))

    player_means = multi.groupby(player_col)[score_col].mean()
    total_between_var = float(player_means.var(ddof=1)) if len(player_means) >= 2 else 0.0
    # Subtract sampling noise component to isolate true between-player variance
    mean_k_matches = float(multi.groupby(player_col)[score_col].count().mean())
    sigma_b_sq = total_between_var - (sigma_w_match_sq / max(1.0, mean_k_matches))

    if not math.isfinite(sigma_b_sq) or sigma_b_sq <= 1e-3:
        # True skill variance small relative to noise -> stronger shrinkage toward baseline
        return (
            200.0,
            "LOW_BETWEEN_VARIANCE_CONSERVATIVE",
            {
                "sigma_within_sq": round(sigma_w_ball_sq, 3),
                "sigma_between_sq": round(max(0.0, sigma_b_sq), 3),
            },
        )

    k_est = float(np.clip(sigma_w_ball_sq / sigma_b_sq, 15.0, 500.0))
    return (
        round(k_est, 2),
        "EMPIRICAL_BAYES_VARIANCE_RATIO",
        {
            "sigma_within_sq": round(sigma_w_ball_sq, 3),
            "sigma_between_sq": round(sigma_b_sq, 3),
        },
    )


def _compute_batting_match_score(
    runs: float, balls: float, dismissals: float, expected_runs: float
) -> float:
    """Map one match batting innings onto a 0-100 interpretable quality scale (50 = par)."""
    if balls <= 0:
        return 50.0
    sr = (runs * 100.0) / balls
    rpb_delta = (runs - expected_runs) / max(1.0, balls)
    # 50 baseline; +SR above 125 & +actual-vs-expected boost; dismissals moderate slightly
    score = 50.0 + (sr - 125.0) * 0.35 + rpb_delta * 25.0 - dismissals * 3.5
    return _clamp(score, 0.0, 100.0)


def _compute_bowling_match_score(
    runs_conceded: float, legal_balls: float, wickets: float, expected_runs: float
) -> float:
    """Map one match bowling spell onto a 0-100 interpretable quality scale (50 = par)."""
    if legal_balls <= 0:
        return 50.0
    econ = (runs_conceded * 6.0) / legal_balls
    saved_rpb = (expected_runs - runs_conceded) / max(1.0, legal_balls)
    wkt_rate = (wickets * 100.0) / legal_balls
    score = 50.0 + (8.25 - econ) * 6.0 + saved_rpb * 25.0 + (wkt_rate - 4.8) * 2.2
    return _clamp(score, 0.0, 100.0)


def compute_player_reliability_profiles(
    raw_df: pd.DataFrame,
    format_code: str = "ALL",
    discipline: str = "BATTING",
) -> list[dict[str, Any]]:
    """Compute separated Quality, Reliability, and Evidence Confidence profiles for every player."""
    if raw_df.empty:
        return []

    df = raw_df.copy()
    if format_code and format_code.upper() != "ALL":
        df = df[df["format_code"].astype(str).str.upper() == format_code.upper()].copy()
    if df.empty:
        return []

    df["match_date"] = pd.to_datetime(df["match_date"], errors="coerce")
    max_date = df["match_date"].max()
    extra_lower = df.get("extra_type", pd.Series("", index=df.index)).fillna("").astype(str).str.lower()
    is_wide = extra_lower.isin({"wide", "wides", "wd"})
    is_bye_lb = extra_lower.isin({"bye", "byes", "legbye", "legbyes", "lb", "penalty"})
    is_legal = df["is_legal_ball"].fillna(True).astype(bool)

    batter_runs = pd.to_numeric(df["batter_runs"], errors="coerce").fillna(0.0)
    extra_runs = pd.to_numeric(df.get("extra_runs", pd.Series(0.0, index=df.index)), errors="coerce").fillna(0.0)
    exp_runs = pd.to_numeric(df.get("expected_runs", pd.Series(1.35, index=df.index)), errors="coerce").fillna(1.35)

    disc = discipline.upper()
    if disc == "BATTING":
        work = df[~is_wide].copy()
        if work.empty:
            return []
        work["_pid"] = work["batter_id"].astype(str)
        work["_runs"] = batter_runs.loc[work.index]
        work["_balls"] = 1.0
        work["_wkt"] = work["is_wicket"].fillna(False).astype(float)
        work["_exp"] = exp_runs.loc[work.index]
        work["_pressure"] = pd.to_numeric(work.get("batter_pressure_score", pd.Series(0.0, index=work.index)), errors="coerce").fillna(0.0)
        work["_has_phase"] = work["innings_phase"].notna().astype(float)
        work["_has_pressure"] = work["batter_pressure_score"].notna().astype(float)
    else:
        work = df.copy()
        work["_pid"] = work["bowler_id"].astype(str)
        work["_runs"] = np.where(is_bye_lb, 0.0, batter_runs + np.where(is_bye_lb, 0.0, extra_runs))
        work["_balls"] = is_legal.astype(float)
        work["_wkt"] = work.get("is_bowler_wicket", pd.Series(False, index=work.index)).fillna(False).astype(float)
        work["_exp"] = exp_runs.loc[work.index]
        work["_pressure"] = pd.to_numeric(work.get("bowler_pressure_score", pd.Series(0.0, index=work.index)), errors="coerce").fillna(0.0)
        work["_has_phase"] = work["innings_phase"].notna().astype(float)
        work["_has_pressure"] = work["bowler_pressure_score"].notna().astype(float)

    match_rows: list[dict[str, Any]] = []
    for (pid, mid), grp in work.groupby(["_pid", "match_id"]):
        balls = float(grp["_balls"].sum())
        if balls <= 0:
            continue
        runs = float(grp["_runs"].sum())
        wkts = float(grp["_wkt"].sum())
        exp_r = float(grp["_exp"].sum())
        m_score = (
            _compute_batting_match_score(runs, balls, wkts, exp_r)
            if disc == "BATTING"
            else _compute_bowling_match_score(runs, balls, wkts, exp_r)
        )
        hp_balls = int((grp["_pressure"] >= 50.0).sum())
        match_rows.append(
            {
                "player_id": str(pid),
                "match_id": str(mid),
                "match_date": grp["match_date"].max(),
                "balls": balls,
                "runs": runs,
                "wkts": wkts,
                "exp_runs": exp_r,
                "hp_balls": hp_balls,
                "match_score": m_score,
                "coverage": float(0.5 * grp["_has_phase"].mean() + 0.5 * grp["_has_pressure"].mean()),
            }
        )

    ms_df = pd.DataFrame(match_rows)
    if ms_df.empty:
        return []

    total_balls_all = float(ms_df["balls"].sum())
    baseline_score = float(np.average(ms_df["match_score"], weights=ms_df["balls"])) if total_balls_all > 0 else 50.0
    shrink_k, shrink_method, shrink_diag = estimate_shrinkage_k(ms_df)

    # Prior std used for shrunk confidence interval scaling
    pool_std = float(ms_df["match_score"].std(ddof=1)) if len(ms_df) >= 2 else 18.0
    pool_std = max(5.0, pool_std)

    profiles: list[dict[str, Any]] = []
    for pid, grp in ms_df.groupby("player_id"):
        grp = grp.sort_values(["match_date", "match_id"])
        n_balls = int(round(float(grp["balls"].sum())))
        matches_count = int(len(grp))
        hp_balls = int(grp["hp_balls"].sum())

        raw_score = float(np.average(grp["match_score"], weights=grp["balls"]))
        # Exact Empirical Bayes shrinkage equation from Phase 5 Section 8
        weight_player = n_balls / (n_balls + shrink_k)
        adjusted_score = (weight_player * raw_score) + ((1.0 - weight_player) * baseline_score)

        # Match-to-match spread & repeatability
        if matches_count >= 2:
            var_metric = float(grp["match_score"].std(ddof=1))
            se_ball_proxy = max(var_metric, pool_std * 0.5) / math.sqrt(matches_count)
            consistency_component = _clamp(100.0 - var_metric * 2.2)
        else:
            var_metric = pool_std
            se_ball_proxy = pool_std
            consistency_component = 25.0  # Single appearance cannot establish consistency

        # Posterior standard error shrinks uncertainty cleanly toward pool_std as n -> 0
        post_se = math.sqrt((weight_player * (se_ball_proxy**2)) + ((1.0 - weight_player) * ((pool_std * 0.65) ** 2)))
        ci_half = 1.96 * post_se
        ci_lower = _clamp(adjusted_score - ci_half)
        ci_upper = _clamp(adjusted_score + ci_half)

        # Recent form: last 5 matches (or all if fewer)
        recent_grp = grp.tail(5)
        recent_form = float(np.average(recent_grp["match_score"], weights=recent_grp["balls"]))

        # Evidence confidence (0-100): sample saturation + matches + pressure balls + coverage + recency
        sample_sat = 1.0 - math.exp(-n_balls / 220.0)  # ~50% at 150 balls, ~90% at 500 balls, ~98% at 860 balls
        match_sat = 1.0 - math.exp(-matches_count / 12.0)
        hp_sat = 1.0 - math.exp(-hp_balls / 45.0)
        coverage_pct = float(grp["coverage"].mean() * 100.0)
        if pd.notna(max_date) and pd.notna(grp["match_date"].max()):
            days_old = max(0, int((max_date - grp["match_date"].max()).days))
            recency_factor = math.exp(-days_old / 730.0)
        else:
            recency_factor = 0.7

        evidence_conf = _clamp(
            100.0
            * (
                0.38 * sample_sat
                + 0.24 * match_sat
                + 0.14 * hp_sat
                + 0.14 * (coverage_pct / 100.0)
                + 0.10 * recency_factor
            )
        )

        # Reliability (consistency + pressure repeatability + stability of recent vs overall)
        form_stability = _clamp(100.0 - abs(recent_form - raw_score) * 2.5)
        if matches_count >= 2:
            reliability_score = _clamp(
                0.55 * consistency_component + 0.25 * form_stability + 0.20 * (hp_sat * 100.0)
            )
        else:
            reliability_score = _clamp(0.40 * consistency_component + 0.10 * (hp_sat * 100.0))

        # Uncertainty expressed as CI half-width (higher = less certain)
        uncertainty = round(min(50.0, ci_half), 2)

        profiles.append(
            {
                "player_id": str(pid),
                "format_code": format_code.upper(),
                "discipline": disc,
                "calculation_version": RELIABILITY_VERSION,
                "performance_quality_score": round(adjusted_score, 2),
                "reliability_score": round(reliability_score, 2),
                "evidence_confidence_score": round(evidence_conf, 2),
                "raw_score": round(raw_score, 2),
                "baseline_score": round(baseline_score, 2),
                "adjusted_score": round(adjusted_score, 2),
                "sample_size_n": n_balls,
                "matches_count": matches_count,
                "high_pressure_balls": hp_balls,
                "shrinkage_k": shrink_k,
                "shrinkage_method": shrink_method,
                "ci_lower": round(ci_lower, 2),
                "ci_upper": round(ci_upper, 2),
                "variance_metric": round(var_metric, 2),
                "recent_form_score": round(recent_form, 2),
                "data_coverage_pct": round(coverage_pct, 2),
                "prediction_uncertainty": uncertainty,
                "details": {
                    "shrinkage_weight_player": round(weight_player, 4),
                    "shrinkage_diagnostics": shrink_diag,
                    "sample_saturation": round(sample_sat, 4),
                    "match_saturation": round(match_sat, 4),
                    "high_pressure_saturation": round(hp_sat, 4),
                    "recency_factor": round(recency_factor, 4),
                    "note": (
                        "Low sample size — interpret with caution; score heavily shrunk toward format baseline."
                        if n_balls < 60
                        else "Sufficient baseline balls for relative comparison; inspect CI width & evidence confidence."
                    ),
                },
            }
        )

    return profiles
