"""Benchmark BKT parameter fitting (train-only) and held-out evaluation on EdNet KT1."""
from __future__ import annotations

import time
from typing import Dict, List, Tuple

import numpy as np

from app.services.ml_bkt import bkt_step
from app.services.ml_metrics import compute_binary_metrics


def _eval_bkt_sequences(
    sequences: List[List[Tuple[int, int]]],
    p_l0: float,
    p_t: float,
    p_g: float,
    p_s: float,
) -> Tuple[List[int], List[float], List[int]]:
    y_true: List[int] = []
    y_prob: List[float] = []
    steps: List[int] = []

    for seq in sequences:
        p_by_skill: Dict[int, float] = {}
        for idx, (skill, is_correct) in enumerate(seq):
            p_prev = p_by_skill.get(skill, p_l0)
            p_new, p_pred = bkt_step(p_prev, bool(is_correct), p_t, p_g, p_s)
            p_by_skill[skill] = p_new
            if idx >= 1:
                y_true.append(int(is_correct))
                y_prob.append(float(p_pred))
                steps.append(idx)
    return y_true, y_prob, steps


def _history_length_breakdown(y_true: List[int], y_prob: List[float], steps: List[int]) -> List[dict]:
    buckets = [
        ("1-5", 1, 5),
        ("6-20", 6, 20),
        ("21+", 21, 10**9),
    ]
    yt = np.asarray(y_true, dtype=np.int64)
    yp = np.asarray(y_prob, dtype=np.float64)
    st = np.asarray(steps, dtype=np.int64)
    out = []
    for label, lo, hi in buckets:
        mask = (st >= lo) & (st <= hi)
        if int(np.sum(mask)) < 10:
            continue
        m = compute_binary_metrics(yt[mask], yp[mask])
        out.append(
            {
                "history_range": label,
                "sample_size": m["sample_size"],
                "roc_auc": m.get("roc_auc"),
                "log_loss": m.get("log_loss"),
                "brier_score": m.get("brier_score"),
                "accuracy": m.get("accuracy"),
            }
        )
    return out


def fit_and_evaluate_bkt(
    train_seqs: List[List[Tuple[int, int]]],
    test_seqs: List[List[Tuple[int, int]]],
    max_fit_sequences: int = 250,
) -> dict:
    """
    Fit global BKT parameters on train_seqs only via bounded grid search minimizing log-loss,
    then evaluate on held-out test_seqs (never touching test data during fitting).
    """
    t0 = time.perf_counter()
    fit_subset = train_seqs[:max_fit_sequences]

    best_params = (0.25, 0.15, 0.20, 0.10)
    best_train_ll = float("inf")

    for p_l0 in (0.20, 0.35, 0.50):
        for p_t in (0.05, 0.12, 0.20):
            for p_g in (0.15, 0.25):
                for p_s in (0.10, 0.20):
                    yt, yp, _ = _eval_bkt_sequences(fit_subset, p_l0, p_t, p_g, p_s)
                    if not yt:
                        continue
                    yt_a = np.asarray(yt, dtype=np.float64)
                    yp_a = np.clip(np.asarray(yp, dtype=np.float64), 1e-7, 1.0 - 1e-7)
                    ll = float(-np.mean(yt_a * np.log(yp_a) + (1.0 - yt_a) * np.log(1.0 - yp_a)))
                    if ll < best_train_ll:
                        best_train_ll = ll
                        best_params = (p_l0, p_t, p_g, p_s)

    yt_test, yp_test, steps_test = _eval_bkt_sequences(test_seqs, *best_params)
    t_inf0 = time.perf_counter()
    metrics = compute_binary_metrics(yt_test, yp_test)
    inf_ms = (time.perf_counter() - t_inf0) * 1000.0
    duration_sec = round(time.perf_counter() - t0, 3)

    return {
        "model_name": "bkt_ednet_fitted",
        "model_family": "bkt",
        "model_version": "1.1.0",
        "fitted_params": {
            "p_l0": best_params[0],
            "p_t": best_params[1],
            "p_g": best_params[2],
            "p_s": best_params[3],
        },
        "train_log_loss": round(best_train_ll, 4),
        "training_duration_sec": duration_sec,
        "inference_eval_ms": round(inf_ms, 2),
        "sample_size": len(yt_test),
        "metrics": metrics,
        "by_history_length": _history_length_breakdown(yt_test, yp_test, steps_test),
        "limitations": (
            "Global 4-parameter BKT fitted on training learners only; assumes skill-independent "
            "transition/guess/slip parameters and cannot model cross-skill transfer."
        ),
    }
