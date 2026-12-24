"""Leakage-safe feature engineering for delivery-level & player-level ML tasks.

Design guarantees (Phase 5 Sections 3, 4 & 7):
1. Pre-delivery features ONLY: forbidden outcome/post-delivery columns raise LeakageError.
2. Zero raw player/match IDs inside feature matrices `X` (prevents reputation memorization
   and enables honest generalization to previously unseen players).
3. Strictly lagged historical statistics: a player's or team's prior aggregates for a match
   are computed EXCLUSIVELY from matches played *strictly before* that match (prior_match_idx
   < current_match_idx, ordered chronologically by `(match_date, match_id)`).
4. Unseen-player handling: batters/bowlers with zero prior balls receive NaN/default prior
   flags (`batter_is_unseen=1`, `bowler_is_unseen=1`) imputed strictly using training-split
   statistics inside sklearn Pipelines.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

FEATURE_VERSION = "5.0.0"


class LeakageError(ValueError):
    """Raised when forbidden outcome columns or split overlaps threaten data integrity."""


# Columns that must NEVER enter a pre-delivery feature matrix `X`
FORBIDDEN_OUTCOME_AND_ID_COLUMNS: frozenset[str] = frozenset(
    {
        "delivery_id",
        "match_id",
        "innings_id",
        "batter_id",
        "bowler_id",
        "non_striker_id",
        "dismissed_player_id",
        "winner_team_id",
        "match_result",
        "final_score",
        "final_innings_total",
        "batter_runs",
        "extra_runs",
        "penalty_runs",
        "total_runs",
        "bowler_runs_conceded",
        "is_wicket",
        "is_bowler_wicket",
        "is_dot",
        "is_boundary",
        "is_dismissal",
        "dismissal_kind",
        "extra_type",
        "target_y",
        "y",
    }
)

NUMERIC_DELIVERY_FEATURES: list[str] = [
    "innings_number",
    "over_number",
    "ball_sequence",
    "current_score",
    "wickets_lost",
    "balls_bowled",
    "balls_remaining",
    "wickets_remaining",
    "current_run_rate",
    "required_run_rate",
    "prev_over_runs",
    "prev_over_wickets",
    "win_probability_batting",
    "batter_pressure_score",
    "bowler_pressure_score",
    "bps_R",
    "bps_W",
    "bps_U",
    "bps_I",
    "bps_M",
    "wps_S",
    "wps_W",
    "wps_U",
    "wps_I",
    "wps_T",
    "season_ordinal",
    "batting_position",
    # Strictly lagged prior batter stats (zero same-match leakage)
    "batter_prior_balls",
    "batter_prior_sr",
    "batter_prior_boundary_pct",
    "batter_prior_dot_pct",
    "batter_prior_dismissal_rate",
    "batter_recent5_sr",
    "batter_is_unseen",
    # Strictly lagged prior bowler stats (zero same-match leakage)
    "bowler_prior_legal_balls",
    "bowler_prior_econ",
    "bowler_prior_wicket_rate",
    "bowler_prior_dot_pct",
    "bowler_prior_boundary_pct",
    "bowler_recent5_econ",
    "bowler_is_unseen",
    # Strictly lagged opposition team strength
    "opp_team_prior_rpo_allowed",
    "bat_team_prior_rpo_scored",
    # Explicit pressure context flag
    "is_high_pressure_bps",
    "is_high_pressure_wps",
]

CATEGORICAL_DELIVERY_FEATURES: list[str] = [
    "format_code",
    "competition_name",
    "venue_name",
    "innings_phase",
    "batter_hand",
    "bowler_type",
]

ALL_DELIVERY_FEATURE_COLS: list[str] = NUMERIC_DELIVERY_FEATURES + CATEGORICAL_DELIVERY_FEATURES


@dataclass(frozen=True)
class DeliveryFeatureBundle:
    """Feature matrix, metadata (for chronological splitting & unseen checks), and targets."""

    features: pd.DataFrame
    meta: pd.DataFrame
    targets: pd.DataFrame
    match_batter_sr_df: pd.DataFrame
    feature_version: str = FEATURE_VERSION


def assert_no_forbidden_columns(df: pd.DataFrame) -> None:
    """Hard guardrail blocking accidental post-delivery or raw ID leakage into `X`."""
    bad = sorted(set(df.columns).intersection(FORBIDDEN_OUTCOME_AND_ID_COLUMNS))
    if bad:
        raise LeakageError(
            f"Forbidden outcome/ID columns detected in feature matrix: {bad}"
        )


def _extract_season_ordinal(season_val: Any, fallback_year: int) -> float:
    text = str(season_val or "").strip()
    for token in text.replace("/", " ").replace("-", " ").split():
        if len(token) == 4 and token.isdigit():
            return float(int(token))
    return float(fallback_year)


def _is_wide(extra_type: Any) -> bool:
    return str(extra_type or "").strip().lower() in {"wide", "wides", "wd"}


def _is_noball(extra_type: Any) -> bool:
    return str(extra_type or "").strip().lower() in {"noball", "no-ball", "nb"}


def _is_bye_or_legbye(extra_type: Any) -> bool:
    return str(extra_type or "").strip().lower() in {
        "bye",
        "byes",
        "legbye",
        "legbyes",
        "lb",
        "penalty",
    }


def _safe_float_series(series: pd.Series, default: float = np.nan) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").fillna(default)


def build_delivery_feature_bundle(raw_df: pd.DataFrame) -> DeliveryFeatureBundle:
    """Transform canonical deliveries + derived Phase 4 pre-delivery states into ML features.

    Expected input columns (from DB join or test fixture):
      delivery_id, match_id, match_date, season_label, format_code, competition_name,
      venue_name, innings_number, over_number, ball_sequence, batter_id, bowler_id,
      batting_team_id, bowling_team_id, batting_position, batter_hand, bowler_type,
      batter_runs, extra_runs, penalty_runs, total_runs, extra_type, is_legal_ball,
      is_wicket, is_bowler_wicket, dismissal_kind, dismissed_player_id,
      current_score, wickets_lost, balls_bowled, balls_remaining, wickets_remaining,
      current_run_rate, required_run_rate, prev_over_runs, prev_over_wickets,
      innings_phase, win_probability_batting, batter_pressure_score, bowler_pressure_score,
      bps_R, bps_W, bps_U, bps_I, bps_M, wps_S, wps_W, wps_U, wps_I, wps_T
    """
    if raw_df.empty:
        empty_x = pd.DataFrame(columns=ALL_DELIVERY_FEATURE_COLS)
        empty_m = pd.DataFrame(
            columns=["delivery_id", "match_id", "match_date", "season_label", "season_ordinal", "batter_id", "bowler_id", "format_code", "is_legal_ball", "batter_faced_ball", "batter_is_unseen", "bowler_is_unseen"]
        )
        empty_t = pd.DataFrame(
            columns=[
                "batter_runs",
                "is_dot",
                "is_boundary",
                "is_dismissal",
                "bowler_runs_conceded",
                "is_bowler_wicket",
                "is_bowl_dot",
                "is_bowl_boundary",
                "is_high_pressure_bps",
                "is_high_pressure_wps",
            ]
        )
        return DeliveryFeatureBundle(
            features=empty_x,
            meta=empty_m,
            targets=empty_t,
            match_batter_sr_df=pd.DataFrame(),
        )

    df = raw_df.copy()
    df["match_date"] = pd.to_datetime(df["match_date"], errors="coerce")
    df = df.sort_values(
        by=["match_date", "match_id", "innings_number", "over_number", "ball_sequence"],
        kind="mergesort",
    ).reset_index(drop=True)

    # Targets & delivery semantics (kept strictly OUTSIDE `features`)
    extra_lower = df.get("extra_type", pd.Series("", index=df.index)).fillna("").astype(str).str.lower()
    is_wide = extra_lower.isin({"wide", "wides", "wd"})
    is_bye_lb = extra_lower.isin({"bye", "byes", "legbye", "legbyes", "lb", "penalty"})
    is_legal = df["is_legal_ball"].fillna(True).astype(bool)

    batter_runs = pd.to_numeric(df["batter_runs"], errors="coerce").fillna(0).astype(float)
    total_runs = pd.to_numeric(df["total_runs"], errors="coerce").fillna(0).astype(float)
    penalty_runs = pd.to_numeric(
        df.get("penalty_runs", pd.Series(0, index=df.index)), errors="coerce"
    ).fillna(0).astype(float)
    extra_runs = pd.to_numeric(
        df.get("extra_runs", pd.Series(0, index=df.index)), errors="coerce"
    ).fillna(0).astype(float)
    # For wides/no-balls extra_runs stays bowler conceded; bye/legbye/penalty excluded
    bowler_runs = np.where(is_bye_lb, 0.0, batter_runs + np.where(is_bye_lb, 0.0, extra_runs))

    is_wicket = df["is_wicket"].fillna(False).astype(bool)
    is_bowler_wicket = df.get("is_bowler_wicket", pd.Series(False, index=df.index)).fillna(False).astype(bool)
    dismissed_id = df.get("dismissed_player_id", pd.Series(None, index=df.index))
    is_dismissal = is_wicket & (
        dismissed_id.isna() | (dismissed_id.astype(str) == df["batter_id"].astype(str))
    )

    is_dot = (batter_runs == 0) & (~is_wide)
    is_boundary = batter_runs.isin([4.0, 6.0])
    is_bowl_dot = (bowler_runs == 0) & is_legal
    is_bowl_boundary = batter_runs.isin([4.0, 6.0]) & (~is_bye_lb)

    bps_score = _safe_float_series(df["batter_pressure_score"], 0.0)
    wps_score = _safe_float_series(df["bowler_pressure_score"], 0.0)
    season_ord = [
        _extract_season_ordinal(s, int(d.year) if pd.notna(d) else 2024)
        for s, d in zip(df["season_label"], df["match_date"])
    ]
    df["_season_ordinal"] = season_ord
    df["_batter_runs"] = batter_runs
    df["_bowler_runs"] = bowler_runs
    df["_is_faced"] = (~is_wide).astype(int)
    df["_is_legal"] = is_legal.astype(int)
    df["_is_dot"] = is_dot.astype(int)
    df["_is_boundary"] = is_boundary.astype(int)
    df["_is_dismissal"] = is_dismissal.astype(int)
    df["_is_bowl_wicket"] = is_bowler_wicket.astype(int)
    df["_is_bowl_dot"] = is_bowl_dot.astype(int)
    df["_is_bowl_boundary"] = is_bowl_boundary.astype(int)

    # Strictly lagged match-level historical aggregates (zero same-match leakage!)
    match_order = (
        df[["match_id", "match_date"]]
        .drop_duplicates("match_id")
        .sort_values(["match_date", "match_id"])
        .reset_index(drop=True)
    )
    match_order["_match_idx"] = np.arange(len(match_order))
    match_idx_map = dict(zip(match_order["match_id"].astype(str), match_order["_match_idx"]))
    df["_match_idx"] = df["match_id"].astype(str).map(match_idx_map)

    # Batter match-level rollup -> shifted cumulative priors + last-5-match rolling SR
    bat_m = (
        df.groupby(["batter_id", "_match_idx"], as_index=False)
        .agg(
            runs=("_batter_runs", "sum"),
            balls=("_is_faced", "sum"),
            boundaries=("_is_boundary", "sum"),
            dots=("_is_dot", "sum"),
            dismissals=("_is_dismissal", "sum"),
            season_ordinal=("_season_ordinal", "first"),
            match_id=("match_id", "first"),
            match_date=("match_date", "first"),
            format_code=("format_code", "first"),
            competition_name=("competition_name", "first"),
            mean_bps=("batter_pressure_score", "mean"),
        )
        .sort_values(["batter_id", "_match_idx"])
    )
    g_bat = bat_m.groupby("batter_id")
    bat_m["batter_prior_balls"] = g_bat["balls"].cumsum() - bat_m["balls"]
    bat_m["batter_prior_runs"] = g_bat["runs"].cumsum() - bat_m["runs"]
    bat_m["batter_prior_boundaries"] = g_bat["boundaries"].cumsum() - bat_m["boundaries"]
    bat_m["batter_prior_dots"] = g_bat["dots"].cumsum() - bat_m["dots"]
    bat_m["batter_prior_dismissals"] = g_bat["dismissals"].cumsum() - bat_m["dismissals"]
    bat_m["batter_recent5_runs"] = g_bat["runs"].transform(
        lambda s: s.shift(1).rolling(5, min_periods=1).sum()
    ).fillna(0.0)
    bat_m["batter_recent5_balls"] = g_bat["balls"].transform(
        lambda s: s.shift(1).rolling(5, min_periods=1).sum()
    ).fillna(0.0)

    pb = bat_m["batter_prior_balls"].replace(0, np.nan)
    rb = bat_m["batter_recent5_balls"].replace(0, np.nan)
    bat_m["batter_prior_sr"] = (bat_m["batter_prior_runs"] * 100.0) / pb
    bat_m["batter_prior_boundary_pct"] = (bat_m["batter_prior_boundaries"] * 100.0) / pb
    bat_m["batter_prior_dot_pct"] = (bat_m["batter_prior_dots"] * 100.0) / pb
    bat_m["batter_prior_dismissal_rate"] = (bat_m["batter_prior_dismissals"] * 100.0) / pb
    bat_m["batter_recent5_sr"] = (bat_m["batter_recent5_runs"] * 100.0) / rb
    bat_m["batter_is_unseen"] = (bat_m["batter_prior_balls"] == 0).astype(float)

    # Bowler match-level rollup -> shifted cumulative priors + last-5-match rolling Econ
    bowl_m = (
        df.groupby(["bowler_id", "_match_idx"], as_index=False)
        .agg(
            runs_conceded=("_bowler_runs", "sum"),
            legal_balls=("_is_legal", "sum"),
            wickets=("_is_bowl_wicket", "sum"),
            dots=("_is_bowl_dot", "sum"),
            boundaries=("_is_bowl_boundary", "sum"),
        )
        .sort_values(["bowler_id", "_match_idx"])
    )
    g_bowl = bowl_m.groupby("bowler_id")
    bowl_m["bowler_prior_legal_balls"] = g_bowl["legal_balls"].cumsum() - bowl_m["legal_balls"]
    bowl_m["bowler_prior_runs"] = g_bowl["runs_conceded"].cumsum() - bowl_m["runs_conceded"]
    bowl_m["bowler_prior_wickets"] = g_bowl["wickets"].cumsum() - bowl_m["wickets"]
    bowl_m["bowler_prior_dots"] = g_bowl["dots"].cumsum() - bowl_m["dots"]
    bowl_m["bowler_prior_boundaries"] = g_bowl["boundaries"].cumsum() - bowl_m["boundaries"]
    bowl_m["bowler_recent5_runs"] = g_bowl["runs_conceded"].transform(
        lambda s: s.shift(1).rolling(5, min_periods=1).sum()
    ).fillna(0.0)
    bowl_m["bowler_recent5_balls"] = g_bowl["legal_balls"].transform(
        lambda s: s.shift(1).rolling(5, min_periods=1).sum()
    ).fillna(0.0)

    blb = bowl_m["bowler_prior_legal_balls"].replace(0, np.nan)
    rblb = bowl_m["bowler_recent5_balls"].replace(0, np.nan)
    bowl_m["bowler_prior_econ"] = (bowl_m["bowler_prior_runs"] * 6.0) / blb
    bowl_m["bowler_prior_wicket_rate"] = (bowl_m["bowler_prior_wickets"] * 100.0) / blb
    bowl_m["bowler_prior_dot_pct"] = (bowl_m["bowler_prior_dots"] * 100.0) / blb
    bowl_m["bowler_prior_boundary_pct"] = (bowl_m["bowler_prior_boundaries"] * 100.0) / blb
    bowl_m["bowler_recent5_econ"] = (bowl_m["bowler_recent5_runs"] * 6.0) / rblb
    bowl_m["bowler_is_unseen"] = (bowl_m["bowler_prior_legal_balls"] == 0).astype(float)

    # Team-level strictly lagged opposition strength
    opp_m = (
        df.groupby(["bowling_team_id", "_match_idx"], as_index=False)
        .agg(runs_allowed=("_bowler_runs", "sum"), legal_balls=("_is_legal", "sum"))
        .sort_values(["bowling_team_id", "_match_idx"])
    )
    g_opp = opp_m.groupby("bowling_team_id")
    opp_m["opp_prior_runs"] = g_opp["runs_allowed"].cumsum() - opp_m["runs_allowed"]
    opp_m["opp_prior_balls"] = g_opp["legal_balls"].cumsum() - opp_m["legal_balls"]
    opp_m["opp_team_prior_rpo_allowed"] = (opp_m["opp_prior_runs"] * 6.0) / opp_m["opp_prior_balls"].replace(0, np.nan)

    bat_team_m = (
        df.groupby(["batting_team_id", "_match_idx"], as_index=False)
        .agg(runs_scored=("total_runs", "sum"), legal_balls=("_is_legal", "sum"))
        .sort_values(["batting_team_id", "_match_idx"])
    )
    g_bt = bat_team_m.groupby("batting_team_id")
    bat_team_m["bt_prior_runs"] = g_bt["runs_scored"].cumsum() - bat_team_m["runs_scored"]
    bat_team_m["bt_prior_balls"] = g_bt["legal_balls"].cumsum() - bat_team_m["legal_balls"]
    bat_team_m["bat_team_prior_rpo_scored"] = (bat_team_m["bt_prior_runs"] * 6.0) / bat_team_m["bt_prior_balls"].replace(0, np.nan)

    merged = (
        df.merge(
            bat_m[
                [
                    "batter_id",
                    "_match_idx",
                    "batter_prior_balls",
                    "batter_prior_sr",
                    "batter_prior_boundary_pct",
                    "batter_prior_dot_pct",
                    "batter_prior_dismissal_rate",
                    "batter_recent5_sr",
                    "batter_is_unseen",
                ]
            ],
            on=["batter_id", "_match_idx"],
            how="left",
        )
        .merge(
            bowl_m[
                [
                    "bowler_id",
                    "_match_idx",
                    "bowler_prior_legal_balls",
                    "bowler_prior_econ",
                    "bowler_prior_wicket_rate",
                    "bowler_prior_dot_pct",
                    "bowler_prior_boundary_pct",
                    "bowler_recent5_econ",
                    "bowler_is_unseen",
                ]
            ],
            on=["bowler_id", "_match_idx"],
            how="left",
        )
        .merge(
            opp_m[["bowling_team_id", "_match_idx", "opp_team_prior_rpo_allowed"]],
            on=["bowling_team_id", "_match_idx"],
            how="left",
        )
        .merge(
            bat_team_m[["batting_team_id", "_match_idx", "bat_team_prior_rpo_scored"]],
            on=["batting_team_id", "_match_idx"],
            how="left",
        )
    )

    features = pd.DataFrame(index=merged.index)
    for col in [
        "innings_number",
        "over_number",
        "ball_sequence",
        "current_score",
        "wickets_lost",
        "balls_bowled",
        "balls_remaining",
        "wickets_remaining",
        "current_run_rate",
        "required_run_rate",
        "prev_over_runs",
        "prev_over_wickets",
        "win_probability_batting",
        "batter_pressure_score",
        "bowler_pressure_score",
        "bps_R",
        "bps_W",
        "bps_U",
        "bps_I",
        "bps_M",
        "wps_S",
        "wps_W",
        "wps_U",
        "wps_I",
        "wps_T",
    ]:
        features[col] = pd.to_numeric(merged.get(col, np.nan), errors="coerce")

    features["season_ordinal"] = merged["_season_ordinal"].astype(float)
    features["batting_position"] = pd.to_numeric(
        merged.get("batting_position", np.nan), errors="coerce"
    )
    for col in [
        "batter_prior_balls",
        "batter_prior_sr",
        "batter_prior_boundary_pct",
        "batter_prior_dot_pct",
        "batter_prior_dismissal_rate",
        "batter_recent5_sr",
        "batter_is_unseen",
        "bowler_prior_legal_balls",
        "bowler_prior_econ",
        "bowler_prior_wicket_rate",
        "bowler_prior_dot_pct",
        "bowler_prior_boundary_pct",
        "bowler_recent5_econ",
        "bowler_is_unseen",
        "opp_team_prior_rpo_allowed",
        "bat_team_prior_rpo_scored",
    ]:
        features[col] = pd.to_numeric(merged[col], errors="coerce")

    features["is_high_pressure_bps"] = (bps_score.values >= 50.0).astype(float)
    features["is_high_pressure_wps"] = (wps_score.values >= 50.0).astype(float)

    for col in CATEGORICAL_DELIVERY_FEATURES:
        features[col] = (
            merged.get(col, pd.Series("UNKNOWN", index=merged.index))
            .fillna("UNKNOWN")
            .astype(str)
            .str.strip()
            .replace("", "UNKNOWN")
        )

    features = features[ALL_DELIVERY_FEATURE_COLS]
    assert_no_forbidden_columns(features)

    meta = pd.DataFrame(
        {
            "delivery_id": merged["delivery_id"].astype(str),
            "match_id": merged["match_id"].astype(str),
            "match_date": merged["match_date"],
            "season_label": merged["season_label"].astype(str),
            "season_ordinal": merged["_season_ordinal"].astype(float),
            "batter_id": merged["batter_id"].astype(str),
            "bowler_id": merged["bowler_id"].astype(str),
            "format_code": merged["format_code"].astype(str),
            "is_legal_ball": merged["_is_legal"].astype(bool),
            "batter_faced_ball": merged["_is_faced"].astype(bool),
        },
        index=merged.index,
    )

    targets = pd.DataFrame(
        {
            "batter_runs": merged["_batter_runs"].astype(float),
            "is_dot": merged["_is_dot"].astype(int),
            "is_boundary": merged["_is_boundary"].astype(int),
            "is_dismissal": merged["_is_dismissal"].astype(int),
            "bowler_runs_conceded": merged["_bowler_runs"].astype(float),
            "is_bowler_wicket": merged["_is_bowl_wicket"].astype(int),
            "is_bowl_dot": merged["_is_bowl_dot"].astype(int),
            "is_bowl_boundary": merged["_is_bowl_boundary"].astype(int),
            "is_high_pressure_bps": (bps_score.values >= 50.0).astype(int),
            "is_high_pressure_wps": (wps_score.values >= 50.0).astype(int),
        },
        index=merged.index,
    )

    # Match-batter level dataset for expected strike rate modeling (min 6 balls faced)
    sr_df = bat_m[bat_m["balls"] >= 6].copy()
    sr_df["target_strike_rate"] = (sr_df["runs"] * 100.0) / sr_df["balls"]

    return DeliveryFeatureBundle(
        features=features,
        meta=meta,
        targets=targets,
        match_batter_sr_df=sr_df.reset_index(drop=True),
        feature_version=FEATURE_VERSION,
    )


def build_player_profile_features(
    raw_df: pd.DataFrame,
    discipline: str,
    min_balls: int = 30,
) -> pd.DataFrame:
    """Build aggregated player profile feature vectors for K-Means, KNN & Isolation Forest."""
    if raw_df.empty:
        return pd.DataFrame()

    df = raw_df.copy()
    extra_lower = df.get("extra_type", pd.Series("", index=df.index)).fillna("").astype(str).str.lower()
    is_wide = extra_lower.isin({"wide", "wides", "wd"})
    is_bye_lb = extra_lower.isin({"bye", "byes", "legbye", "legbyes", "lb", "penalty"})
    is_legal = df["is_legal_ball"].fillna(True).astype(bool)

    batter_runs = pd.to_numeric(df["batter_runs"], errors="coerce").fillna(0.0)
    extra_runs = pd.to_numeric(
        df.get("extra_runs", pd.Series(0.0, index=df.index)), errors="coerce"
    ).fillna(0.0)
    bowler_runs = np.where(is_bye_lb, 0.0, batter_runs + np.where(is_bye_lb, 0.0, extra_runs))
    phase = df["innings_phase"].fillna("MIDDLE").astype(str).str.upper()

    if discipline.upper() == "BATTING":
        faced = df[~is_wide].copy()
        if faced.empty:
            return pd.DataFrame()
        faced["_runs"] = pd.to_numeric(faced["batter_runs"], errors="coerce").fillna(0.0)
        faced["_boundary"] = faced["_runs"].isin([4.0, 6.0]).astype(int)
        faced["_dot"] = (faced["_runs"] == 0.0).astype(int)
        faced["_wkt"] = faced["is_wicket"].fillna(False).astype(int)
        faced["_bps"] = pd.to_numeric(faced["batter_pressure_score"], errors="coerce").fillna(0.0)
        faced["_phase"] = faced["innings_phase"].fillna("MIDDLE").astype(str).str.upper()

        rows: list[dict[str, Any]] = []
        for pid, grp in faced.groupby("batter_id"):
            balls = len(grp)
            if balls < min_balls:
                continue
            pp = grp[grp["_phase"] == "POWERPLAY"]
            death = grp[grp["_phase"] == "DEATH"]
            hp = grp[grp["_bps"] >= 50.0]
            overall_sr = (grp["_runs"].sum() * 100.0) / balls
            rows.append(
                {
                    "player_id": str(pid),
                    "balls": int(balls),
                    "matches": int(grp["match_id"].nunique()),
                    "strike_rate": float(overall_sr),
                    "boundary_pct": float((grp["_boundary"].sum() * 100.0) / balls),
                    "dot_pct": float((grp["_dot"].sum() * 100.0) / balls),
                    "dismissal_rate_per_100": float((grp["_wkt"].sum() * 100.0) / balls),
                    "pp_share_pct": float((len(pp) * 100.0) / balls),
                    "death_share_pct": float((len(death) * 100.0) / balls),
                    "pp_sr": float((pp["_runs"].sum() * 100.0) / len(pp)) if len(pp) >= 5 else float(overall_sr),
                    "death_sr": float((death["_runs"].sum() * 100.0) / len(death)) if len(death) >= 5 else float(overall_sr),
                    "pressure_sr": float((hp["_runs"].sum() * 100.0) / len(hp)) if len(hp) >= 5 else float(overall_sr),
                }
            )
        return pd.DataFrame(rows)

    # BOWLING
    bowl = df.copy()
    bowl["_b_runs"] = bowler_runs
    bowl["_legal"] = is_legal.astype(int)
    bowl["_wkt"] = bowl.get("is_bowler_wicket", pd.Series(False, index=bowl.index)).fillna(False).astype(int)
    bowl["_dot"] = ((bowler_runs == 0.0) & is_legal).astype(int)
    bowl["_boundary"] = (batter_runs.isin([4.0, 6.0]) & (~is_bye_lb)).astype(int)
    bowl["_wps"] = pd.to_numeric(bowl["bowler_pressure_score"], errors="coerce").fillna(0.0)
    bowl["_phase"] = phase

    rows = []
    for pid, grp in bowl.groupby("bowler_id"):
        legal_balls = int(grp["_legal"].sum())
        if legal_balls < min_balls:
            continue
        overall_econ = (grp["_b_runs"].sum() * 6.0) / legal_balls
        pp = grp[grp["_phase"] == "POWERPLAY"]
        death = grp[grp["_phase"] == "DEATH"]
        hp = grp[grp["_wps"] >= 50.0]
        pp_lb = int(pp["_legal"].sum())
        d_lb = int(death["_legal"].sum())
        hp_lb = int(hp["_legal"].sum())
        rows.append(
            {
                "player_id": str(pid),
                "balls": legal_balls,
                "matches": int(grp["match_id"].nunique()),
                "economy": float(overall_econ),
                "wicket_rate_per_100": float((grp["_wkt"].sum() * 100.0) / legal_balls),
                "dot_pct": float((grp["_dot"].sum() * 100.0) / legal_balls),
                "boundary_conceded_pct": float((grp["_boundary"].sum() * 100.0) / legal_balls),
                "pp_share_pct": float((pp_lb * 100.0) / legal_balls),
                "death_share_pct": float((d_lb * 100.0) / legal_balls),
                "pp_econ": float((pp["_b_runs"].sum() * 6.0) / pp_lb) if pp_lb >= 6 else float(overall_econ),
                "death_econ": float((death["_b_runs"].sum() * 6.0) / d_lb) if d_lb >= 6 else float(overall_econ),
                "pressure_econ": float((hp["_b_runs"].sum() * 6.0) / hp_lb) if hp_lb >= 6 else float(overall_econ),
            }
        )
    return pd.DataFrame(rows)
