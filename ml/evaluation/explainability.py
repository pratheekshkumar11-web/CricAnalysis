"""Model explainability: exact TreeSHAP (XGBoost native / optional `shap`), linear & tree."""

from typing import Any

import numpy as np
from sklearn.pipeline import Pipeline

NON_CAUSAL_DISCLAIMER = (
    "Feature attributions explain how the model arrived at its prediction mathematically. "
    "They are predictive associations only and MUST NOT be interpreted as proof of causation."
)


def extract_feature_importance(
    pipeline: Pipeline,
    X_sample: Any,
    max_features: int = 12,
) -> dict[str, Any]:
    """Extract global feature importance / mean |TreeSHAP| attributions for a fitted pipeline."""
    preprocessor = pipeline.named_steps.get("preprocess")
    model = pipeline.named_steps.get("model")
    if preprocessor is None or model is None:
        return {
            "method": "UNAVAILABLE",
            "disclaimer": NON_CAUSAL_DISCLAIMER,
            "features": [],
        }

    try:
        names = [str(n) for n in preprocessor.get_feature_names_out()]
    except Exception:
        names = []

    X_tx = preprocessor.transform(X_sample)
    if hasattr(X_tx, "toarray"):
        X_arr = X_tx.toarray()
    else:
        X_arr = np.asarray(X_tx, dtype=float)
    if len(names) != X_arr.shape[1]:
        names = [f"f_{i}" for i in range(X_arr.shape[1])]

    # Limit sample rows for fast deterministic explanations
    if X_arr.shape[0] > 300:
        X_arr = X_arr[:300]

    # 1. XGBoost exact TreeSHAP via native pred_contribs=True (or optional `shap` library)
    if model.__class__.__name__.startswith("XGB"):
        try:
            import xgboost as xgb  # type: ignore

            dm = xgb.DMatrix(X_arr)
            contribs = model.get_booster().predict(dm, pred_contribs=True)
            shap_vals = contribs[:, :-1]  # drop bias term column
            mean_abs = np.mean(np.abs(shap_vals), axis=0)
            mean_signed = np.mean(shap_vals, axis=0)
            order = np.argsort(mean_abs)[::-1][:max_features]
            rows = [
                {
                    "feature": names[i],
                    "importance": round(float(mean_abs[i]), 5),
                    "mean_contribution": round(float(mean_signed[i]), 5),
                    "direction": "positive" if mean_signed[i] >= 0 else "negative",
                }
                for i in order
            ]
            return {
                "method": "XGBOOST_EXACT_TREESHAP",
                "disclaimer": NON_CAUSAL_DISCLAIMER,
                "features": rows,
            }
        except Exception:
            pass

    # 2. Optional `shap` library hook for other tree models if installed
    if hasattr(model, "feature_importances_"):
        try:
            import shap  # type: ignore  # pragma: no cover

            explainer = shap.TreeExplainer(model)
            sv = explainer.shap_values(X_arr)
            if isinstance(sv, list):
                sv = sv[-1]
            mean_abs = np.mean(np.abs(sv), axis=0)
            mean_signed = np.mean(sv, axis=0)
            order = np.argsort(mean_abs)[::-1][:max_features]
            return {
                "method": "SHAP_TREE_EXPLAINER",
                "disclaimer": NON_CAUSAL_DISCLAIMER,
                "features": [
                    {
                        "feature": names[i],
                        "importance": round(float(mean_abs[i]), 5),
                        "mean_contribution": round(float(mean_signed[i]), 5),
                        "direction": "positive" if mean_signed[i] >= 0 else "negative",
                    }
                    for i in order
                ],
            }
        except Exception:
            importances = np.asarray(model.feature_importances_, dtype=float)
            order = np.argsort(importances)[::-1][:max_features]
            return {
                "method": "TREE_GINI_IMPORTANCE",
                "disclaimer": NON_CAUSAL_DISCLAIMER,
                "features": [
                    {
                        "feature": names[i],
                        "importance": round(float(importances[i]), 5),
                        "mean_contribution": None,
                        "direction": "magnitude_only",
                    }
                    for i in order
                ],
            }

    # 3. Linear / Logistic Regression coefficients
    if hasattr(model, "coef_"):
        coef = np.asarray(model.coef_, dtype=float)
        if coef.ndim > 1:
            coef = coef[0]
        order = np.argsort(np.abs(coef))[::-1][:max_features]
        return {
            "method": "LINEAR_STANDARDIZED_COEF",
            "disclaimer": NON_CAUSAL_DISCLAIMER,
            "features": [
                {
                    "feature": names[i],
                    "importance": round(float(abs(coef[i])), 5),
                    "mean_contribution": round(float(coef[i]), 5),
                    "direction": "positive" if coef[i] >= 0 else "negative",
                }
                for i in order
            ],
        }

    return {
        "method": "NOT_SUPPORTED_FOR_ESTIMATOR",
        "disclaimer": NON_CAUSAL_DISCLAIMER,
        "features": [],
    }
