from collections import defaultdict
import numpy as np
from sqlalchemy.orm import Session

from ..models import (
    Concept,
    ConceptPrerequisite,
    LearnerConceptMastery,
    LearningSession,
    QuestionAttempt,
    RetentionEstimate,
    RevisionActivity,
    User,
)
from .ml_calibration import compute_confidence_calibration
from .ml_friction import compute_learning_friction
from .ml_metrics import compute_binary_metrics
from .ml_retention import update_retention_for_concept


def build_educator_dashboard(db: Session, cohort: str = "real") -> dict:
    """
    Comprehensive, role-protected educator cohort intelligence across all 6 NEUROTRACE domains.
    Defaults strictly to cohort='real' (User.cohort_type == 'real') so synthetic research learners
    never mix with real students unless cohort='synthetic' or 'all' is explicitly requested.
    """
    q = db.query(User).filter(User.role == "learner", User.is_active.is_(True))
    if cohort == "synthetic":
        q = q.filter(User.cohort_type == "synthetic_research")
    elif cohort != "all":
        q = q.filter(User.cohort_type == "real")
    learners = q.order_by(User.id.asc()).all()
    learner_ids = {u.id for u in learners}
    learner_by_id = {u.id: u for u in learners}

    concepts = db.query(Concept).order_by(Concept.difficulty_level.asc(), Concept.id.asc()).all()
    concept_by_id = {c.id: c for c in concepts}

    prereqs = db.query(ConceptPrerequisite).all()
    prereq_names_by_cid: dict[int, list[str]] = defaultdict(list)
    for p in prereqs:
        if p.prerequisite_concept_id in concept_by_id:
            prereq_names_by_cid[p.concept_id].append(concept_by_id[p.prerequisite_concept_id].name)

    # Filter attempts, sessions, and masteries strictly to learners (never count educator activity)
    all_attempts = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id.in_(learner_ids))
        .order_by(QuestionAttempt.created_at.asc(), QuestionAttempt.id.asc())
        .all()
        if learner_ids
        else []
    )
    all_sessions = (
        db.query(LearningSession).filter(LearningSession.user_id.in_(learner_ids)).all()
        if learner_ids
        else []
    )
    all_masteries = (
        db.query(LearnerConceptMastery).filter(LearnerConceptMastery.user_id.in_(learner_ids)).all()
        if learner_ids
        else []
    )
    revision_activities_count = (
        db.query(RevisionActivity).filter(RevisionActivity.user_id.in_(learner_ids)).count()
        if learner_ids
        else 0
    )

    attempts_by_user: dict[int, list[QuestionAttempt]] = defaultdict(list)
    attempts_by_concept: dict[int, list[QuestionAttempt]] = defaultdict(list)
    for a in all_attempts:
        attempts_by_user[a.user_id].append(a)
        attempts_by_concept[a.concept_id].append(a)

    sessions_by_user: dict[int, int] = defaultdict(int)
    for s in all_sessions:
        sessions_by_user[s.user_id] += 1

    masteries_by_user: dict[int, list[LearnerConceptMastery]] = defaultdict(list)
    masteries_by_concept: dict[int, list[LearnerConceptMastery]] = defaultdict(list)
    for m in all_masteries:
        masteries_by_user[m.user_id].append(m)
        masteries_by_concept[m.concept_id].append(m)

    # Refresh retention estimates for practiced (learner, concept) pairs
    practiced_pairs = {(a.user_id, a.concept_id) for a in all_attempts}
    retention_rows: list[RetentionEstimate] = []
    for uid, cid in practiced_pairs:
        rec = update_retention_for_concept(db, uid, cid)
        if rec:
            retention_rows.append(rec)
    if practiced_pairs:
        db.commit()

    ret_by_user: dict[int, list[RetentionEstimate]] = defaultdict(list)
    ret_by_concept: dict[int, list[RetentionEstimate]] = defaultdict(list)
    for r in retention_rows:
        ret_by_user[r.user_id].append(r)
        ret_by_concept[r.concept_id].append(r)

    active_learners = [u for u in learners if len(attempts_by_user[u.id]) > 0]
    total_cohort_attempts = len(all_attempts)
    total_cohort_correct = sum(1 for a in all_attempts if a.is_correct)

    # 1. Concept-wise Knowledge Distribution (only averaging active BKT estimates >= 3 attempts)
    concept_distribution = []
    common_gaps = []
    for c in concepts:
        c_atts = attempts_by_concept[c.id]
        c_mast = masteries_by_concept[c.id]
        active_mast = [m for m in c_mast if m.estimation_status == "active"]
        mean_acc = round(sum(1 for a in c_atts if a.is_correct) / len(c_atts), 4) if c_atts else None
        error_rate = round(1.0 - mean_acc, 4) if mean_acc is not None else None
        mean_bkt = round(sum(m.p_mastery for m in active_mast) / len(active_mast), 4) if active_mast else None
        learners_practiced = len({a.user_id for a in c_atts})

        struggling = []
        for m in c_mast:
            u = learner_by_id.get(m.user_id)
            u_acc = round(m.correct_count / m.attempts_count, 4) if m.attempts_count > 0 else None
            if (m.estimation_status == "active" and m.p_mastery < 0.65) or (u_acc is not None and u_acc < 0.60):
                struggling.append({
                    "user_id": m.user_id,
                    "full_name": u.full_name if u else f"Learner {m.user_id}",
                    "p_mastery": m.p_mastery,
                    "empirical_accuracy": u_acc,
                    "attempts_count": m.attempts_count,
                })

        entry = {
            "concept_id": c.id,
            "concept_name": c.name,
            "difficulty_level": c.difficulty_level,
            "prerequisites": prereq_names_by_cid.get(c.id, []),
            "learners_practiced": learners_practiced,
            "learners_with_sufficient_data": len(active_mast),
            "total_attempts": len(c_atts),
            "mean_empirical_accuracy": mean_acc,
            "error_rate": error_rate,
            "mean_bkt_mastery": mean_bkt,
            "struggling_learners": struggling,
        }
        concept_distribution.append(entry)

        if (mean_bkt is not None and mean_bkt < 0.75) or (error_rate is not None and error_rate >= 0.35):
            common_gaps.append({
                "concept_id": c.id,
                "concept_name": c.name,
                "mean_bkt_mastery": mean_bkt,
                "mean_empirical_accuracy": mean_acc,
                "error_rate": error_rate,
                "sample_learners": learners_practiced,
                "learners_with_sufficient_data": len(active_mast),
            })

    common_gaps.sort(key=lambda x: (x["mean_bkt_mastery"] if x["mean_bkt_mastery"] is not None else 1.0))

    # 2. Learner Summaries & Support Flags
    learner_summaries = []
    learners_needing_support = []
    learners_with_repeated_difficulty = []
    for u in learners:
        u_atts = attempts_by_user[u.id]
        u_mast = [m for m in masteries_by_user[u.id] if m.estimation_status == "active"]
        total_u = len(u_atts)
        correct_u = sum(1 for a in u_atts if a.is_correct)
        acc_u = round(correct_u / total_u, 4) if total_u > 0 else None
        mean_bkt_u = round(sum(m.p_mastery for m in u_mast) / len(u_mast), 4) if u_mast else None
        friction_u = compute_learning_friction(db, u.id)
        cal_u = compute_confidence_calibration(db, u.id)
        u_rets = ret_by_user[u.id]
        low_ret_count = sum(1 for r in u_rets if r.estimated_retention < 0.70)

        summary = {
            "user_id": u.id,
            "full_name": u.full_name,
            "email": u.email,
            "sessions_count": sessions_by_user[u.id],
            "attempts_count": total_u,
            "empirical_accuracy": acc_u,
            "mean_bkt_mastery": mean_bkt_u,
            "active_bkt_concepts": len(u_mast),
            "friction_score": friction_u.get("overall_friction_score"),
            "calibration_bias": cal_u.get("bias_label"),
            "low_retention_concepts": low_ret_count,
        }
        learner_summaries.append(summary)

        if total_u > 0 and (
            (mean_bkt_u is not None and mean_bkt_u < 0.70)
            or (acc_u is not None and acc_u < 0.65)
            or (friction_u.get("overall_friction_score") or 0) >= 35
            or low_ret_count > 0
        ):
            learners_needing_support.append(summary)

        if total_u >= 2 and ((friction_u.get("overall_friction_score") or 0) >= 35 or (total_u - correct_u) >= 2):
            learners_with_repeated_difficulty.append({
                "user_id": u.id,
                "full_name": u.full_name,
                "attempts_count": total_u,
                "incorrect_count": total_u - correct_u,
                "friction_score": friction_u.get("overall_friction_score"),
            })

    # 3. Cohort Memory Intelligence
    urgency_dist = {"high": 0, "moderate": 0, "low": 0}
    concept_retention_summary = []
    for c in concepts:
        c_rets = ret_by_concept[c.id]
        if not c_rets:
            continue
        mean_r = round(sum(r.estimated_retention for r in c_rets) / len(c_rets), 4)
        mean_elapsed = round(sum(r.elapsed_hours for r in c_rets) / len(c_rets), 1)
        weak_count = sum(1 for r in c_rets if r.estimated_retention < 0.70)
        for r in c_rets:
            if r.estimated_retention < 0.55:
                urgency_dist["high"] += 1
            elif r.estimated_retention < 0.70:
                urgency_dist["moderate"] += 1
            else:
                urgency_dist["low"] += 1
        urgency = "high" if mean_r < 0.55 else ("moderate" if mean_r < 0.70 else "low")
        concept_retention_summary.append({
            "concept_id": c.id,
            "concept_name": c.name,
            "learners_count": len(c_rets),
            "mean_estimated_retention": mean_r,
            "mean_elapsed_hours": mean_elapsed,
            "weak_retention_learners": weak_count,
            "revision_urgency": urgency,
        })
    concept_retention_summary.sort(key=lambda x: x["mean_estimated_retention"])

    # 4. Cohort Behaviour & Confidence Calibration
    rated_attempts = [a for a in all_attempts if a.confidence_before is not None]
    if rated_attempts:
        yt = [1 if a.is_correct else 0 for a in rated_attempts]
        cp = [float(a.confidence_before) / 5.0 for a in rated_attempts]
        cal_metrics = compute_binary_metrics(yt, cp)
        bias = float(np.mean(np.asarray(cp) - np.asarray(yt)))
        bias_label = (
            "insufficient_data"
            if len(rated_attempts) < 3
            else ("overconfident_tendency" if bias > 0.12 else ("underconfident_tendency" if bias < -0.12 else "well_calibrated"))
        )
        reliability = []
        for lvl in range(1, 6):
            bkt_lvl = [a for a in rated_attempts if a.confidence_before == lvl]
            if bkt_lvl:
                reliability.append({
                    "confidence_level": lvl,
                    "count": len(bkt_lvl),
                    "observed_accuracy": round(sum(1 for a in bkt_lvl if a.is_correct) / len(bkt_lvl), 4),
                })
        cohort_calibration = {
            "status": "active" if len(rated_attempts) >= 3 else "limited_observations",
            "sample_size": len(rated_attempts),
            "brier_score": cal_metrics.get("brier_score"),
            "calibration_bias": round(bias, 4),
            "bias_label": bias_label,
            "reliability_diagram": reliability,
        }
    else:
        cohort_calibration = {
            "status": "insufficient_data",
            "sample_size": 0,
            "brier_score": None,
            "calibration_bias": None,
            "bias_label": "insufficient_data",
            "reliability_diagram": [],
        }

    concept_behaviour = []
    for c in concepts:
        c_atts = attempts_by_concept[c.id]
        if not c_atts:
            continue
        n = len(c_atts)
        mean_rt = round(sum(a.response_duration_ms for a in c_atts) / n, 1)
        hints = sum(a.hint_used_count for a in c_atts)
        retries = sum(a.retry_count for a in c_atts)
        changes = sum(1 for a in c_atts if a.answer_changed)
        err_rate = sum(1 for a in c_atts if not a.is_correct) / n
        concept_behaviour.append({
            "concept_id": c.id,
            "concept_name": c.name,
            "attempts_count": n,
            "mean_response_ms": mean_rt,
            "hints_per_attempt": round(hints / n, 2),
            "retries_per_attempt": round(retries / n, 2),
            "answer_change_rate": round(changes / n, 2),
            "error_rate": round(err_rate, 4),
        })

    # 5. Cohort Interventions (concepts recommended for additional teaching)
    cohort_interventions = []
    for entry in concept_distribution:
        if entry["total_attempts"] == 0:
            continue
        err = entry["error_rate"] or 0.0
        bkt_gap = (1.0 - entry["mean_bkt_mastery"]) if entry["mean_bkt_mastery"] is not None else 0.5
        ret_match = next((r for r in concept_retention_summary if r["concept_id"] == entry["concept_id"]), None)
        ret_gap = (1.0 - ret_match["mean_estimated_retention"]) if ret_match else 0.3
        priority = round(100.0 * (0.40 * err + 0.35 * bkt_gap + 0.25 * ret_gap), 1)
        reasons = []
        if err >= 0.30:
            reasons.append(f"Cohort error rate is {round(err * 100)}% across {entry['total_attempts']} attempts.")
        if entry["mean_bkt_mastery"] is not None and entry["mean_bkt_mastery"] < 0.75:
            reasons.append(f"Mean active BKT mastery is {round(entry['mean_bkt_mastery'] * 100)}%.")
        if ret_match and ret_match["weak_retention_learners"] > 0:
            reasons.append(f"{ret_match['weak_retention_learners']} learner(s) show estimated retention < 70%.")
        if not reasons:
            reasons.append(f"Observed across {entry['learners_practiced']} learner(s); suitable for maintenance review.")
        cohort_interventions.append({
            "concept_id": entry["concept_id"],
            "concept_name": entry["concept_name"],
            "priority_score": priority,
            "sample_learners": entry["learners_practiced"],
            "total_attempts": entry["total_attempts"],
            "reason": " ".join(reasons),
            "suggested_action": (
                f"Review {entry['concept_name']} in group instruction and assign targeted reinforcement."
                if priority >= 40
                else f"Assign spaced revision check-in for {entry['concept_name']}."
            ),
        })
    cohort_interventions.sort(key=lambda x: x["priority_score"], reverse=True)

    # Recent activity (last 10 real learner attempts)
    recent_activity = [
        {
            "attempt_id": a.id,
            "user_id": a.user_id,
            "learner_name": learner_by_id[a.user_id].full_name if a.user_id in learner_by_id else f"Learner {a.user_id}",
            "concept_name": concept_by_id[a.concept_id].name if a.concept_id in concept_by_id else f"Concept {a.concept_id}",
            "is_correct": a.is_correct,
            "response_duration_ms": a.response_duration_ms,
            "created_at": a.created_at,
        }
        for a in reversed(all_attempts[-10:])
    ]

    return {
        "status": "active" if total_cohort_attempts > 0 else "insufficient_data",
        "cohort_summary": {
            "registered_learners": len(learners),
            "active_learners": len(active_learners),
            "total_sessions": len(all_sessions),
            "total_attempts": total_cohort_attempts,
            "cohort_empirical_accuracy": round(total_cohort_correct / total_cohort_attempts, 4)
            if total_cohort_attempts > 0
            else None,
        },
        "recent_activity": recent_activity,
        "concept_mastery_distribution": concept_distribution,
        "common_knowledge_gaps": common_gaps,
        "learners_requiring_support": learners_needing_support,
        "learner_summaries": learner_summaries,
        "cohort_memory": {
            "concept_retention_summary": concept_retention_summary,
            "revision_urgency_distribution": urgency_dist,
            "recorded_revision_activities_count": revision_activities_count,
            "disclaimer": "Heuristic exponential-decay estimates R(t)=M0*exp(-lambda*t) with unvalidated decay priors; not experimentally verified memory performance.",
        },
        "cohort_behaviour": {
            "confidence_calibration": cohort_calibration,
            "concept_behaviour": concept_behaviour,
            "learners_with_repeated_difficulty": learners_with_repeated_difficulty,
            "total_hints": sum(a.hint_used_count for a in all_attempts),
            "total_retries": sum(a.retry_count for a in all_attempts),
            "mean_response_ms": round(sum(a.response_duration_ms for a in all_attempts) / total_cohort_attempts, 1)
            if total_cohort_attempts > 0
            else None,
            "disclaimer": "Observed interaction patterns only; never assigned as permanent psychological traits.",
        },
        "cohort_interventions": cohort_interventions,
        "privacy_notice": "Only authorized aggregate and learner-summary fields are included. Passwords and tokens are never exposed.",
    }
