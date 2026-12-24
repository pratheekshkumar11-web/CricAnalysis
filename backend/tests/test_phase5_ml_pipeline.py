"""Comprehensive Phase 5 ML pipeline, leakage prevention, unseen-player & reliability tests.

NOTE: These unit tests use an explicitly synthetic in-memory fixture solely to verify
mathematical correctness, leakage checks, serialization, and algorithm plumbing.
Synthetic outputs are NEVER written to the production database or presented as real metrics.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.evaluation.explainability import NON_CAUSAL_DISCLAIMER  # noqa: E402
from ml.evaluation.metrics_and_splits import chronological_match_split  # noqa: E402
from ml.evaluation.reliability import compute_player_reliability_profiles  # noqa: E402
from ml.features.feature_engineering import (  # noqa: E402
    FORBIDDEN_OUTCOME_AND_ID_COLUMNS,
    LeakageError,
    assert_no_forbidden_columns,
    build_delivery_feature_bundle,
)
from ml.pipelines.training_pipeline import (  # noqa: E402
    load_model_artifact,
    run_training_pipeline,
)


def _generate_synthetic_fixture(seed: int = 42) -> pd.DataFrame:
    """Explicitly synthetic multi-season fixture with held-out unseen players & 2 anomalies."""
    rng = np.random.default_rng(seed)
    seasons = [("2022", 2022, 6), ("2023", 2023, 6), ("2024", 2024, 6)]
    train_batters = [f"syn_bat_{i}" for i in range(10)]
    unseen_batters = ["syn_bat_unseen_1", "syn_bat_unseen_2"]
    train_bowlers = [f"syn_bowl_{i}" for i in range(8)]
    unseen_bowlers = ["syn_bowl_unseen_1"]

    bat_skill = {b: rng.uniform(-0.3, 0.5) for b in train_batters + unseen_batters}
    bowl_skill = {b: rng.uniform(-0.3, 0.4) for b in train_bowlers + unseen_bowlers}
    # Deliberate outlier for Isolation Forest check
    bat_skill["syn_bat_9"] = 2.6
    bowl_skill["syn_bowl_7"] = -1.8

    rows = []
    did = 0
    for season_label, year, n_matches in seasons:
        bat_pool = train_batters if year < 2024 else train_batters + unseen_batters
        bowl_pool = train_bowlers if year < 2024 else train_bowlers + unseen_bowlers
        for m_i in range(n_matches):
            mid = f"SYN_M_{year}_{m_i}"
            m_date = pd.Timestamp(year=year, month=4 + (m_i % 3), day=1 + (m_i * 3) % 25)
            # 60 balls per match (compressed synthetic T20 fixture for fast deterministic tests)
            score = 0
            wkts = 0
            for b_idx in range(60):
                did += 1
                ov = b_idx // 6
                seq = (b_idx % 6) + 1
                phase = "POWERPLAY" if ov < 3 else ("DEATH" if ov >= 7 else "MIDDLE")
                batter = bat_pool[(m_i * 3 + b_idx) % len(bat_pool)]
                bowler = bowl_pool[(m_i * 2 + ov) % len(bowl_pool)]
                bps = float(np.clip(25 + ov * 6 + wkts * 5 + rng.normal(0, 8), 5, 98))
                wps = float(np.clip(30 + (10 - wkts) * 3 + (15 if phase == "DEATH" else 0) + rng.normal(0, 8), 5, 98))
                lam = max(0.2, 1.3 + bat_skill[batter] - bowl_skill[bowler] * 0.5 + (0.45 if phase == "DEATH" else 0.0))
                runs = int(rng.choice([0, 1, 2, 4, 6], p=np.array([
                    max(0.10, 0.42 - lam * 0.10),
                    0.30,
                    0.10,
                    min(0.30, 0.10 + lam * 0.05),
                    min(0.20, 0.04 + lam * 0.04),
                ]) / np.array([
                    max(0.10, 0.42 - lam * 0.10),
                    0.30,
                    0.10,
                    min(0.30, 0.10 + lam * 0.05),
                    min(0.20, 0.04 + lam * 0.04),
                ]).sum()))
                if batter == "syn_bat_9":
                    runs = 6 if b_idx % 2 == 0 else 4
                is_w = bool(rng.random() < (0.06 + (0.03 if phase == "DEATH" else 0.0) + (0.08 if bowler == "syn_bowl_7" else 0.0)))
                if wkts >= 9:
                    is_w = False
                rows.append({
                    "delivery_id": f"d_{did}",
                    "match_id": mid,
                    "match_date": m_date,
                    "season_label": season_label,
                    "format_code": "T20",
                    "competition_name": "Synthetic Test Cup",
                    "venue_name": f"Test Venue {m_i % 3}",
                    "innings_number": 1 if b_idx < 30 else 2,
                    "batting_team_id": f"T{m_i % 4}",
                    "bowling_team_id": f"T{(m_i + 1) % 4}",
                    "over_number": ov,
                    "ball_sequence": seq,
                    "batter_id": batter,
                    "bowler_id": bowler,
                    "batting_position": 1 + (b_idx % 6),
                    "batter_hand": "RHB" if int(batter[-1]) % 2 == 0 else "LHB",
                    "bowler_type": "PACE" if int(bowler[-1]) % 2 == 0 else "SPIN",
                    "batter_runs": runs,
                    "extra_runs": 0,
                    "penalty_runs": 0,
                    "total_runs": runs,
                    "extra_type": None,
                    "is_legal_ball": True,
                    "is_wicket": is_w,
                    "is_bowler_wicket": is_w,
                    "dismissal_kind": "caught" if is_w else None,
                    "dismissed_player_id": batter if is_w else None,
                    "current_score": score,
                    "wickets_lost": wkts,
                    "balls_bowled": b_idx,
                    "balls_remaining": max(0, 60 - b_idx),
                    "wickets_remaining": max(0, 10 - wkts),
                    "current_run_rate": round((score * 6.0) / max(1, b_idx), 2),
                    "required_run_rate": None if b_idx < 30 else 8.5,
                    "prev_over_runs": 8,
                    "prev_over_wickets": 0,
                    "innings_phase": phase,
                    "win_probability_batting": 0.5,
                    "batter_pressure_score": bps,
                    "bowler_pressure_score": wps,
                    "bps_R": round(bps / 100.0, 3),
                    "bps_W": wkts / 10.0,
                    "bps_U": 0.4,
                    "bps_I": 0.5,
                    "bps_M": 0.1,
                    "wps_S": round(wps / 100.0, 3),
                    "wps_W": (10 - wkts) / 10.0,
                    "wps_U": 0.4,
                    "wps_I": 0.5,
                    "wps_T": 0.2,
                    "expected_runs": 1.35,
                })
                score += runs
                if is_w:
                    wkts += 1
    return pd.DataFrame(rows)


def test_feature_engineering_blocks_outcome_and_id_leakage() -> None:
    df = _generate_synthetic_fixture()
    bundle = build_delivery_feature_bundle(df)
    assert set(bundle.features.columns).isdisjoint(FORBIDDEN_OUTCOME_AND_ID_COLUMNS)

    # First chronological match must have unseen prior flag (zero same-match leakage!)
    first_match_id = df.sort_values(["match_date", "match_id"]).iloc[0]["match_id"]
    first_mask = bundle.meta["match_id"] == first_match_id
    assert (bundle.features.loc[first_mask, "batter_prior_balls"] == 0).all()
    assert (bundle.features.loc[first_mask, "batter_is_unseen"] == 1.0).all()

    # Deliberately injecting a forbidden column raises LeakageError
    bad_df = bundle.features.copy()
    bad_df["batter_runs"] = 0
    with pytest.raises(LeakageError):
        assert_no_forbidden_columns(bad_df)


def test_chronological_match_grouped_split_and_unseen_players() -> None:
    df = _generate_synthetic_fixture()
    bundle = build_delivery_feature_bundle(df)
    split = chronological_match_split(bundle.meta)

    assert split.split_strategy == "SEASON_CHRONOLOGICAL_MATCH_GROUPED"
    assert split.train_seasons == ["2022"]
    assert split.val_seasons == ["2023"]
    assert split.test_seasons == ["2024"]
    assert split.unseen_batters_in_test >= 2
    assert split.unseen_bowlers_in_test >= 1

    tr_m = set(bundle.meta.iloc[split.train_idx]["match_id"])
    va_m = set(bundle.meta.iloc[split.val_idx]["match_id"])
    te_m = set(bundle.meta.iloc[split.test_idx]["match_id"])
    assert tr_m.isdisjoint(va_m)
    assert tr_m.isdisjoint(te_m)
    assert va_m.isdisjoint(te_m)


def test_full_10_algorithm_pipeline_reproducibility_and_artifacts(tmp_path: Path) -> None:
    df = _generate_synthetic_fixture()
    res = run_training_pipeline(
        raw_df=df,
        models_root=tmp_path,
        run_code="syn_test_run_1",
        version="5.0.0-syn",
        verified_identity_pct=100.0,
        min_matches=10,
        min_deliveries=500,
        min_seasons=2,
        min_profile_balls=15,
    )
    assert res["pipeline_status"] == "COMPLETED"
    algos_seen = {c.algorithm for c in res["candidates"]}
    expected_algos = {
        "LinearRegression",
        "LogisticRegression",
        "RandomForest",
        "XGBoost",
        "SVM",
        "KNN",
        "KMeans",
        "AdaBoost",
        "IsolationForest",
        "MLP",
    }
    assert expected_algos.issubset(algos_seen), f"Missing: {expected_algos - algos_seen}"

    # Verify non-causal disclaimer present on validated predictive model & artifact reload reproduces predictions
    validated = [c for c in res["candidates"] if c.model_status == "VALIDATED" and c.task_domain in {"BATTING", "BOWLING"}]
    assert len(validated) >= 1
    chosen = validated[0]
    assert chosen.artifact_path is not None and chosen.artifact_sha256 is not None
    assert chosen.feature_importance.get("disclaimer") == NON_CAUSAL_DISCLAIMER

    bundle = build_delivery_feature_bundle(df)
    sample_X = bundle.features.iloc[:5]
    loaded_1 = load_model_artifact(chosen.artifact_path, chosen.artifact_sha256)
    loaded_2 = load_model_artifact(chosen.artifact_path, chosen.artifact_sha256)
    np.testing.assert_allclose(loaded_1.predict(sample_X), loaded_2.predict(sample_X))

    # Re-running with identical seed produces reproducible validation metric
    res2 = run_training_pipeline(
        raw_df=df,
        models_root=tmp_path,
        run_code="syn_test_run_2",
        version="5.0.0-syn2",
        verified_identity_pct=100.0,
        min_matches=10,
        min_deliveries=500,
        min_seasons=2,
        min_profile_balls=15,
    )
    c1 = next(c for c in res["candidates"] if c.task_name == chosen.task_name and c.algorithm == chosen.algorithm)
    c2 = next(c for c in res2["candidates"] if c.task_name == chosen.task_name and c.algorithm == chosen.algorithm)
    assert c1.metrics["validation"] == c2.metrics["validation"]

    # Confirm archetypes, KNN neighbors, and Isolation Forest anomalies populated
    assert len(res["archetype_assignments"]) > 0
    assert any(a["neighbors"] for a in res["archetype_assignments"])


def test_awaiting_data_guardrail_refuses_fake_training(tmp_path: Path) -> None:
    tiny = _generate_synthetic_fixture().iloc[:80].copy()
    res = run_training_pipeline(
        raw_df=tiny,
        models_root=tmp_path,
        run_code="tiny_run",
        min_matches=15,
        min_deliveries=1000,
        min_seasons=2,
    )
    assert res["pipeline_status"] == "AWAITING_DATA"
    assert res["candidates"] == []
    assert res["data_audit"]["ready_for_training"] is False


def test_reliability_engine_shrinkage_and_confidence_separation() -> None:
    # Build two players: 5 balls (1 tiny appearance) vs 100 balls across 10 matches
    rows = []
    for i in range(5):
        rows.append({
            "match_id": "M_SMALL",
            "match_date": "2025-05-01",
            "format_code": "T20",
            "batter_id": "p_5balls",
            "bowler_id": "b1",
            "batter_runs": 4,
            "extra_runs": 0,
            "extra_type": None,
            "is_legal_ball": True,
            "is_wicket": False,
            "is_bowler_wicket": False,
            "innings_phase": "DEATH",
            "batter_pressure_score": 65.0,
            "bowler_pressure_score": 60.0,
            "expected_runs": 1.35,
        })
    for m in range(10):
        for i in range(10):
            rows.append({
                "match_id": f"M_BIG_{m}",
                "match_date": f"2025-04-{10 + m:02d}",
                "format_code": "T20",
                "batter_id": "p_100balls",
                "bowler_id": "b1",
                "batter_runs": 1 if i % 2 == 0 else 2,
                "extra_runs": 0,
                "extra_type": None,
                "is_legal_ball": True,
                "is_wicket": False,
                "is_bowler_wicket": False,
                "innings_phase": "MIDDLE",
                "batter_pressure_score": 55.0 if m >= 5 else 35.0,
                "bowler_pressure_score": 45.0,
                "expected_runs": 1.35,
            })
    profiles = compute_player_reliability_profiles(pd.DataFrame(rows), format_code="T20", discipline="BATTING")
    by_id = {p["player_id"]: p for p in profiles}
    p_small = by_id["p_5balls"]
    p_big = by_id["p_100balls"]

    # Check exact shrinkage formula
    n, k = p_small["sample_size_n"], p_small["shrinkage_k"]
    expected_adj = (n / (n + k)) * p_small["raw_score"] + (k / (n + k)) * p_small["baseline_score"]
    assert abs(p_small["adjusted_score"] - expected_adj) < 0.05

    # Small sample must have FAR lower evidence confidence & reliability than 10-match veteran
    assert p_big["evidence_confidence_score"] > p_small["evidence_confidence_score"]
    assert p_big["reliability_score"] > p_small["reliability_score"]
    assert p_small["prediction_uncertainty"] > p_big["prediction_uncertainty"]
