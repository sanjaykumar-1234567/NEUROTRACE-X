from collections import defaultdict
import numpy as np
from sqlalchemy.orm import Session

from ..models import Concept, QuestionAttempt
from .ml_metrics import compute_binary_metrics


def compute_confidence_calibration(db: Session, user_id: int) -> dict:
    """
    Analyze pre-answer self-reported confidence (1..5 -> 0.2..1.0) vs observed correctness.
    """
    rows = (
        db.query(QuestionAttempt, Concept)
        .join(Concept, QuestionAttempt.concept_id == Concept.id)
        .filter(QuestionAttempt.user_id == user_id, QuestionAttempt.confidence_before.isnot(None))
        .order_by(QuestionAttempt.created_at.asc())
        .all()
    )

    disclaimer = (
        "Confidence ratings are self-reported before answering and reflect metacognitive judgment, "
        "not objective intelligence or verified mastery."
    )

    if not rows:
        return {
            "status": "insufficient_data",
            "sample_size": 0,
            "disclaimer": disclaimer,
            "brier_score": None,
            "calibration_bias": None,
            "bias_label": "insufficient_data",
            "reliability_diagram": [],
            "concept_calibration": [],
        }

    y_true = [1 if a.is_correct else 0 for a, _ in rows]
    conf_probs = [float(a.confidence_before) / 5.0 for a, _ in rows]
    metrics = compute_binary_metrics(y_true, conf_probs)

    bias = float(np.mean(np.asarray(conf_probs) - np.asarray(y_true)))
    if len(rows) < 3:
        bias_label = "insufficient_data"
    elif bias > 0.12:
        bias_label = "overconfident_tendency"
    elif bias < -0.12:
        bias_label = "underconfident_tendency"
    else:
        bias_label = "well_calibrated"

    # Likert level breakdown (1..5)
    reliability_diagram = []
    for level in range(1, 6):
        bucket = [a for a, _ in rows if a.confidence_before == level]
        if bucket:
            reliability_diagram.append({
                "confidence_level": level,
                "nominal_probability": round(level / 5.0, 2),
                "count": len(bucket),
                "observed_accuracy": round(sum(1 for a in bucket if a.is_correct) / len(bucket), 4),
            })

    # Concept-level calibration where >= 3 rated attempts exist
    by_concept: dict[int, list[tuple[QuestionAttempt, Concept]]] = defaultdict(list)
    for a, c in rows:
        by_concept[c.id].append((a, c))

    concept_calibration = []
    for cid, items in by_concept.items():
        if len(items) >= 3:
            c_name = items[0][1].name
            yt = [1 if a.is_correct else 0 for a, _ in items]
            cp = [float(a.confidence_before) / 5.0 for a, _ in items]
            c_brier = float(np.mean((np.asarray(cp) - np.asarray(yt)) ** 2))
            c_bias = float(np.mean(np.asarray(cp) - np.asarray(yt)))
            concept_calibration.append({
                "concept_id": cid,
                "concept_name": c_name,
                "sample_size": len(items),
                "brier_score": round(c_brier, 4),
                "calibration_bias": round(c_bias, 4),
            })

    return {
        "status": "active" if len(rows) >= 3 else "limited_observations",
        "sample_size": len(rows),
        "disclaimer": disclaimer,
        "brier_score": metrics.get("brier_score"),
        "calibration_bias": round(bias, 4),
        "bias_label": bias_label,
        "reliability_diagram": reliability_diagram,
        "concept_calibration": concept_calibration,
    }
