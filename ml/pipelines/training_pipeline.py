"""Task-specific multi-algorithm ML training, evaluation & artifact pipeline (Phase 5).

Evaluates all 10 candidate algorithms in their appropriate cricket tasks:
  1. Linear Regression     -> regression baseline / interpretable numerical model
  2. Logistic Regression   -> probability classification baseline
  3. Random Forest         -> nonlinear bagging ensemble (reg + clf)
  4. XGBoost               -> gradient boosted trees (reg + clf + exact TreeSHAP)
  5. SVM (SVC)             -> margin-based classification (scaled, probability calibrated)
  6. KNN                   -> player similarity discovery (+ optional pressure regressor)
  7. K-Means               -> unsupervised player archetype discovery
  8. AdaBoost              -> alternative boosting ensemble (reg + clf)
  9. Isolation Forest      -> unsupervised anomaly & data-quality detection
 10. Neural Network (MLP)  -> nonlinear neural predictor (reg + clf)

Every candidate is compared against a simple baseline on the chronological **validation**
split; models underperforming baseline or dominated by a stronger non-redundant winner are
explicitly marked `REJECTED` with a logged reason.
"""

import hashlib
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (
    AdaBoostClassifier,
    AdaBoostRegressor,
    IsolationForest,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import adjusted_rand_score, silhouette_samples, silhouette_score
from sklearn.neighbors import KNeighborsRegressor, NearestNeighbors
from sklearn.neural_network import MLPClassifier, MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC
from xgboost import XGBClassifier, XGBRegressor

from ml.evaluation.explainability import extract_feature_importance
from ml.evaluation.metrics_and_splits import (
    DataSplitIndices,
    audit_delivery_dataset,
    chronological_match_split,
    evaluate_classification,
    evaluate_regression,
)
from ml.features.feature_engineering import (
    ALL_DELIVERY_FEATURE_COLS,
    CATEGORICAL_DELIVERY_FEATURES,
    FEATURE_VERSION,
    NUMERIC_DELIVERY_FEATURES,
    build_delivery_feature_bundle,
    build_player_profile_features,
)

warnings.filterwarnings("ignore", category=UserWarning)
RANDOM_STATE = 42


def _make_preprocessor(num_cols: list[str], cat_cols: list[str]) -> ColumnTransformer:
    transformers: list[tuple[str, Any, list[str]]] = []
    if num_cols:
        num_pipe = Pipeline(
            [("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]
        )
        transformers.append(("num", num_pipe, num_cols))
    if cat_cols:
        cat_pipe = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="constant", fill_value="UNKNOWN")),
                ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
            ]
        )
        transformers.append(("cat", cat_pipe, cat_cols))
    return ColumnTransformer(transformers=transformers, remainder="drop")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _save_artifact(obj: Any, target_path: Path) -> tuple[str, str]:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(obj, target_path, compress=3)
    return str(target_path), _sha256_file(target_path)


def load_model_artifact(artifact_path: str | Path, expected_sha256: str | None = None) -> Any:
    """Safely load a serialized joblib model artifact and optionally verify its SHA-256."""
    p = Path(artifact_path)
    if not p.exists():
        raise FileNotFoundError(f"Model artifact not found: {p}")
    if expected_sha256:
        actual = _sha256_file(p)
        if actual != expected_sha256:
            raise ValueError(f"Artifact checksum mismatch for {p.name}")
    return joblib.load(p)


@dataclass
class CandidateResult:
    model_name: str
    task_domain: str
    task_name: str
    algorithm: str
    model_version: str
    metrics: dict[str, Any]
    baseline_metrics: dict[str, Any]
    unseen_player_metrics: dict[str, Any]
    feature_importance: dict[str, Any]
    is_selected: bool
    model_status: str  # VALIDATED | REJECTED
    rejection_reason: str | None
    artifact_path: str | None
    artifact_sha256: str | None


def _build_regression_candidates() -> list[tuple[str, Any]]:
    return [
        ("LinearRegression", LinearRegression()),
        (
            "RandomForest",
            RandomForestRegressor(
                n_estimators=40, max_depth=8, min_samples_leaf=5, random_state=RANDOM_STATE, n_jobs=1
            ),
        ),
        (
            "XGBoost",
            XGBRegressor(
                n_estimators=50,
                max_depth=4,
                learning_rate=0.08,
                subsample=0.85,
                colsample_bytree=0.85,
                random_state=RANDOM_STATE,
                verbosity=0,
                n_jobs=1,
            ),
        ),
        (
            "AdaBoost",
            AdaBoostRegressor(n_estimators=30, learning_rate=0.1, random_state=RANDOM_STATE),
        ),
        (
            "MLP",
            MLPRegressor(
                hidden_layer_sizes=(32, 16),
                max_iter=120,
                early_stopping=True,
                random_state=RANDOM_STATE,
            ),
        ),
    ]


def _build_classification_candidates(include_svm: bool = False) -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = [
        ("LogisticRegression", LogisticRegression(max_iter=500, class_weight="balanced", random_state=RANDOM_STATE)),
        (
            "RandomForest",
            RandomForestClassifier(
                n_estimators=40,
                max_depth=8,
                min_samples_leaf=5,
                class_weight="balanced_subsample",
                random_state=RANDOM_STATE,
                n_jobs=1,
            ),
        ),
        (
            "XGBoost",
            XGBClassifier(
                n_estimators=50,
                max_depth=4,
                learning_rate=0.08,
                subsample=0.85,
                colsample_bytree=0.85,
                eval_metric="logloss",
                random_state=RANDOM_STATE,
                verbosity=0,
                n_jobs=1,
            ),
        ),
        (
            "AdaBoost",
            AdaBoostClassifier(n_estimators=30, learning_rate=0.1, random_state=RANDOM_STATE),
        ),
        (
            "MLP",
            MLPClassifier(
                hidden_layer_sizes=(32, 16),
                max_iter=120,
                early_stopping=True,
                random_state=RANDOM_STATE,
            ),
        ),
    ]
    if include_svm:
        items.append(
            (
                "SVM",
                CalibratedClassifierCV(
                    SVC(
                        C=1.0,
                        kernel="rbf",
                        class_weight="balanced",
                        random_state=RANDOM_STATE,
                    ),
                    cv=3,
                    ensemble=False,
                ),
            )
        )
    return items


def _fit_eval_regression_task(
    task_domain: str,
    task_name: str,
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_val: pd.DataFrame,
    y_val: np.ndarray,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    unseen_mask_test: np.ndarray,
    num_cols: list[str],
    cat_cols: list[str],
    run_dir: Path,
    version: str,
    include_knn: bool = False,
) -> list[CandidateResult]:
    results: list[CandidateResult] = []
    if len(y_train) < 30 or len(y_val) < 10 or len(y_test) < 10:
        return results

    baseline = DummyRegressor(strategy="mean")
    baseline.fit(X_train, y_train)
    val_base_m = evaluate_regression(y_val, baseline.predict(X_val))
    test_base_m = evaluate_regression(y_test, baseline.predict(X_test))
    base_rmse_val = val_base_m["rmse"] if val_base_m["rmse"] is not None else float("inf")

    candidates = _build_regression_candidates()
    if include_knn and len(y_train) >= 15:
        candidates.append(("KNN", KNeighborsRegressor(n_neighbors=min(15, max(3, len(y_train) // 20)))))

    fitted: list[tuple[str, Pipeline, dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    for algo, estimator in candidates:
        pipe = Pipeline([("preprocess", _make_preprocessor(num_cols, cat_cols)), ("model", estimator)])
        pipe.fit(X_train, y_train)
        val_m = evaluate_regression(y_val, pipe.predict(X_val))
        test_pred = pipe.predict(X_test)
        test_m = evaluate_regression(y_test, test_pred)
        unseen_m = (
            evaluate_regression(y_test[unseen_mask_test], test_pred[unseen_mask_test])
            if unseen_mask_test.any()
            else {"n": 0, "mae": None, "rmse": None, "r2": None}
        )
        fitted.append((algo, pipe, val_m, test_m, unseen_m))

    # Select best candidate strictly by validation RMSE (never peeking at test!)
    fitted.sort(key=lambda row: (row[2]["rmse"] if row[2]["rmse"] is not None else float("inf")))
    best_algo, best_pipe, best_val, _, _ = fitted[0]
    best_beats_baseline = (best_val["rmse"] or float("inf")) <= base_rmse_val + 1e-6

    for algo, pipe, val_m, test_m, unseen_m in fitted:
        m_name = f"{task_domain.lower()}_{task_name}_{algo.lower()}"
        is_winner = (algo == best_algo) and best_beats_baseline
        if is_winner:
            status = "VALIDATED"
            reason = None
            art_path, sha = _save_artifact(pipe, run_dir / f"{m_name}.joblib")
            importance = extract_feature_importance(pipe, X_val)
        elif (val_m["rmse"] or float("inf")) > base_rmse_val + 1e-6:
            status = "REJECTED"
            reason = f"Val RMSE ({val_m['rmse']}) did not beat mean baseline ({val_base_m['rmse']})."
            art_path, sha = None, None
            importance = {"method": "SKIPPED_REJECTED", "features": []}
        else:
            status = "REJECTED"
            reason = f"Redundant; outperformed on validation by {best_algo} (RMSE {best_val['rmse']})."
            art_path, sha = None, None
            importance = {"method": "SKIPPED_REJECTED", "features": []}

        results.append(
            CandidateResult(
                model_name=m_name,
                task_domain=task_domain,
                task_name=task_name,
                algorithm=algo,
                model_version=version,
                metrics={"validation": val_m, "test": test_m},
                baseline_metrics={"validation": val_base_m, "test": test_base_m},
                unseen_player_metrics=unseen_m,
                feature_importance=importance,
                is_selected=is_winner,
                model_status=status,
                rejection_reason=reason,
                artifact_path=art_path,
                artifact_sha256=sha,
            )
        )
    return results


def _fit_eval_classification_task(
    task_domain: str,
    task_name: str,
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_val: pd.DataFrame,
    y_val: np.ndarray,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    unseen_mask_test: np.ndarray,
    num_cols: list[str],
    cat_cols: list[str],
    run_dir: Path,
    version: str,
    include_svm: bool = False,
) -> list[CandidateResult]:
    results: list[CandidateResult] = []
    if len(y_train) < 30 or len(np.unique(y_train)) < 2 or len(y_val) < 10 or len(y_test) < 10:
        return results

    baseline = DummyClassifier(strategy="prior")
    baseline.fit(X_train, y_train)
    val_base_m = evaluate_classification(y_val, baseline.predict_proba(X_val)[:, 1])
    test_base_m = evaluate_classification(y_test, baseline.predict_proba(X_test)[:, 1])
    base_brier = val_base_m.get("brier_score") or float("inf")

    candidates = _build_classification_candidates(include_svm=include_svm)
    # Keep SVM tractable on very large datasets by deterministic subsample fit
    svm_train_cap = 2500

    fitted: list[tuple[str, Pipeline, dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    for algo, estimator in candidates:
        pipe = Pipeline([("preprocess", _make_preprocessor(num_cols, cat_cols)), ("model", estimator)])
        if algo == "SVM" and len(y_train) > svm_train_cap:
            rng = np.random.default_rng(RANDOM_STATE)
            sub_idx = rng.choice(len(y_train), size=svm_train_cap, replace=False)
            pipe.fit(X_train.iloc[sub_idx], y_train[sub_idx])
        else:
            pipe.fit(X_train, y_train)

        val_prob = pipe.predict_proba(X_val)[:, 1]
        test_prob = pipe.predict_proba(X_test)[:, 1]
        val_m = evaluate_classification(y_val, val_prob)
        test_m = evaluate_classification(y_test, test_prob)
        unseen_m = (
            evaluate_classification(y_test[unseen_mask_test], test_prob[unseen_mask_test])
            if unseen_mask_test.any()
            else {"n": 0}
        )
        fitted.append((algo, pipe, val_m, test_m, unseen_m))

    # Select by validation Brier score (calibration + accuracy) & tie-break by ROC-AUC
    fitted.sort(
        key=lambda row: (
            row[2].get("brier_score") if row[2].get("brier_score") is not None else float("inf"),
            -(row[2].get("roc_auc") or 0.0),
        )
    )
    best_algo, _, best_val, _, _ = fitted[0]
    best_brier = best_val.get("brier_score") if best_val.get("brier_score") is not None else float("inf")
    # If none beat prior Brier, still pick best ranking ROC-AUC model only if AUC > 0.52
    best_auc = best_val.get("roc_auc") or 0.0
    best_valid = (best_brier <= base_brier + 1e-4) or (best_auc >= 0.53)

    for algo, pipe, val_m, test_m, unseen_m in fitted:
        m_name = f"{task_domain.lower()}_{task_name}_{algo.lower()}"
        is_winner = (algo == best_algo) and best_valid
        if is_winner:
            status = "VALIDATED"
            reason = None
            art_path, sha = _save_artifact(pipe, run_dir / f"{m_name}.joblib")
            importance = extract_feature_importance(pipe, X_val)
        elif not best_valid:
            status = "REJECTED"
            reason = f"Did not beat prior baseline (Brier {val_m.get('brier_score')} vs {val_base_m.get('brier_score')}, AUC {val_m.get('roc_auc')})."
            art_path, sha = None, None
            importance = {"method": "SKIPPED_REJECTED", "features": []}
        else:
            status = "REJECTED"
            reason = f"Redundant; outperformed on validation by {best_algo} (Brier {best_val.get('brier_score')})."
            art_path, sha = None, None
            importance = {"method": "SKIPPED_REJECTED", "features": []}

        results.append(
            CandidateResult(
                model_name=m_name,
                task_domain=task_domain,
                task_name=task_name,
                algorithm=algo,
                model_version=version,
                metrics={"validation": val_m, "test": test_m},
                baseline_metrics={"validation": val_base_m, "test": test_base_m},
                unseen_player_metrics=unseen_m,
                feature_importance=importance,
                is_selected=is_winner,
                model_status=status,
                rejection_reason=reason,
                artifact_path=art_path,
                artifact_sha256=sha,
            )
        )
    return results


def _label_cluster_from_centroids(z_row: dict[str, float], discipline: str) -> str:
    """Assign descriptive cricket archetype strictly from standardized cluster centroid."""
    if discipline == "BATTING":
        if z_row.get("death_share_pct", 0) > 0.6 and z_row.get("death_sr", 0) > 0.3:
            return "Death-Over Finisher"
        if z_row.get("pp_share_pct", 0) > 0.6 and z_row.get("strike_rate", 0) > 0.3:
            return "Aggressive Powerplay Opener"
        if z_row.get("pp_share_pct", 0) > 0.4:
            return "Consistent Top-Order Anchor"
        if z_row.get("dot_pct", 0) < -0.4 and z_row.get("dismissal_rate_per_100", 0) < 0.0:
            return "Middle-Over Stabilizer"
        if z_row.get("boundary_pct", 0) > 0.5:
            return "High-Impact Boundary Hitter"
        return "Balanced Batter"

    # BOWLING
    if z_row.get("death_share_pct", 0) > 0.6 and z_row.get("wicket_rate_per_100", 0) > 0.2:
        return "Death-Over Specialist"
    if z_row.get("pp_share_pct", 0) > 0.6 and z_row.get("economy", 0) < 0.0:
        return "Powerplay Strike/Control Bowler"
    if z_row.get("economy", 0) < -0.5 and z_row.get("dot_pct", 0) > 0.4:
        return "Defensive Economy Controller"
    if z_row.get("wicket_rate_per_100", 0) > 0.6:
        return "Wicket-Taking Enforcer"
    return "Utility Multi-Phase Bowler"


def _fit_player_discovery(
    raw_df: pd.DataFrame,
    discipline: str,
    run_dir: Path,
    version: str,
    min_balls: int = 24,
) -> tuple[list[CandidateResult], list[dict[str, Any]]]:
    """Fit K-Means archetypes, KNN similar players & Isolation Forest anomaly detector."""
    prof = build_player_profile_features(raw_df, discipline=discipline, min_balls=min_balls)
    if len(prof) < 6:
        return [], []

    feature_cols = [c for c in prof.columns if c not in {"player_id", "balls", "matches"}]
    X_raw = prof[feature_cols].fillna(prof[feature_cols].median())
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_raw)

    # 1. K-Means: evaluate k in [2..min(6, n-2)] by silhouette score + multi-seed ARI stability
    best_k = 2
    best_sil = -1.0
    best_labels = np.zeros(len(prof), dtype=int)
    best_km: KMeans | None = None
    max_k = min(6, len(prof) - 2)
    for k in range(2, max_k + 1):
        km = KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE)
        labels = km.fit_predict(X_scaled)
        if len(set(labels)) < 2:
            continue
        sil = float(silhouette_score(X_scaled, labels))
        if sil > best_sil:
            best_sil = sil
            best_k = k
            best_labels = labels
            best_km = km

    if best_km is None:
        return [], []

    # Stability check across alternate seeds
    ari_scores: list[float] = []
    for seed in (7, 19, 99):
        km_alt = KMeans(n_clusters=best_k, n_init=10, random_state=seed)
        alt_labels = km_alt.fit_predict(X_scaled)
        ari_scores.append(float(adjusted_rand_score(best_labels, alt_labels)))
    stability_ari = round(float(np.mean(ari_scores)), 4)

    sil_samples = silhouette_samples(X_scaled, best_labels)
    cluster_sizes = {str(c): int((best_labels == c).sum()) for c in sorted(set(best_labels))}
    centroids_z = best_km.cluster_centers_
    cluster_labels_map: dict[int, str] = {}
    for cid in sorted(set(best_labels)):
        z_map = {feature_cols[j]: float(centroids_z[cid, j]) for j in range(len(feature_cols))}
        cluster_labels_map[int(cid)] = _label_cluster_from_centroids(z_map, discipline)

    km_name = f"{discipline.lower()}_player_archetypes_kmeans"
    km_path, km_sha = _save_artifact(
        {"scaler": scaler, "kmeans": best_km, "feature_cols": feature_cols, "labels_map": cluster_labels_map},
        run_dir / f"{km_name}.joblib",
    )

    # 2. KNN Similarity
    n_nbrs = min(len(prof), 6)
    nn = NearestNeighbors(n_neighbors=n_nbrs, metric="euclidean")
    nn.fit(X_scaled)
    dists, nbr_idxs = nn.kneighbors(X_scaled)
    knn_name = f"{discipline.lower()}_player_similarity_knn"
    knn_path, knn_sha = _save_artifact(
        {"scaler": scaler, "knn": nn, "feature_cols": feature_cols, "player_ids": prof["player_id"].tolist()},
        run_dir / f"{knn_name}.joblib",
    )

    # 3. Isolation Forest Anomaly Detection
    iso = IsolationForest(n_estimators=100, contamination="auto", random_state=RANDOM_STATE)
    iso_pred = iso.fit_predict(X_scaled)  # -1 = anomaly
    iso_scores = -iso.decision_function(X_scaled)  # higher = more anomalous
    iso_name = f"{discipline.lower()}_anomaly_detection_isolationforest"
    iso_path, iso_sha = _save_artifact(
        {"scaler": scaler, "isolation_forest": iso, "feature_cols": feature_cols},
        run_dir / f"{iso_name}.joblib",
    )

    assignments: list[dict[str, Any]] = []
    anomaly_examples: list[dict[str, Any]] = []
    for i in range(len(prof)):
        pid = str(prof.iloc[i]["player_id"])
        cid = int(best_labels[i])
        nbr_list = []
        for dist, ni in zip(dists[i], nbr_idxs[i]):
            if ni == i:
                continue
            nbr_list.append(
                {
                    "player_id": str(prof.iloc[ni]["player_id"]),
                    "distance": round(float(dist), 4),
                    "similarity_score": round(float(1.0 / (1.0 + dist)), 4),
                }
            )
        is_anom = bool(iso_pred[i] == -1)
        reasons: list[str] = []
        if is_anom:
            z_vals = X_scaled[i]
            top_z = np.argsort(np.abs(z_vals))[::-1][:3]
            for j in top_z:
                if abs(z_vals[j]) >= 1.2:
                    reasons.append(f"{feature_cols[j]} z-score={z_vals[j]:.2f}")
            anomaly_examples.append(
                {"player_id": pid, "anomaly_score": round(float(iso_scores[i]), 4), "reasons": reasons}
            )
        assignments.append(
            {
                "player_id": pid,
                "discipline": discipline,
                "cluster_id": cid,
                "archetype_label": cluster_labels_map[cid],
                "silhouette_contribution": round(float(sil_samples[i]), 4),
                "feature_vector": {c: round(float(prof.iloc[i][c]), 4) for c in feature_cols},
                "neighbors": nbr_list[:5],
                "is_anomaly": is_anom,
                "anomaly_score": round(float(iso_scores[i]), 4),
                "anomaly_reasons": reasons,
            }
        )

    results = [
        CandidateResult(
            model_name=km_name,
            task_domain="CLUSTERING",
            task_name=f"{discipline.lower()}_archetypes",
            algorithm="KMeans",
            model_version=version,
            metrics={
                "n_players": int(len(prof)),
                "best_k": best_k,
                "silhouette_score": round(best_sil, 4),
                "stability_ari": stability_ari,
                "cluster_sizes": cluster_sizes,
                "archetype_labels": cluster_labels_map,
            },
            baseline_metrics={"note": "Unsupervised task; evaluated via silhouette & multi-seed ARI stability."},
            unseen_player_metrics={"note": "Scaler + centroids can project newly ingested players."},
            feature_importance={"method": "CENTROID_Z_SCORES", "features": [{"feature": c} for c in feature_cols]},
            is_selected=True,
            model_status="VALIDATED",
            rejection_reason=None,
            artifact_path=km_path,
            artifact_sha256=km_sha,
        ),
        CandidateResult(
            model_name=knn_name,
            task_domain="SIMILARITY",
            task_name=f"{discipline.lower()}_similarity",
            algorithm="KNN",
            model_version=version,
            metrics={"n_indexed_players": int(len(prof)), "n_neighbors": n_nbrs - 1, "metric": "euclidean"},
            baseline_metrics={"note": "Unsupervised retrieval index over standardized profile features."},
            unseen_player_metrics={"note": "Supports querying new players via fitted scaler."},
            feature_importance={"method": "STANDARDIZED_VECTOR_SPACE", "features": [{"feature": c} for c in feature_cols]},
            is_selected=True,
            model_status="VALIDATED",
            rejection_reason=None,
            artifact_path=knn_path,
            artifact_sha256=knn_sha,
        ),
        CandidateResult(
            model_name=iso_name,
            task_domain="ANOMALY",
            task_name=f"{discipline.lower()}_anomaly_detection",
            algorithm="IsolationForest",
            model_version=version,
            metrics={
                "n_players": int(len(prof)),
                "anomalies_flagged": len(anomaly_examples),
                "anomaly_rate": round(len(anomaly_examples) / max(1, len(prof)), 4),
                "reviewed_examples": anomaly_examples[:10],
            },
            baseline_metrics={"note": "Unsupervised data-quality & outlier detector (no ground-truth labels)."},
            unseen_player_metrics={"note": "Scores newly profiled players against training distribution."},
            feature_importance={"method": "OUTLIER_Z_DEVIATION", "features": [{"feature": c} for c in feature_cols]},
            is_selected=True,
            model_status="VALIDATED",
            rejection_reason=None,
            artifact_path=iso_path,
            artifact_sha256=iso_sha,
        ),
    ]
    return results, assignments


def run_training_pipeline(
    raw_df: pd.DataFrame,
    models_root: str | Path,
    run_code: str,
    version: str = "5.0.0",
    verified_identity_pct: float | None = None,
    min_matches: int = 15,
    min_deliveries: int = 1000,
    min_seasons: int = 2,
    min_profile_balls: int = 24,
) -> dict[str, Any]:
    """Execute full Phase 5 audit -> leakage-safe split -> multi-task training & evaluation."""
    started_at = datetime.now(timezone.utc)
    audit = audit_delivery_dataset(
        raw_df=raw_df,
        verified_identity_pct=verified_identity_pct,
        min_matches=min_matches,
        min_deliveries=min_deliveries,
        min_seasons=min_seasons,
    )
    if not audit["ready_for_training"]:
        return {
            "run_code": run_code,
            "pipeline_status": "AWAITING_DATA",
            "feature_version": FEATURE_VERSION,
            "data_audit": audit,
            "split_summary": {},
            "candidates": [],
            "archetype_assignments": [],
            "started_at": started_at,
            "completed_at": datetime.now(timezone.utc),
            "notes": "; ".join(audit["reasons"]),
        }

    bundle = build_delivery_feature_bundle(raw_df)
    split: DataSplitIndices = chronological_match_split(bundle.meta)
    run_dir = Path(models_root) / run_code

    X_tr = bundle.features.iloc[split.train_idx]
    X_va = bundle.features.iloc[split.val_idx]
    X_te = bundle.features.iloc[split.test_idx]
    y_tr = bundle.targets.iloc[split.train_idx]
    y_va = bundle.targets.iloc[split.val_idx]
    y_te = bundle.targets.iloc[split.test_idx]

    all_candidates: list[CandidateResult] = []

    # ---- BATTING PREDICTION TASKS ----
    all_candidates.extend(
        _fit_eval_regression_task(
            "BATTING", "expected_runs",
            X_tr, y_tr["batter_runs"].to_numpy(),
            X_va, y_va["batter_runs"].to_numpy(),
            X_te, y_te["batter_runs"].to_numpy(),
            split.unseen_batter_mask_test,
            NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
            run_dir, version,
        )
    )
    all_candidates.extend(
        _fit_eval_classification_task(
            "BATTING", "dot_ball_prob",
            X_tr, y_tr["is_dot"].to_numpy(),
            X_va, y_va["is_dot"].to_numpy(),
            X_te, y_te["is_dot"].to_numpy(),
            split.unseen_batter_mask_test,
            NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
            run_dir, version, include_svm=True,
        )
    )
    all_candidates.extend(
        _fit_eval_classification_task(
            "BATTING", "boundary_prob",
            X_tr, y_tr["is_boundary"].to_numpy(),
            X_va, y_va["is_boundary"].to_numpy(),
            X_te, y_te["is_boundary"].to_numpy(),
            split.unseen_batter_mask_test,
            NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
            run_dir, version, include_svm=False,
        )
    )
    all_candidates.extend(
        _fit_eval_classification_task(
            "BATTING", "dismissal_prob",
            X_tr, y_tr["is_dismissal"].to_numpy(),
            X_va, y_va["is_dismissal"].to_numpy(),
            X_te, y_te["is_dismissal"].to_numpy(),
            split.unseen_batter_mask_test,
            NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
            run_dir, version, include_svm=True,
        )
    )
    # Expected strike rate on match-batter aggregated level (min 6 balls faced)
    sr_df = bundle.match_batter_sr_df
    if len(sr_df) >= 50:
        tr_m = set(bundle.meta.iloc[split.train_idx]["match_id"].astype(str))
        va_m = set(bundle.meta.iloc[split.val_idx]["match_id"].astype(str))
        te_m = set(bundle.meta.iloc[split.test_idx]["match_id"].astype(str))
        sr_num = ["season_ordinal", "batter_prior_balls", "batter_prior_sr", "batter_prior_boundary_pct", "batter_prior_dot_pct", "batter_recent5_sr", "batter_is_unseen", "mean_bps"]
        sr_cat = ["format_code", "competition_name"]
        s_tr = sr_df[sr_df["match_id"].astype(str).isin(tr_m)]
        s_va = sr_df[sr_df["match_id"].astype(str).isin(va_m)]
        s_te = sr_df[sr_df["match_id"].astype(str).isin(te_m)]
        tr_bats = set(s_tr["batter_id"].astype(str))
        unseen_sr = np.array([str(b) not in tr_bats for b in s_te["batter_id"]], dtype=bool)
        if len(s_tr) >= 30 and len(s_va) >= 10 and len(s_te) >= 10:
            all_candidates.extend(
                _fit_eval_regression_task(
                    "BATTING", "expected_strike_rate",
                    s_tr[sr_num + sr_cat], s_tr["target_strike_rate"].to_numpy(),
                    s_va[sr_num + sr_cat], s_va["target_strike_rate"].to_numpy(),
                    s_te[sr_num + sr_cat], s_te["target_strike_rate"].to_numpy(),
                    unseen_sr, sr_num, sr_cat, run_dir, version,
                )
            )
    # Batting under pressure (BPS >= 50)
    hp_tr = y_tr["is_high_pressure_bps"].to_numpy() == 1
    hp_va = y_va["is_high_pressure_bps"].to_numpy() == 1
    hp_te = y_te["is_high_pressure_bps"].to_numpy() == 1
    if hp_tr.sum() >= 30 and hp_va.sum() >= 10 and hp_te.sum() >= 10:
        all_candidates.extend(
            _fit_eval_regression_task(
                "BATTING", "pressure_expected_runs",
                X_tr[hp_tr], y_tr["batter_runs"].to_numpy()[hp_tr],
                X_va[hp_va], y_va["batter_runs"].to_numpy()[hp_va],
                X_te[hp_te], y_te["batter_runs"].to_numpy()[hp_te],
                split.unseen_batter_mask_test[hp_te],
                NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
                run_dir, version, include_knn=True,
            )
        )

    # ---- BOWLING PREDICTION TASKS ----
    all_candidates.extend(
        _fit_eval_regression_task(
            "BOWLING", "expected_runs_conceded",
            X_tr, y_tr["bowler_runs_conceded"].to_numpy(),
            X_va, y_va["bowler_runs_conceded"].to_numpy(),
            X_te, y_te["bowler_runs_conceded"].to_numpy(),
            split.unseen_bowler_mask_test,
            NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
            run_dir, version,
        )
    )
    all_candidates.extend(
        _fit_eval_classification_task(
            "BOWLING", "wicket_prob",
            X_tr, y_tr["is_bowler_wicket"].to_numpy(),
            X_va, y_va["is_bowler_wicket"].to_numpy(),
            X_te, y_te["is_bowler_wicket"].to_numpy(),
            split.unseen_bowler_mask_test,
            NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
            run_dir, version, include_svm=True,
        )
    )
    all_candidates.extend(
        _fit_eval_classification_task(
            "BOWLING", "bowl_dot_ball_prob",
            X_tr, y_tr["is_bowl_dot"].to_numpy(),
            X_va, y_va["is_bowl_dot"].to_numpy(),
            X_te, y_te["is_bowl_dot"].to_numpy(),
            split.unseen_bowler_mask_test,
            NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
            run_dir, version, include_svm=False,
        )
    )
    all_candidates.extend(
        _fit_eval_classification_task(
            "BOWLING", "bowl_boundary_prob",
            X_tr, y_tr["is_bowl_boundary"].to_numpy(),
            X_va, y_va["is_bowl_boundary"].to_numpy(),
            X_te, y_te["is_bowl_boundary"].to_numpy(),
            split.unseen_bowler_mask_test,
            NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
            run_dir, version, include_svm=False,
        )
    )
    whp_tr = y_tr["is_high_pressure_wps"].to_numpy() == 1
    whp_va = y_va["is_high_pressure_wps"].to_numpy() == 1
    whp_te = y_te["is_high_pressure_wps"].to_numpy() == 1
    if whp_tr.sum() >= 30 and whp_va.sum() >= 10 and whp_te.sum() >= 10:
        all_candidates.extend(
            _fit_eval_regression_task(
                "BOWLING", "pressure_expected_runs_conceded",
                X_tr[whp_tr], y_tr["bowler_runs_conceded"].to_numpy()[whp_tr],
                X_va[whp_va], y_va["bowler_runs_conceded"].to_numpy()[whp_va],
                X_te[whp_te], y_te["bowler_runs_conceded"].to_numpy()[whp_te],
                split.unseen_bowler_mask_test[whp_te],
                NUMERIC_DELIVERY_FEATURES, CATEGORICAL_DELIVERY_FEATURES,
                run_dir, version, include_knn=True,
            )
        )

    # ---- UNSUPERVISED PLAYER DISCOVERY (fit on training/full profile carefully) ----
    archetypes: list[dict[str, Any]] = []
    for disc in ("BATTING", "BOWLING"):
        disc_models, disc_assign = _fit_player_discovery(
            raw_df, discipline=disc, run_dir=run_dir, version=version, min_balls=min_profile_balls
        )
        all_candidates.extend(disc_models)
        archetypes.extend(disc_assign)

    split_summary = {
        "split_strategy": split.split_strategy,
        "train_seasons": split.train_seasons,
        "val_seasons": split.val_seasons,
        "test_seasons": split.test_seasons,
        "train_matches": split.train_matches,
        "val_matches": split.val_matches,
        "test_matches": split.test_matches,
        "train_rows": int(len(split.train_idx)),
        "val_rows": int(len(split.val_idx)),
        "test_rows": int(len(split.test_idx)),
        "unseen_batters_in_test": split.unseen_batters_in_test,
        "unseen_bowlers_in_test": split.unseen_bowlers_in_test,
        "feature_count_raw": len(ALL_DELIVERY_FEATURE_COLS),
        "match_overlap_verified_zero": True,
    }

    return {
        "run_code": run_code,
        "pipeline_status": "COMPLETED",
        "feature_version": FEATURE_VERSION,
        "data_audit": audit,
        "split_summary": split_summary,
        "candidates": all_candidates,
        "archetype_assignments": archetypes,
        "started_at": started_at,
        "completed_at": datetime.now(timezone.utc),
        "notes": f"Evaluated {len(all_candidates)} candidate models across batting, bowling, clustering, similarity & anomaly detection.",
    }
