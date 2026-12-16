from collections import defaultdict
import numpy as np
from sqlalchemy.orm import Session

from ..models import LearningSession, QuestionAttempt, User

MIN_SESSIONS_FOR_CLUSTERING = 6


def _kmeans_numpy(X: np.ndarray, k: int, seed: int = 42, max_iter: int = 50):
    """Reproducible K-Means with k-means++ initialization."""
    rng = np.random.default_rng(seed)
    n = X.shape[0]
    centroids = [X[rng.integers(0, n)].copy()]
    for _ in range(1, k):
        dists = np.min(
            np.stack([np.sum((X - c) ** 2, axis=1) for c in centroids], axis=1),
            axis=1,
        )
        probs = dists / np.sum(dists) if np.sum(dists) > 0 else np.full(n, 1.0 / n)
        centroids.append(X[rng.choice(n, p=probs)].copy())
    centers = np.stack(centroids, axis=0)

    labels = np.zeros(n, dtype=int)
    for _ in range(max_iter):
        dists = np.stack([np.sum((X - c) ** 2, axis=1) for c in centers], axis=1)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels) and _ > 0:
            break
        labels = new_labels
        for j in range(k):
            pts = X[labels == j]
            if len(pts) > 0:
                centers[j] = pts.mean(axis=0)
    return labels, centers


def _silhouette_score_numpy(X: np.ndarray, labels: np.ndarray) -> float | None:
    unique_labels = np.unique(labels)
    if len(unique_labels) < 2 or len(X) <= len(unique_labels):
        return None
    dist_mat = np.sqrt(np.sum((X[:, None, :] - X[None, :, :]) ** 2, axis=2))
    scores = []
    for i in range(len(X)):
        own_label = labels[i]
        own_mask = labels == own_label
        if np.sum(own_mask) <= 1:
            scores.append(0.0)
            continue
        a_i = float(np.sum(dist_mat[i, own_mask]) / (np.sum(own_mask) - 1))
        b_i = float("inf")
        for other in unique_labels:
            if other == own_label:
                continue
            other_mask = labels == other
            b_i = min(b_i, float(np.mean(dist_mat[i, other_mask])))
        denom = max(a_i, b_i)
        scores.append((b_i - a_i) / denom if denom > 0 else 0.0)
    return round(float(np.mean(scores)), 4)


def run_behaviour_clustering(
    db: Session,
    user_id: int | None = None,
    seed: int = 42,
    cohort: str | None = None,
) -> dict:
    """
    K-Means clustering on observed session-level interaction features.
    Describes observed interaction patterns only (never psychological identities).
    """
    query = db.query(LearningSession).join(User, LearningSession.user_id == User.id)
    if user_id is not None:
        query = query.filter(LearningSession.user_id == user_id)
    elif cohort == "synthetic":
        query = query.filter(User.cohort_type == "synthetic_research")
    elif cohort == "real":
        query = query.filter(User.cohort_type == "real")
    sessions = query.order_by(LearningSession.started_at.asc()).all()

    sess_ids = [s.id for s in sessions]
    attempts_by_sess: dict[int, list[QuestionAttempt]] = defaultdict(list)
    if sess_ids:
        for att in db.query(QuestionAttempt).filter(QuestionAttempt.session_id.in_(sess_ids)).all():
            attempts_by_sess[att.session_id].append(att)

    session_features = []
    session_meta = []
    for s in sessions:
        attempts = attempts_by_sess.get(s.id, [])
        if not attempts:
            continue
        n = len(attempts)
        acc = sum(1 for a in attempts if a.is_correct) / n
        mean_rt_sec = sum(a.response_duration_ms for a in attempts) / (n * 1000.0)
        hint_rate = sum(a.hint_used_count for a in attempts) / n
        retry_rate = sum(a.retry_count for a in attempts) / n
        change_rate = sum(1 for a in attempts if a.answer_changed) / n
        session_features.append([acc, mean_rt_sec, hint_rate, retry_rate, change_rate])
        session_meta.append(s.id)

    disclaimer = (
        "Clusters describe observed interaction patterns across practice sessions (accuracy, response time, "
        "hints, retries, answer changes) and do not represent fixed learner identities or psychological traits."
    )

    if len(session_features) < MIN_SESSIONS_FOR_CLUSTERING:
        return {
            "status": "insufficient_data",
            "sample_size": len(session_features),
            "minimum_required": MIN_SESSIONS_FOR_CLUSTERING,
            "disclaimer": disclaimer,
            "selected_k": None,
            "silhouette_score": None,
            "clusters": [],
            "notes": (
                f"Only {len(session_features)} non-empty session(s) recorded; "
                f"at least {MIN_SESSIONS_FOR_CLUSTERING} sessions are needed for K-Means clustering."
            ),
        }

    X = np.asarray(session_features, dtype=np.float64)
    mean = X.mean(axis=0)
    std = np.where(X.std(axis=0) < 1e-6, 1.0, X.std(axis=0))
    X_norm = (X - mean) / std

    best_k = 2
    best_labels = None
    best_sil = -1.0
    for k in (2, 3):
        if len(X_norm) <= k:
            continue
        labels, _ = _kmeans_numpy(X_norm, k=k, seed=seed)
        sil = _silhouette_score_numpy(X_norm, labels)
        if sil is not None and sil > best_sil:
            best_sil = sil
            best_k = k
            best_labels = labels

    if best_labels is None:
        best_labels, _ = _kmeans_numpy(X_norm, k=2, seed=seed)
        best_sil = _silhouette_score_numpy(X_norm, best_labels) or 0.0

    clusters = []
    for cid in range(best_k):
        mask = best_labels == cid
        if not np.any(mask):
            continue
        pts = X[mask]
        clusters.append({
            "cluster_id": int(cid),
            "label": f"Observed Pattern {chr(65 + cid)}",
            "session_count": int(np.sum(mask)),
            "mean_accuracy": round(float(pts[:, 0].mean()), 4),
            "mean_response_sec": round(float(pts[:, 1].mean()), 2),
            "mean_hints_per_attempt": round(float(pts[:, 2].mean()), 2),
            "mean_retries_per_attempt": round(float(pts[:, 3].mean()), 2),
            "mean_answer_change_rate": round(float(pts[:, 4].mean()), 2),
        })

    session_points = [
        {
            "session_id": int(session_meta[i]),
            "cluster_id": int(best_labels[i]),
            "cluster_label": f"Observed Pattern {chr(65 + int(best_labels[i]))}",
            "accuracy": round(float(X[i, 0]), 4),
            "mean_response_sec": round(float(X[i, 1]), 2),
            "hints_per_attempt": round(float(X[i, 2]), 2),
            "retries_per_attempt": round(float(X[i, 3]), 2),
        }
        for i in range(len(X))
    ]

    return {
        "status": "trained",
        "sample_size": len(session_features),
        "disclaimer": disclaimer,
        "features_used": ["accuracy", "mean_response_sec", "hints_per_attempt", "retries_per_attempt", "answer_change_rate"],
        "scaling_method": "z_score_standardization",
        "selected_k": best_k,
        "k_selection_rationale": "Selected k in {2, 3} maximizing Euclidean silhouette score on z-normalized session features.",
        "silhouette_score": round(float(best_sil), 4),
        "clusters": clusters,
        "session_points": session_points,
    }
