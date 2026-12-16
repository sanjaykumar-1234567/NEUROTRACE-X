"""Logistic Regression vs XGBoost response correctness prediction on EdNet KT1."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import joblib
import numpy as np
import xgboost as xgb

from app.services.ml_metrics import compute_binary_metrics
from ..config import RESPONSE_ARTIFACTS_DIR
from ..preprocessing.response_features import RESPONSE_FEATURE_NAMES


def _fit_logreg(X: np.ndarray, y: np.ndarray, l2: float = 0.05, lr: float = 0.25, steps: int = 500):
    n, d = X.shape
    w = np.zeros(d, dtype=np.float64)
    b = 0.0
    for _ in range(steps):
        z = np.clip(X @ w + b, -20.0, 20.0)
        p = 1.0 / (1.0 + np.exp(-z))
        err = p - y
        w -= lr * ((X.T @ err) / max(1, n) + l2 * w)
        b -= lr * float(np.mean(err))
    return w, b


def _predict_logreg(X: np.ndarray, w: np.ndarray, b: float) -> np.ndarray:
    z = np.clip(X @ w + b, -20.0, 20.0)
    return 1.0 / (1.0 + np.exp(-z))


def train_and_evaluate_response_models(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
    seed: int = 42,
    artifacts_dir: Path = RESPONSE_ARTIFACTS_DIR,
) -> dict:
    """
    Fit Z-score scaler on X_train only, tune L2 / XGBoost depth on X_val only,
    evaluate both models on held-out X_test, and persist .joblib + .json artifacts.
    """
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    mean = X_train.mean(axis=0)
    std = np.where(X_train.std(axis=0) < 1e-6, 1.0, X_train.std(axis=0))

    X_tr = (X_train - mean) / std
    X_va = (X_val - mean) / std
    X_te = (X_test - mean) / std

    scaler_path = artifacts_dir / "scaler_response.joblib"
    joblib.dump({"mean": mean, "std": std, "feature_names": RESPONSE_FEATURE_NAMES}, scaler_path)

    # 1. Logistic Regression (tune L2 on validation log_loss)
    t0_lr = time.perf_counter()
    best_l2 = 0.05
    best_lr_val_ll = float("inf")
    best_w, best_b = None, 0.0
    for l2 in (0.005, 0.02, 0.05, 0.2):
        w_c, b_c = _fit_logreg(X_tr, y_train.astype(np.float64), l2=l2)
        p_va = _predict_logreg(X_va, w_c, b_c)
        m_va = compute_binary_metrics(y_val, p_va)
        if m_va.get("log_loss", float("inf")) < best_lr_val_ll:
            best_lr_val_ll = m_va["log_loss"]
            best_l2 = l2
            best_w, best_b = w_c, b_c

    p_te_lr = _predict_logreg(X_te, best_w, best_b)
    lr_metrics = compute_binary_metrics(y_test, p_te_lr)
    lr_duration = round(time.perf_counter() - t0_lr, 3)

    abs_w = np.abs(best_w)
    w_sum = float(np.sum(abs_w)) or 1.0
    lr_importance = [
        {"feature": name, "importance": round(float(abs_w[i] / w_sum), 4), "coef": round(float(best_w[i]), 4)}
        for i, name in enumerate(RESPONSE_FEATURE_NAMES)
    ]
    lr_importance.sort(key=lambda x: x["importance"], reverse=True)

    logreg_path = artifacts_dir / "logreg_response.joblib"
    joblib.dump(
        {"weights": best_w, "bias": best_b, "l2": best_l2, "feature_names": RESPONSE_FEATURE_NAMES},
        logreg_path,
    )

    # 2. XGBoost Classifier (native Booster API, no sklearn dependency; tune max_depth on validation log_loss)
    t0_xgb = time.perf_counter()
    dtrain = xgb.DMatrix(X_tr, label=y_train, feature_names=RESPONSE_FEATURE_NAMES)
    dval = xgb.DMatrix(X_va, label=y_val, feature_names=RESPONSE_FEATURE_NAMES)
    dtest = xgb.DMatrix(X_te, label=y_test, feature_names=RESPONSE_FEATURE_NAMES)

    best_depth = 3
    best_xgb_val_ll = float("inf")
    best_xgb: xgb.Booster | None = None
    for depth in (3, 4, 5):
        params = {
            "objective": "binary:logistic",
            "eval_metric": "logloss",
            "max_depth": depth,
            "eta": 0.08,
            "subsample": 0.85,
            "colsample_bytree": 0.85,
            "seed": seed,
            "nthread": 2,
        }
        booster = xgb.train(params, dtrain, num_boost_round=120)
        p_va_xgb = booster.predict(dval)
        m_va_xgb = compute_binary_metrics(y_val, p_va_xgb)
        if m_va_xgb.get("log_loss", float("inf")) < best_xgb_val_ll:
            best_xgb_val_ll = m_va_xgb["log_loss"]
            best_depth = depth
            best_xgb = booster

    p_te_xgb = best_xgb.predict(dtest)
    xgb_metrics = compute_binary_metrics(y_test, p_te_xgb)
    xgb_duration = round(time.perf_counter() - t0_xgb, 3)

    gain_scores = best_xgb.get_score(importance_type="gain")
    total_gain = sum(gain_scores.values()) or 1.0
    xgb_importance = [
        {"feature": name, "importance": round(float(gain_scores.get(name, 0.0) / total_gain), 4)}
        for name in RESPONSE_FEATURE_NAMES
    ]
    xgb_importance.sort(key=lambda x: x["importance"], reverse=True)

    xgb_path = artifacts_dir / "xgb_response.json"
    best_xgb.save_model(str(xgb_path))

    metadata = {
        "dataset_name": "ednet_kt1_benchmark_subset",
        "target_definition": "Predict P(is_correct = 1) at step t using strictly causal prior features (< t) and training-split item/skill priors.",
        "feature_names": RESPONSE_FEATURE_NAMES,
        "train_samples": int(len(y_train)),
        "val_samples": int(len(y_val)),
        "test_samples": int(len(y_test)),
        "logistic_regression": {
            "model_name": "logreg_response_ednet",
            "model_version": "1.0.0",
            "tuned_l2": best_l2,
            "val_log_loss": round(best_lr_val_ll, 4),
            "training_duration_sec": lr_duration,
            "metrics": lr_metrics,
            "feature_importance": lr_importance,
            "artifact_path": str(logreg_path),
            "artifact_bytes": logreg_path.stat().st_size,
        },
        "xgboost": {
            "model_name": "xgb_response_ednet",
            "model_version": "1.0.0",
            "tuned_max_depth": best_depth,
            "val_log_loss": round(best_xgb_val_ll, 4),
            "training_duration_sec": xgb_duration,
            "metrics": xgb_metrics,
            "feature_importance": xgb_importance,
            "artifact_path": str(xgb_path),
            "artifact_bytes": xgb_path.stat().st_size,
        },
        "scaler_path": str(scaler_path),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    (artifacts_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata
