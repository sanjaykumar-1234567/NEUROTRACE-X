from collections import defaultdict
import json
from datetime import datetime, timezone
import numpy as np
import xgboost as xgb
from sqlalchemy.orm import Session

from ..models import Concept, ModelExperiment, QuestionAttempt
from .ml_metrics import compute_binary_metrics

MIN_ATTEMPTS_FOR_DIFFICULTY_MODEL = 30


def _fit_logistic_regression(X: np.ndarray, y: np.ndarray, lr: float = 0.2, steps: int = 400, l2: float = 0.05):
    """Reproducible L2-regularized Logistic Regression via gradient descent."""
    n, d = X.shape
    w = np.zeros(d, dtype=np.float64)
    b = 0.0
    for _ in range(steps):
        z = np.clip(X @ w + b, -20.0, 20.0)
        p = 1.0 / (1.0 + np.exp(-z))
        err = p - y
        grad_w = (X.T @ err) / n + l2 * w
        grad_b = float(np.mean(err))
        w -= lr * grad_w
        b -= lr * grad_b
    return w, b


def _predict_logistic_regression(X: np.ndarray, w: np.ndarray, b: float) -> np.ndarray:
    z = np.clip(X @ w + b, -20.0, 20.0)
    return 1.0 / (1.0 + np.exp(-z))


def run_difficulty_prediction(db: Session, seed: int = 42) -> dict:
    """
    Compare Logistic Regression vs XGBoost predicting P(incorrect_response) using strictly causal (prior-only) features.
    Prevents target leakage by computing question and learner statistics only from attempts before the current attempt.
    """
    rows = (
        db.query(QuestionAttempt, Concept)
        .join(Concept, QuestionAttempt.concept_id == Concept.id)
        .order_by(QuestionAttempt.created_at.asc(), QuestionAttempt.id.asc())
        .all()
    )

    target_definition = "Binary target y = 1 if response is incorrect, 0 if correct (predicted probability of error)."

    if len(rows) < MIN_ATTEMPTS_FOR_DIFFICULTY_MODEL:
        return {
            "status": "insufficient_data",
            "target_definition": target_definition,
            "sample_size": len(rows),
            "minimum_required": MIN_ATTEMPTS_FOR_DIFFICULTY_MODEL,
            "notes": (
                f"Only {len(rows)} historical attempts available; at least {MIN_ATTEMPTS_FOR_DIFFICULTY_MODEL} "
                "chronological attempts are required to train and evaluate difficulty models without overfitting."
            ),
            "models": [],
            "question_difficulty_estimates": [],
        }

    # Build strictly causal features (no target leakage!)
    q_prior_total: dict[int, int] = defaultdict(int)
    q_prior_wrong: dict[int, int] = defaultdict(int)
    q_prior_rt: dict[int, list[float]] = defaultdict(list)
    u_prior_total: dict[int, int] = defaultdict(int)
    u_prior_correct: dict[int, int] = defaultdict(int)

    feature_names = [
        "concept_difficulty_tier",
        "q_prior_error_rate",
        "q_prior_attempts",
        "q_prior_mean_rt_sec",
        "learner_prior_accuracy",
        "learner_prior_attempts",
    ]
    X_list = []
    y_list = []

    for att, concept in rows:
        qt = q_prior_total[att.question_id]
        qw = q_prior_wrong[att.question_id]
        q_err = (qw / qt) if qt > 0 else 0.5
        q_rt = float(np.mean(q_prior_rt[att.question_id])) / 1000.0 if qt > 0 else 15.0

        ut = u_prior_total[att.user_id]
        uc = u_prior_correct[att.user_id]
        u_acc = (uc / ut) if ut > 0 else 0.5

        X_list.append([
            float(concept.difficulty_level),
            q_err,
            float(qt),
            q_rt,
            u_acc,
            float(ut),
        ])
        y_list.append(0 if att.is_correct else 1)

        # Update causal priors AFTER extracting features
        q_prior_total[att.question_id] += 1
        if not att.is_correct:
            q_prior_wrong[att.question_id] += 1
        q_prior_rt[att.question_id].append(float(att.response_duration_ms))
        u_prior_total[att.user_id] += 1
        if att.is_correct:
            u_prior_correct[att.user_id] += 1

    X = np.asarray(X_list, dtype=np.float64)
    y = np.asarray(y_list, dtype=np.float64)

    split_idx = int(0.75 * len(X))
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]

    # Standardize using train stats only
    mean = X_train.mean(axis=0)
    std = np.where(X_train.std(axis=0) < 1e-6, 1.0, X_train.std(axis=0))
    X_train_norm = (X_train - mean) / std
    X_test_norm = (X_test - mean) / std

    # 1. Logistic Regression baseline
    w, b = _fit_logistic_regression(X_train_norm, y_train)
    lr_probs = _predict_logistic_regression(X_test_norm, w, b)
    lr_metrics = compute_binary_metrics(y_test.astype(int), lr_probs)
    lr_importance = [
        {"feature": name, "importance": round(float(abs(coef)), 4)}
        for name, coef in zip(feature_names, w)
    ]
    lr_importance.sort(key=lambda x: x["importance"], reverse=True)

    # 2. XGBoost classifier (using native xgb.DMatrix + xgb.train so it has zero sklearn DLL dependency)
    dtrain = xgb.DMatrix(X_train, label=y_train, feature_names=feature_names)
    dtest = xgb.DMatrix(X_test, label=y_test, feature_names=feature_names)
    booster = xgb.train(
        {
            "objective": "binary:logistic",
            "eval_metric": "logloss",
            "max_depth": 3,
            "eta": 0.1,
            "seed": seed,
        },
        dtrain,
        num_boost_round=40,
    )
    xgb_probs = booster.predict(dtest)
    xgb_metrics = compute_binary_metrics(y_test.astype(int), xgb_probs)
    raw_gains = booster.get_score(importance_type="gain")
    total_gain = sum(raw_gains.values()) or 1.0
    xgb_importance = [
        {"feature": name, "importance": round(float(raw_gains.get(name, 0.0) / total_gain), 4)}
        for name in feature_names
    ]
    xgb_importance.sort(key=lambda x: x["importance"], reverse=True)

    # Persist experiment records
    for name, family, metrics in [
        ("logreg_difficulty_baseline", "logreg_difficulty", lr_metrics),
        ("xgb_difficulty_classifier", "xgb_difficulty", xgb_metrics),
    ]:
        db.add(
            ModelExperiment(
                model_name=name,
                model_family=family,
                model_version="1.0.0",
                dataset_name="neurotrace_learn_causal_attempts",
                sample_size=len(y_test),
                split_strategy="chronological_75_25",
                status="trained",
                metrics_json=json.dumps(metrics),
                evaluated_at=datetime.now(timezone.utc),
            )
        )
    db.commit()

    return {
        "status": "trained",
        "target_definition": target_definition,
        "sample_size": len(rows),
        "train_size": len(y_train),
        "test_size": len(y_test),
        "class_balance": {
            "train_error_rate": round(float(np.mean(y_train)), 4),
            "test_error_rate": round(float(np.mean(y_test)), 4),
            "test_positive_errors": int(np.sum(y_test == 1)),
            "test_negative_correct": int(np.sum(y_test == 0)),
        },
        "leakage_check": "Strictly causal prior-only features computed before each attempt; standardization fit on train split only.",
        "split_strategy": "chronological_75_25_causal_features",
        "models": [
            {
                "model_name": "Logistic Regression Baseline",
                "metrics": lr_metrics,
                "feature_importance": lr_importance,
            },
            {
                "model_name": "XGBoost Classifier",
                "metrics": xgb_metrics,
                "feature_importance": xgb_importance,
            },
        ],
    }
