from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..models import Concept, ConceptPrerequisite, QuestionAttempt
from .ml_bkt import get_learner_bkt_profile
from .ml_friction import compute_learning_friction
from .ml_retention import get_learner_retention_profile

REVISION_SCORING_WEIGHTS = {
    "mastery_gap": 0.30,
    "retention_urgency": 0.25,
    "recent_error_signal": 0.20,
    "friction_signal": 0.15,
    "prerequisite_signal": 0.10,
}


def generate_adaptive_revision_plan(db: Session, user_id: int) -> dict:
    """
    Generate an explainable, prioritized revision plan using real learner signals:
    BKT posterior mastery, empirical accuracy, retention estimates, prerequisite dependencies,
    recent incorrect attempts, hints, and retries.
    """
    attempts = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id == user_id)
        .order_by(QuestionAttempt.created_at.asc(), QuestionAttempt.id.asc())
        .all()
    )

    formula_doc = (
        "Priority = 100 * (0.30 * MasteryGap + 0.25 * RetentionUrgency + "
        "0.20 * RecentErrorSignal + 0.15 * FrictionSignal + 0.10 * PrerequisiteSignal)"
    )

    if not attempts:
        return {
            "status": "insufficient_data",
            "scoring_formula": formula_doc,
            "weights": REVISION_SCORING_WEIGHTS,
            "notes": "No practice attempts recorded yet. Complete questions in Adaptive Learning Studio to generate a personalized revision plan.",
            "recommendations": [],
        }

    bkt_profile = get_learner_bkt_profile(db, user_id)
    retention_profile = get_learner_retention_profile(db, user_id)
    friction_profile = compute_learning_friction(db, user_id)

    bkt_by_cid = {c["concept_id"]: c for c in bkt_profile["concepts"]}
    ret_by_cid = {e["concept_id"]: e for e in retention_profile["estimates"]}
    fric_by_cid = {f["concept_id"]: f for f in friction_profile.get("concept_friction", [])}

    concepts = db.query(Concept).order_by(Concept.difficulty_level.asc(), Concept.id.asc()).all()
    concept_by_id = {c.id: c for c in concepts}
    prereq_rows = db.query(ConceptPrerequisite).all()
    prereqs_by_cid: dict[int, list[int]] = {}
    for p in prereq_rows:
        prereqs_by_cid.setdefault(p.concept_id, []).append(p.prerequisite_concept_id)

    recommendations = []
    for concept in concepts:
        cid = concept.id
        c_attempts = [a for a in attempts if a.concept_id == cid]
        bkt_info = bkt_by_cid.get(cid, {})
        ret_info = ret_by_cid.get(cid)
        fric_info = fric_by_cid.get(cid)

        # Prerequisite readiness check
        prereq_ids = prereqs_by_cid.get(cid, [])
        weak_prereqs = [
            concept_by_id[pid].name
            for pid in prereq_ids
            if pid in bkt_by_cid and bkt_by_cid[pid]["attempts_count"] > 0 and bkt_by_cid[pid]["p_mastery"] < 0.65
        ]
        prereq_names = [concept_by_id[pid].name for pid in prereq_ids if pid in concept_by_id]

        # Skip concepts with zero attempts unless their prerequisites are already practiced and ready
        if not c_attempts:
            all_prereqs_practiced = all(
                pid in bkt_by_cid and bkt_by_cid[pid]["attempts_count"] > 0 for pid in prereq_ids
            )
            if prereq_ids and not all_prereqs_practiced:
                continue

        p_mastery = float(bkt_info.get("p_mastery", 0.25))
        mastery_gap = 1.0 - p_mastery

        est_retention = float(ret_info["estimated_retention"]) if ret_info else p_mastery
        retention_urgency = 1.0 - est_retention

        if c_attempts:
            recent = c_attempts[-3:]
            recent_err_rate = sum(1 for a in recent if not a.is_correct) / len(recent)
            last_wrong_bonus = 0.25 if not c_attempts[-1].is_correct else 0.0
            recent_error_signal = min(1.0, 0.75 * recent_err_rate + last_wrong_bonus)
        else:
            recent_error_signal = 0.20  # unpracticed baseline

        friction_signal = min(1.0, float(fric_info["friction_score"]) / 100.0) if fric_info else 0.0
        prerequisite_signal = min(1.0, len(weak_prereqs) * 0.5) if weak_prereqs else 0.0

        raw_score = (
            REVISION_SCORING_WEIGHTS["mastery_gap"] * mastery_gap
            + REVISION_SCORING_WEIGHTS["retention_urgency"] * retention_urgency
            + REVISION_SCORING_WEIGHTS["recent_error_signal"] * recent_error_signal
            + REVISION_SCORING_WEIGHTS["friction_signal"] * friction_signal
            + REVISION_SCORING_WEIGHTS["prerequisite_signal"] * prerequisite_signal
        )
        priority_score = round(100.0 * max(0.0, min(1.0, raw_score)), 1)

        if priority_score >= 60.0:
            category = "critical"
            study_minutes = 25
        elif priority_score >= 42.0:
            category = "high"
            study_minutes = 20
        elif priority_score >= 25.0:
            category = "moderate"
            study_minutes = 15
        else:
            category = "maintenance"
            study_minutes = 10

        reasons = []
        if not c_attempts:
            reasons.append("Prerequisites are practiced; concept has not yet been attempted.")
        else:
            if p_mastery < 0.70:
                reasons.append(f"BKT posterior mastery P(L)={p_mastery:.2f} is below target 0.70.")
            if ret_info and est_retention < 0.75:
                reasons.append(
                    f"Estimated retention R(t)={est_retention:.2f} after {ret_info['elapsed_hours']}h since last practice."
                )
            if recent_err_rate > 0:
                reasons.append(f"Recent error rate of {round(recent_err_rate * 100)}% in last {len(recent)} attempt(s).")
            if fric_info and fric_info["friction_score"] >= 25:
                reasons.append(f"Elevated learning friction ({fric_info['friction_score']}/100).")
        if weak_prereqs:
            reasons.append(f"Weak prerequisite(s) detected: {', '.join(weak_prereqs)}.")
        if not reasons:
            reasons.append("Scheduled maintenance review to reinforce existing mastery.")

        if weak_prereqs:
            suggested_activity = f"Review prerequisite(s) ({', '.join(weak_prereqs)}) then complete 3 targeted questions."
        elif not c_attempts:
            suggested_activity = f"Start introductory practice in {concept.name} (2-3 foundational questions)."
        elif p_mastery < 0.65:
            suggested_activity = f"Weak-concept reinforcement: practice 3 questions in {concept.name} with hints if needed."
        else:
            suggested_activity = f"Spaced revision check: 1-2 mixed/challenge questions in {concept.name}."

        recommendations.append({
            "concept_id": cid,
            "concept_name": concept.name,
            "concept_slug": concept.slug,
            "priority_score": priority_score,
            "priority_category": category,
            "reason": " ".join(reasons),
            "supporting_evidence": {
                "measured": {
                    "attempts_count": len(c_attempts),
                    "correct_count": sum(1 for a in c_attempts if a.is_correct),
                    "empirical_accuracy": bkt_info.get("raw_accuracy"),
                    "total_hints": sum(a.hint_used_count for a in c_attempts),
                    "total_retries": sum(a.retry_count for a in c_attempts),
                    "last_practiced_at": c_attempts[-1].created_at.isoformat() if c_attempts else None,
                },
                "model_estimates": {
                    "bkt_posterior_mastery": round(p_mastery, 4),
                    "bkt_estimation_status": bkt_info.get("estimation_status", "insufficient_data"),
                    "estimated_retention": round(est_retention, 4) if ret_info else None,
                    "friction_score": fric_info["friction_score"] if fric_info else None,
                },
            },
            "suggested_activity": suggested_activity,
            "estimated_study_minutes": study_minutes,
            "prerequisites": prereq_names,
            "weak_prerequisites": weak_prereqs,
        })

    recommendations.sort(key=lambda x: x["priority_score"], reverse=True)
    return {
        "status": "active",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scoring_formula": formula_doc,
        "weights": REVISION_SCORING_WEIGHTS,
        "recommendations": recommendations,
    }
