import json
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..models import DigitalTwinSnapshot, LearningSession, QuestionAttempt, User
from .ml_behaviour import run_behaviour_clustering
from .ml_bkt import get_learner_bkt_profile
from .ml_calibration import compute_confidence_calibration
from .ml_dkt import get_dkt_status
from .ml_friction import compute_learning_friction
from .ml_prediction import build_learner_ml_predictions
from .ml_retention import get_learner_retention_profile


def build_learning_digital_twin(db: Session, user: User, persist_snapshot: bool = False) -> dict:
    """
    Assemble a unified, learner-isolated Learning Digital Twin combining:
    - Observed facts (attempts, accuracy, sessions)
    - Model estimates (BKT mastery, exponential-decay retention, calibration, friction, behaviour clusters)
    - Predictions (DKT status/predictions when trained)
    """
    attempts = db.query(QuestionAttempt).filter(QuestionAttempt.user_id == user.id).all()
    sessions_count = db.query(LearningSession).filter(LearningSession.user_id == user.id).count()
    total_attempts = len(attempts)
    correct_attempts = sum(1 for a in attempts if a.is_correct)

    bkt = get_learner_bkt_profile(db, user.id)
    retention = get_learner_retention_profile(db, user.id)
    calibration = compute_confidence_calibration(db, user.id)
    friction = compute_learning_friction(db, user.id)
    behaviour = run_behaviour_clustering(db, user_id=user.id)
    dkt = get_dkt_status(db)

    active_bkt_concepts = [c for c in bkt["concepts"] if c["estimation_status"] == "active"]
    mean_bkt = (
        round(sum(c["p_mastery"] for c in active_bkt_concepts) / len(active_bkt_concepts), 4)
        if active_bkt_concepts
        else None
    )

    twin = {
        "user": {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role,
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "observed_facts": {
            "total_sessions": sessions_count,
            "total_attempts": total_attempts,
            "correct_attempts": correct_attempts,
            "raw_accuracy": round(correct_attempts / total_attempts, 4) if total_attempts > 0 else None,
            "mean_response_ms": round(sum(a.response_duration_ms for a in attempts) / total_attempts, 1)
            if total_attempts > 0
            else None,
        },
        "model_estimates": {
            "bkt_mean_active_mastery": mean_bkt,
            "bkt_active_concepts_count": len(active_bkt_concepts),
            "bkt_concepts": bkt["concepts"],
            "retention_estimates": retention["estimates"],
            "confidence_calibration": {
                "status": calibration["status"],
                "brier_score": calibration["brier_score"],
                "bias_label": calibration["bias_label"],
            },
            "learning_friction": {
                "status": friction["status"],
                "overall_friction_score": friction["overall_friction_score"],
                "top_friction_concepts": friction["concept_friction"][:3],
            },
            "behaviour_clusters": {
                "status": behaviour["status"],
                "selected_k": behaviour["selected_k"],
                "silhouette_score": behaviour["silhouette_score"],
            },
        },
        "predictions": {
            "dkt_status": dkt["status"],
            "dkt_note": dkt.get("notes"),
            "dkt_available_for_cs_curriculum": False,
            "ml_shadow_predictions": build_learner_ml_predictions(db, user.id),
        },
        "uncertainty_indicators": [
            f"{len(bkt['concepts']) - len(active_bkt_concepts)} concept(s) have insufficient observations (< 3 attempts).",
            "Retention decay parameters are heuristic priors, not yet validated against delayed re-tests.",
            "DKT benchmark model applies to EdNet TOEIC sequences, not the built-in CS curriculum.",
        ],
    }

    if persist_snapshot:
        db.add(DigitalTwinSnapshot(user_id=user.id, snapshot_json=json.dumps(twin, default=str)))
        db.commit()

    return twin
