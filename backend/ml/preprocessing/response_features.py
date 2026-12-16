"""Leakage-safe causal feature engineering for response correctness prediction."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Tuple

import numpy as np

RESPONSE_FEATURE_NAMES = [
    "learner_prior_correct_rate",
    "learner_prior_attempts",
    "learner_recent5_correct_rate",
    "learner_prior_mean_rt_sec",
    "question_train_correct_rate",
    "skill_train_correct_rate",
    "toeic_part",
    "log_prev_elapsed_sec",
    "log_time_since_prev_sec",
]


def compute_train_priors(
    by_learner: Dict[str, List[dict]],
    train_ids: List[str],
) -> Tuple[dict, dict, float]:
    """
    Compute question and skill prior correctness rates strictly from train_ids only.
    Uses Laplace smoothing (alpha=2) to avoid noisy estimates for rare items.
    """
    q_corr: dict[str, int] = defaultdict(int)
    q_tot: dict[str, int] = defaultdict(int)
    s_corr: dict[str, int] = defaultdict(int)
    s_tot: dict[str, int] = defaultdict(int)
    total_c = 0
    total_n = 0

    for lid in train_ids:
        for ev in by_learner.get(lid, []):
            c = int(ev["is_correct"])
            q_corr[ev["question_id"]] += c
            q_tot[ev["question_id"]] += 1
            s_corr[ev["primary_skill_id"]] += c
            s_tot[ev["primary_skill_id"]] += 1
            total_c += c
            total_n += 1

    global_rate = (total_c / total_n) if total_n > 0 else 0.5
    q_rate = {
        qid: (q_corr[qid] + 2.0 * global_rate) / (q_tot[qid] + 2.0)
        for qid in q_tot
    }
    s_rate = {
        sid: (s_corr[sid] + 2.0 * global_rate) / (s_tot[sid] + 2.0)
        for sid in s_tot
    }
    return q_rate, s_rate, global_rate


def build_causal_response_features(
    by_learner: Dict[str, List[dict]],
    learner_ids: List[str],
    q_train_rate: dict[str, float],
    s_train_rate: dict[str, float],
    global_prior: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Build strictly causal feature matrix (X, y) predicting y = is_correct at step t
    using only learner history < t and training-set item/skill priors.
    Skips step t=0 so every row has at least 1 prior learner interaction.
    """
    X_rows: List[List[float]] = []
    y_rows: List[int] = []

    for lid in learner_ids:
        events = by_learner.get(lid, [])
        if len(events) < 2:
            continue
        prior_corrects: List[int] = []
        prior_rts: List[float] = []
        prev_ts_ms: int | None = None
        prev_rt_sec = 10.0

        for idx, ev in enumerate(events):
            ts_ms = int(ev["timestamp_ms"])
            if idx >= 1:
                u_tot = len(prior_corrects)
                u_acc = sum(prior_corrects) / u_tot
                rec5 = sum(prior_corrects[-5:]) / min(5, u_tot)
                mean_rt = float(np.mean(prior_rts)) if prior_rts else 10.0
                dt_sec = max(0.0, (ts_ms - (prev_ts_ms or ts_ms)) / 1000.0)

                X_rows.append(
                    [
                        u_acc,
                        float(u_tot),
                        rec5,
                        mean_rt,
                        q_train_rate.get(ev["question_id"], global_prior),
                        s_train_rate.get(ev["primary_skill_id"], global_prior),
                        float(ev.get("part", 0)),
                        float(np.log1p(max(0.0, prev_rt_sec))),
                        float(np.log1p(min(dt_sec, 86400.0 * 30.0))),
                    ]
                )
                y_rows.append(int(ev["is_correct"]))

            # Update causal state AFTER extracting features for step idx
            prior_corrects.append(int(ev["is_correct"]))
            rt_sec = min(600.0, max(0.0, float(ev["elapsed_time_ms"]) / 1000.0))
            prior_rts.append(rt_sec)
            prev_rt_sec = rt_sec
            prev_ts_ms = ts_ms

    if not X_rows:
        return np.empty((0, len(RESPONSE_FEATURE_NAMES)), dtype=np.float64), np.empty((0,), dtype=np.int64)
    return np.asarray(X_rows, dtype=np.float64), np.asarray(y_rows, dtype=np.int64)
