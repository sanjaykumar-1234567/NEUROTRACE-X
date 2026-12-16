"""
Part B: Explainable AI Investigator.

Combines:
1. Statistical global feature importance from Phase 10 benchmark models (XGBoost gain, LogReg |coef|).
2. Individual learner-concept deterministic evidence attribution (BKT mastery, prerequisite readiness,
   hint/retry friction, retention decay, missing evidence warnings, and alternative hypotheses).
Never fabricates SHAP values when unsupported.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ml.config import RESPONSE_ARTIFACTS_DIR
from ..models import (
    CognitiveEvidence,
    Concept,
    ConceptPrerequisite,
    LearnerConceptMastery,
    LearnerMisconceptionState,
    QuestionAttempt,
    RetentionEstimate,
)


def explain_prediction_and_diagnosis(
    db: Session,
    user_id: int,
    concept_id: Optional[int] = None,
) -> dict:
    concepts = db.query(Concept).order_by(Concept.id.asc()).all()
    c_map = {c.id: c for c in concepts}
    if concept_id is None and concepts:
        # Pick concept with most attempts for this user, else first concept
        first_att = (
            db.query(QuestionAttempt)
            .filter(QuestionAttempt.user_id == user_id)
            .order_by(QuestionAttempt.created_at.desc())
            .first()
        )
        concept_id = first_att.concept_id if first_att else concepts[0].id

    target_c = c_map.get(concept_id) if concept_id else None
    lcm = (
        db.query(LearnerConceptMastery)
        .filter(LearnerConceptMastery.user_id == user_id, LearnerConceptMastery.concept_id == concept_id)
        .first()
    )
    atts = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id == user_id, QuestionAttempt.concept_id == concept_id)
        .order_by(QuestionAttempt.created_at.asc())
        .all()
    )
    ret = (
        db.query(RetentionEstimate)
        .filter(RetentionEstimate.user_id == user_id, RetentionEstimate.concept_id == concept_id)
        .first()
    )
    miscs = (
        db.query(LearnerMisconceptionState)
        .filter(LearnerMisconceptionState.user_id == user_id, LearnerMisconceptionState.concept_id == concept_id)
        .all()
    )
    evs = (
        db.query(CognitiveEvidence)
        .filter(CognitiveEvidence.user_id == user_id, CognitiveEvidence.concept_id == concept_id)
        .all()
    )

    prereq_edges = db.query(ConceptPrerequisite).filter(ConceptPrerequisite.concept_id == concept_id).all()
    weak_prereqs = []
    for e in prereq_edges:
        p_lcm = (
            db.query(LearnerConceptMastery)
            .filter(LearnerConceptMastery.user_id == user_id, LearnerConceptMastery.concept_id == e.prerequisite_concept_id)
            .first()
        )
        p_m = p_lcm.p_mastery if p_lcm else 0.25
        if p_m < 0.65:
            weak_prereqs.append({
                "concept_id": e.prerequisite_concept_id,
                "concept_name": c_map[e.prerequisite_concept_id].name if e.prerequisite_concept_id in c_map else str(e.prerequisite_concept_id),
                "bkt_mastery": round(p_m, 4),
            })

    # Individual evidence-based contributing factors (deterministic rule attribution)
    factors = []
    n_att = len(atts)
    acc = (sum(1 for a in atts if a.is_correct) / n_att) if n_att > 0 else None
    hint_rate = (sum(a.hint_used_count for a in atts) / n_att) if n_att > 0 else 0.0
    retry_rate = (sum(a.retry_count for a in atts) / n_att) if n_att > 0 else 0.0

    if lcm:
        factors.append({
            "factor": "BKT Posterior Mastery",
            "direction": "positive" if lcm.p_mastery >= 0.65 else "negative",
            "contribution": round(lcm.p_mastery - 0.5, 3),
            "evidence": f"BKT P(L)={round(lcm.p_mastery, 3)} over {lcm.attempts_count} attempt(s).",
            "source_type": "deterministic_bkt_rule",
        })
    if acc is not None:
        factors.append({
            "factor": "Observed Practice Accuracy",
            "direction": "positive" if acc >= 0.65 else "negative",
            "contribution": round(acc - 0.65, 3),
            "evidence": f"{sum(1 for a in atts if a.is_correct)}/{n_att} correct ({round(acc * 100)}%).",
            "source_type": "observed_measurement",
        })
    if weak_prereqs:
        factors.append({
            "factor": "Weak Upstream Prerequisites",
            "direction": "negative",
            "contribution": round(-0.15 * len(weak_prereqs), 3),
            "evidence": f"{len(weak_prereqs)} prerequisite(s) below 65%: {', '.join(w['concept_name'] for w in weak_prereqs)}.",
            "source_type": "deterministic_graph_rule",
        })
    if hint_rate > 0.25 or retry_rate > 0.25:
        factors.append({
            "factor": "Hint & Retry Dependency",
            "direction": "negative",
            "contribution": round(-0.2 * (hint_rate + retry_rate), 3),
            "evidence": f"Hint rate {round(hint_rate, 2)}, retry rate {round(retry_rate, 2)}.",
            "source_type": "observed_behaviour",
        })
    if ret:
        factors.append({
            "factor": "Estimated Retention R(t)",
            "direction": "positive" if ret.estimated_retention >= 0.6 else "negative",
            "contribution": round(ret.estimated_retention - 0.6, 3),
            "evidence": f"R(t)={round(ret.estimated_retention, 3)} after {round(ret.elapsed_hours, 1)}h (heuristic decay).",
            "source_type": "heuristic_retention_model",
        })

    # Missing evidence warnings
    missing_warnings = []
    ev_types = {e.evidence_type for e in evs}
    if n_att < 3:
        missing_warnings.append("Fewer than 3 practice attempts observed; BKT estimate remains provisional.")
    if "transfer" not in ev_types:
        missing_warnings.append("No independent transfer evidence recorded for this concept yet.")
    if "delayed_retest" not in ev_types:
        missing_warnings.append("No delayed-retest evidence recorded; retention remains heuristic.")

    # Global feature importance from Phase 10 benchmark response artifacts (if available)
    global_importance = []
    meta_path = RESPONSE_ARTIFACTS_DIR / "metadata.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        global_importance = meta.get("xgboost", {}).get("feature_importance", [])

    return {
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": target_c.name if target_c else "Unknown Concept",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model_provenance": {
            "live_mastery_model": "bkt_standard:1.0.0",
            "benchmark_importance_model": "xgb_response_ednet:1.0.0 (gain-based, EdNet KT1)",
            "explanation_method": "Model-specific XGBoost gain (global) + deterministic evidence attribution (individual); no fabricated SHAP values.",
        },
        "individual_factors": factors,
        "global_feature_importance": global_importance,
        "weak_prerequisites": weak_prereqs,
        "missing_evidence_warnings": missing_warnings,
        "alternative_hypotheses": [
            {
                "misconception_id": m.misconception_id,
                "probability": m.probability,
                "status": m.status,
                "evidence_count": m.evidence_count,
            }
            for m in miscs
        ],
        "how_additional_evidence_changes_result": (
            "Completing an independent transfer task or delayed retest will convert provisional mastery "
            "into verified stability and reduce misconception diagnostic entropy."
        ),
    }
