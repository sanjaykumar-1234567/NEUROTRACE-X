"""Reproducible K-Means learner behaviour clustering on EdNet KT1."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import joblib
import numpy as np

from app.services.ml_behaviour import _kmeans_numpy, _silhouette_score_numpy
from ..config import CLUSTERING_ARTIFACTS_DIR
from ..preprocessing.behaviour_features import BEHAVIOUR_FEATURE_NAMES


def _describe_centroid(raw_vals: np.ndarray, global_means: np.ndarray) -> str:
    acc, med_rt, _p90_rt, log_n, cv, uniq_r = raw_vals
    g_acc, g_rt, _g_p90, g_n, g_cv, _g_uniq = global_means
    parts = []
    if acc >= g_acc + 0.05:
        parts.append("higher observed accuracy")
    elif acc <= g_acc - 0.05:
        parts.append("lower observed accuracy")
    else:
        parts.append("moderate observed accuracy")

    if med_rt >= g_rt * 1.15:
        parts.append("longer median response latency")
    elif med_rt <= g_rt * 0.85:
        parts.append("shorter median response latency")

    if log_n >= g_n + 0.3:
        parts.append("higher interaction volume")
    elif log_n <= g_n - 0.3:
        parts.append("lower interaction volume")

    if cv >= g_cv + 0.3:
        parts.append("irregular inter-event intervals")
    else:
        parts.append("more regular pacing")

    return "; ".join(parts)


def _pairwise_agreement(labels_a: np.ndarray, labels_b: np.ndarray) -> float:
    """Measure clustering stability as fraction of pairs sharing same co-cluster status."""
    n = len(labels_a)
    if n < 2:
        return 1.0
    same_a = labels_a[:, None] == labels_a[None, :]
    same_b = labels_b[:, None] == labels_b[None, :]
    triu = np.triu_indices(n, k=1)
    return float(np.mean(same_a[triu] == same_b[triu]))


def train_and_evaluate_clustering(
    X_train: np.ndarray,
    X_test: np.ndarray,
    seed: int = 42,
    artifacts_dir: Path = CLUSTERING_ARTIFACTS_DIR,
) -> dict:
    """
    Standardize learner behaviour vectors using X_train only, select optimal k in 2..5
    by Silhouette Score, evaluate stability across seeds and held-out X_test silhouette,
    and save scaler + K-Means artifacts.
    """
    t0 = time.perf_counter()
    if len(X_train) < 10:
        return {
            "status": "insufficient_data",
            "sample_size": int(len(X_train)),
            "notes": "Need at least 10 learners for K-Means clustering.",
        }

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    mean = X_train.mean(axis=0)
    std = np.where(X_train.std(axis=0) < 1e-6, 1.0, X_train.std(axis=0))
    X_tr_norm = (X_train - mean) / std
    X_te_norm = (X_test - mean) / std if len(X_test) > 0 else np.empty((0, X_train.shape[1]))

    k_diagnostics = []
    best_k = 2
    best_sil = -1.0
    best_labels = None
    best_centers = None

    for k in (2, 3, 4, 5):
        if len(X_tr_norm) <= k:
            continue
        labels, centers = _kmeans_numpy(X_tr_norm, k=k, seed=seed, max_iter=80)
        sil = _silhouette_score_numpy(X_tr_norm, labels)
        k_diagnostics.append({"k": k, "train_silhouette": sil})
        if sil is not None and sil > best_sil:
            best_sil = sil
            best_k = k
            best_labels = labels
            best_centers = centers

    # Stability check: compare seed vs seed+101 co-clustering agreement
    alt_labels, _ = _kmeans_numpy(X_tr_norm, k=best_k, seed=seed + 101, max_iter=80)
    stability = round(_pairwise_agreement(best_labels, alt_labels), 4)

    # Held-out test assignment silhouette
    test_sil = None
    if len(X_te_norm) > best_k:
        dists = np.stack([np.sum((X_te_norm - c) ** 2, axis=1) for c in best_centers], axis=1)
        te_labels = np.argmin(dists, axis=1)
        test_sil = _silhouette_score_numpy(X_te_norm, te_labels)

    global_means = X_train.mean(axis=0)
    clusters = []
    for cid in range(best_k):
        mask = best_labels == cid
        cnt = int(np.sum(mask))
        raw_centroid = X_train[mask].mean(axis=0) if cnt > 0 else global_means
        clusters.append(
            {
                "cluster_id": cid,
                "label": f"Pattern Group {cid + 1}",
                "learner_count": cnt,
                "share_pct": round(100.0 * cnt / len(X_train), 1),
                "description": _describe_centroid(raw_centroid, global_means),
                "centroid_raw": {
                    name: round(float(raw_centroid[i]), 4)
                    for i, name in enumerate(BEHAVIOUR_FEATURE_NAMES)
                },
            }
        )

    scaler_path = artifacts_dir / "scaler_behaviour.joblib"
    model_path = artifacts_dir / "kmeans_behaviour.joblib"
    joblib.dump({"mean": mean, "std": std, "feature_names": BEHAVIOUR_FEATURE_NAMES}, scaler_path)
    joblib.dump({"k": best_k, "centers_norm": best_centers, "feature_names": BEHAVIOUR_FEATURE_NAMES}, model_path)

    duration_sec = round(time.perf_counter() - t0, 3)
    metadata = {
        "status": "trained",
        "model_name": "kmeans_behaviour_ednet",
        "model_version": "1.0.0",
        "dataset_name": "ednet_kt1_benchmark_subset",
        "feature_names": BEHAVIOUR_FEATURE_NAMES,
        "train_learners": int(len(X_train)),
        "test_learners": int(len(X_test)),
        "selected_k": best_k,
        "train_silhouette_score": round(float(best_sil), 4),
        "test_silhouette_score": test_sil,
        "seed_stability_agreement": stability,
        "k_diagnostics": k_diagnostics,
        "clusters": clusters,
        "training_duration_sec": duration_sec,
        "scaler_path": str(scaler_path),
        "artifact_path": str(model_path),
        "artifact_bytes": model_path.stat().st_size,
        "disclaimer": (
            "Clusters summarize observed EdNet KT1 interaction patterns (accuracy, latency, volume, "
            "pacing regularity, skill breadth) and do not represent fixed learning styles or personality traits."
        ),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    (artifacts_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata
