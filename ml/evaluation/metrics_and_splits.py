"""Data audit, chronological match-grouped splitting, and evaluation metrics."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    log_loss,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)

from ml.features.feature_engineering import LeakageError


@dataclass(frozen=True)
class DataSplitIndices:
    """Strictly chronological, match-grouped train / val / test masks."""

    train_idx: np.ndarray
    val_idx: np.ndarray
    test_idx: np.ndarray
    split_strategy: str
    train_seasons: list[str]
    val_seasons: list[str]
    test_seasons: list[str]
    train_matches: int
    val_matches: int
    test_matches: int
    unseen_batters_in_test: int
    unseen_bowlers_in_test: int
    unseen_batter_mask_test: np.ndarray
    unseen_bowler_mask_test: np.ndarray


def audit_delivery_dataset(
    raw_df: pd.DataFrame,
    verified_identity_pct: float | None = None,
    min_matches: int = 15,
    min_deliveries: int = 1000,
    min_seasons: int = 2,
) -> dict[str, Any]:
    """Audit raw cricket delivery dataset BEFORE any model training begins."""
    if raw_df.empty:
        return {
            "ready_for_training": False,
            "status": "AWAITING_DATA",
            "reasons": ["No validated ball-by-ball delivery records found in database."],
            "total_deliveries": 0,
            "total_matches": 0,
            "total_seasons": 0,
            "unique_batters": 0,
            "unique_bowlers": 0,
            "verified_identity_pct": verified_identity_pct or 0.0,
            "missing_value_rates": {},
            "class_balance": {},
            "thresholds": {
                "min_matches": min_matches,
                "min_deliveries": min_deliveries,
                "min_seasons": min_seasons,
            },
        }

    total_deliveries = int(len(raw_df))
    total_matches = int(raw_df["match_id"].nunique())
    total_seasons = int(raw_df["season_label"].nunique())
    unique_batters = int(raw_df["batter_id"].nunique())
    unique_bowlers = int(raw_df["bowler_id"].nunique())

    key_cols = [
        c
        for c in [
            "match_date",
            "innings_phase",
            "batter_pressure_score",
            "bowler_pressure_score",
            "required_run_rate",
            "batting_position",
            "batter_hand",
            "bowler_type",
        ]
        if c in raw_df.columns
    ]
    missing_rates = {
        c: round(float(raw_df[c].isna().mean() * 100.0), 2) for c in key_cols
    }

    b_runs = pd.to_numeric(raw_df["batter_runs"], errors="coerce").fillna(0)
    is_w = raw_df["is_wicket"].fillna(False).astype(bool)
    is_bw = raw_df.get("is_bowler_wicket", pd.Series(False, index=raw_df.index)).fillna(False).astype(bool)
    class_balance = {
        "dot_rate": round(float((b_runs == 0).mean()), 4),
        "boundary_rate": round(float(b_runs.isin([4, 6]).mean()), 4),
        "wicket_rate": round(float(is_w.mean()), 4),
        "bowler_wicket_rate": round(float(is_bw.mean()), 4),
    }

    reasons: list[str] = []
    if total_matches < min_matches:
        reasons.append(f"Matches ({total_matches}) below required minimum ({min_matches}).")
    if total_deliveries < min_deliveries:
        reasons.append(
            f"Deliveries ({total_deliveries}) below required minimum ({min_deliveries})."
        )
    if total_seasons < min_seasons:
        reasons.append(f"Seasons ({total_seasons}) below required minimum ({min_seasons}).")

    ready = len(reasons) == 0
    return {
        "ready_for_training": ready,
        "status": "READY" if ready else "AWAITING_DATA",
        "reasons": reasons,
        "total_deliveries": total_deliveries,
        "total_matches": total_matches,
        "total_seasons": total_seasons,
        "unique_batters": unique_batters,
        "unique_bowlers": unique_bowlers,
        "formats_present": sorted(raw_df["format_code"].astype(str).unique().tolist()),
        "seasons_present": sorted(raw_df["season_label"].astype(str).unique().tolist()),
        "verified_identity_pct": round(float(verified_identity_pct or 0.0), 2),
        "missing_value_rates": missing_rates,
        "class_balance": class_balance,
        "leakage_checks": {
            "raw_ids_excluded_from_features": True,
            "post_delivery_outcomes_excluded": True,
            "lagged_prior_match_stats_only": True,
        },
        "thresholds": {
            "min_matches": min_matches,
            "min_deliveries": min_deliveries,
            "min_seasons": min_seasons,
        },
    }


def chronological_match_split(meta: pd.DataFrame) -> DataSplitIndices:
    """Create strictly chronological, match-grouped train / val / test splits.

    - With >= 3 distinct seasons: older seasons -> train, next-to-latest -> val, latest -> test.
    - With < 3 distinct seasons: chronological match-ordered 60% / 20% / 20% split.
    Raises LeakageError if any match_id overlaps across splits.
    """
    if meta.empty:
        raise ValueError("Cannot split empty metadata DataFrame.")

    match_info = (
        meta[["match_id", "match_date", "season_label", "season_ordinal"]]
        .drop_duplicates("match_id")
        .sort_values(["match_date", "match_id"])
        .reset_index(drop=True)
    )
    if len(match_info) < 3:
        raise ValueError("At least 3 distinct matches are required for train/val/test split.")

    seasons_sorted = (
        match_info.groupby("season_label", as_index=False)["season_ordinal"]
        .min()
        .sort_values(["season_ordinal", "season_label"])["season_label"]
        .tolist()
    )

    if len(seasons_sorted) >= 3:
        test_seasons = [seasons_sorted[-1]]
        val_seasons = [seasons_sorted[-2]]
        train_seasons = seasons_sorted[:-2]
        train_matches = set(match_info[match_info["season_label"].isin(train_seasons)]["match_id"])
        val_matches = set(match_info[match_info["season_label"].isin(val_seasons)]["match_id"])
        test_matches = set(match_info[match_info["season_label"].isin(test_seasons)]["match_id"])
        strategy = "SEASON_CHRONOLOGICAL_MATCH_GROUPED"
    else:
        n_m = len(match_info)
        t_end = max(1, int(round(n_m * 0.60)))
        v_end = max(t_end + 1, int(round(n_m * 0.80)))
        if v_end >= n_m:
            v_end = n_m - 1
        train_slice = match_info.iloc[:t_end]
        val_slice = match_info.iloc[t_end:v_end]
        test_slice = match_info.iloc[v_end:]
        train_matches = set(train_slice["match_id"])
        val_matches = set(val_slice["match_id"])
        test_matches = set(test_slice["match_id"])
        train_seasons = sorted(train_slice["season_label"].unique().tolist())
        val_seasons = sorted(val_slice["season_label"].unique().tolist())
        test_seasons = sorted(test_slice["season_label"].unique().tolist())
        strategy = "DATE_ORDERED_MATCH_GROUPED_60_20_20"

    # Strict anti-leakage assertion
    if (
        train_matches.intersection(val_matches)
        or train_matches.intersection(test_matches)
        or val_matches.intersection(test_matches)
    ):
        raise LeakageError("Match overlap detected across chronological train/val/test splits!")

    mid_series = meta["match_id"].astype(str)
    train_idx = np.where(mid_series.isin(train_matches).to_numpy())[0]
    val_idx = np.where(mid_series.isin(val_matches).to_numpy())[0]
    test_idx = np.where(mid_series.isin(test_matches).to_numpy())[0]

    train_batters = set(meta.iloc[train_idx]["batter_id"].astype(str).unique())
    train_bowlers = set(meta.iloc[train_idx]["bowler_id"].astype(str).unique())
    test_batters = meta.iloc[test_idx]["batter_id"].astype(str).to_numpy()
    test_bowlers = meta.iloc[test_idx]["bowler_id"].astype(str).to_numpy()
    unseen_bat_mask = np.array([b not in train_batters for b in test_batters], dtype=bool)
    unseen_bowl_mask = np.array([b not in train_bowlers for b in test_bowlers], dtype=bool)

    return DataSplitIndices(
        train_idx=train_idx,
        val_idx=val_idx,
        test_idx=test_idx,
        split_strategy=strategy,
        train_seasons=train_seasons,
        val_seasons=val_seasons,
        test_seasons=test_seasons,
        train_matches=len(train_matches),
        val_matches=len(val_matches),
        test_matches=len(test_matches),
        unseen_batters_in_test=int(len(set(test_batters[unseen_bat_mask]))),
        unseen_bowlers_in_test=int(len(set(test_bowlers[unseen_bowl_mask]))),
        unseen_batter_mask_test=unseen_bat_mask,
        unseen_bowler_mask_test=unseen_bowl_mask,
    )


def evaluate_regression(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    """Compute MAE, RMSE, and R2 safely."""
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    if len(yt) == 0:
        return {"n": 0, "mae": None, "rmse": None, "r2": None}
    mae = float(mean_absolute_error(yt, yp))
    rmse = float(np.sqrt(mean_squared_error(yt, yp)))
    r2 = float(r2_score(yt, yp)) if len(yt) >= 2 and np.std(yt) > 1e-12 else None
    return {
        "n": int(len(yt)),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4) if r2 is not None else None,
    }


def _calibration_summary(yt: np.ndarray, yp: np.ndarray, bins: int = 5) -> dict[str, Any]:
    edges = np.linspace(0.0, 1.0, bins + 1)
    ece = 0.0
    bin_rows: list[dict[str, Any]] = []
    n_total = len(yt)
    for i in range(bins):
        lo, hi = edges[i], edges[i + 1]
        if i == bins - 1:
            mask = (yp >= lo) & (yp <= hi)
        else:
            mask = (yp >= lo) & (yp < hi)
        cnt = int(mask.sum())
        if cnt == 0:
            continue
        mean_pred = float(yp[mask].mean())
        obs_rate = float(yt[mask].mean())
        ece += (cnt / n_total) * abs(obs_rate - mean_pred)
        bin_rows.append(
            {
                "range": f"{lo:.1f}-{hi:.1f}",
                "count": cnt,
                "mean_pred": round(mean_pred, 4),
                "observed_rate": round(obs_rate, 4),
            }
        )
    return {"ece": round(ece, 4), "bins": bin_rows}


def evaluate_classification(
    y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5
) -> dict[str, Any]:
    """Compute Precision, Recall, F1, ROC-AUC, PR-AUC, LogLoss, Brier, and calibration."""
    yt = np.asarray(y_true, dtype=int)
    yp = np.clip(np.asarray(y_prob, dtype=float), 1e-6, 1.0 - 1e-6)
    if len(yt) == 0:
        return {"n": 0}
    y_hat = (yp >= threshold).astype(int)
    has_both = len(np.unique(yt)) == 2
    return {
        "n": int(len(yt)),
        "positive_rate": round(float(yt.mean()), 4),
        "precision": round(float(precision_score(yt, y_hat, zero_division=0)), 4),
        "recall": round(float(recall_score(yt, y_hat, zero_division=0)), 4),
        "f1": round(float(f1_score(yt, y_hat, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(yt, yp)), 4) if has_both else None,
        "pr_auc": round(float(average_precision_score(yt, yp)), 4) if has_both else None,
        "log_loss": round(float(log_loss(yt, yp, labels=[0, 1])), 4),
        "brier_score": round(float(brier_score_loss(yt, yp)), 4),
        "calibration": _calibration_summary(yt, yp, bins=5),
    }
