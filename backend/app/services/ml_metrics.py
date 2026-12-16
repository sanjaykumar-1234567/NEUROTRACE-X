import numpy as np


def compute_binary_metrics(y_true: list[int] | np.ndarray, y_prob: list[float] | np.ndarray) -> dict:
    """
    Compute ROC-AUC, log loss, Brier score, accuracy, precision, recall, F1,
    confusion matrix, ROC curve points, and 5-bin reliability diagram.
    """
    yt = np.asarray(y_true, dtype=np.float64)
    yp = np.clip(np.asarray(y_prob, dtype=np.float64), 1e-7, 1.0 - 1e-7)
    n = int(len(yt))
    if n == 0:
        return {}

    y_pred = (yp >= 0.5).astype(np.float64)
    accuracy = float(np.mean(y_pred == yt))
    tp = int(np.sum((y_pred == 1) & (yt == 1)))
    fp = int(np.sum((y_pred == 1) & (yt == 0)))
    tn = int(np.sum((y_pred == 0) & (yt == 0)))
    fn = int(np.sum((y_pred == 0) & (yt == 1)))

    precision = float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0
    recall = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    log_loss = float(-np.mean(yt * np.log(yp) + (1.0 - yt) * np.log(1.0 - yp)))
    brier_score = float(np.mean((yp - yt) ** 2))

    pos = yt == 1
    neg = yt == 0
    n_pos = int(np.sum(pos))
    n_neg = int(np.sum(neg))
    roc_auc = None
    roc_curve: list[dict] = []

    if n_pos > 0 and n_neg > 0:
        order = np.argsort(yp)
        ranks = np.empty(n, dtype=np.float64)
        i = 0
        while i < n:
            j = i
            while j + 1 < n and yp[order[j + 1]] == yp[order[i]]:
                j += 1
            avg_rank = 0.5 * (i + j) + 1.0
            for k in range(i, j + 1):
                ranks[order[k]] = avg_rank
            i = j + 1
        sum_pos_ranks = float(np.sum(ranks[pos]))
        roc_auc = float((sum_pos_ranks - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg))

        thresholds = sorted(set([1.01] + [float(v) for v in yp] + [0.0]), reverse=True)
        if len(thresholds) > 25:
            idx_sel = np.linspace(0, len(thresholds) - 1, 25, dtype=int)
            thresholds = [thresholds[k] for k in idx_sel]
        for thr in thresholds:
            pred_t = yp >= thr
            tpr = float(np.sum(pred_t & pos) / n_pos)
            fpr = float(np.sum(pred_t & neg) / n_neg)
            roc_curve.append({
                "threshold": round(float(thr), 4),
                "fpr": round(fpr, 4),
                "tpr": round(tpr, 4),
            })

    bins = []
    edges = np.linspace(0.0, 1.0, 6)
    for b_idx in range(5):
        lo, hi = float(edges[b_idx]), float(edges[b_idx + 1])
        mask = (yp >= lo) & (yp <= hi if b_idx == 4 else yp < hi)
        cnt = int(np.sum(mask))
        if cnt > 0:
            bins.append({
                "bin_label": f"{int(lo*100)}-{int(hi*100)}%",
                "count": cnt,
                "mean_predicted": round(float(np.mean(yp[mask])), 4),
                "empirical_rate": round(float(np.mean(yt[mask])), 4),
            })

    return {
        "sample_size": n,
        "positive_count": n_pos,
        "negative_count": n_neg,
        "positive_rate": round(n_pos / n, 4),
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "log_loss": round(log_loss, 4),
        "brier_score": round(brier_score, 4),
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "roc_curve": roc_curve,
        "reliability_bins": bins,
    }
