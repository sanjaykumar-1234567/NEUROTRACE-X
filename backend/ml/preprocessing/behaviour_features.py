"""Learner-level behavioural feature aggregation for K-Means clustering."""
from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np

BEHAVIOUR_FEATURE_NAMES = [
    "accuracy",
    "median_rt_sec",
    "p90_rt_sec",
    "log_interaction_count",
    "activity_regularity_cv",
    "unique_skills_ratio",
]


def build_learner_behaviour_matrix(
    by_learner: Dict[str, List[dict]],
    learner_ids: List[str],
    min_interactions: int = 10,
) -> Tuple[np.ndarray, List[str]]:
    """
    Aggregate observed interaction sequences into learner-level behavioural feature vectors.
    Only uses genuinely available EdNet KT1 fields (no fabricated hints/retries/confidence).
    """
    rows: List[List[float]] = []
    kept_ids: List[str] = []

    for lid in learner_ids:
        events = by_learner.get(lid, [])
        if len(events) < min_interactions:
            continue
        n = len(events)
        acc = sum(int(e["is_correct"]) for e in events) / n
        rts = np.asarray(
            [min(600.0, max(0.0, float(e["elapsed_time_ms"]) / 1000.0)) for e in events],
            dtype=np.float64,
        )
        median_rt = float(np.median(rts))
        p90_rt = float(np.percentile(rts, 90))
        log_n = float(np.log1p(n))

        ts = np.asarray([int(e["timestamp_ms"]) for e in events], dtype=np.float64) / 1000.0
        gaps = np.diff(ts)
        pos_gaps = gaps[gaps > 0]
        if len(pos_gaps) >= 2 and float(np.mean(pos_gaps)) > 0:
            cv = float(min(10.0, np.std(pos_gaps) / np.mean(pos_gaps)))
        else:
            cv = 0.0

        uniq_skills_ratio = len({e["primary_skill_id"] for e in events}) / n
        rows.append([acc, median_rt, p90_rt, log_n, cv, uniq_skills_ratio])
        kept_ids.append(lid)

    if not rows:
        return np.empty((0, len(BEHAVIOUR_FEATURE_NAMES)), dtype=np.float64), []
    return np.asarray(rows, dtype=np.float64), kept_ids
