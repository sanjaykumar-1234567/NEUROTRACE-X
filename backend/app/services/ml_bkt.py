from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session

from ..models import (
    BKTParameters,
    Concept,
    LearnerConceptMastery,
    MasterySnapshot,
    ModelVersion,
    QuestionAttempt,
)

MIN_OBSERVATIONS_FOR_ACTIVE_MASTERY = 3


def bkt_step(
    p_l_prev: float,
    is_correct: bool,
    p_t: float,
    p_g: float,
    p_s: float,
) -> tuple[float, float]:
    """
    Perform one Bayesian Knowledge Tracing update step.
    Returns (p_l_new, p_correct_pred_before_step).
    """
    p_correct_pred = p_l_prev * (1.0 - p_s) + (1.0 - p_l_prev) * p_g

    if is_correct:
        num = p_l_prev * (1.0 - p_s)
        den = num + (1.0 - p_l_prev) * p_g
    else:
        num = p_l_prev * p_s
        den = num + (1.0 - p_l_prev) * (1.0 - p_g)

    p_l_given_obs = (num / den) if den > 1e-12 else p_l_prev
    p_l_new = p_l_given_obs + (1.0 - p_l_given_obs) * p_t
    return max(0.001, min(0.999, p_l_new)), max(0.001, min(0.999, p_correct_pred))


def get_bkt_params_for_concept(db: Session, concept_id: Optional[int] = None) -> BKTParameters:
    if concept_id is not None:
        specific = db.query(BKTParameters).filter(BKTParameters.concept_id == concept_id).first()
        if specific:
            return specific
    default = db.query(BKTParameters).filter(BKTParameters.concept_id.is_(None)).first()
    if default:
        return default
    # Fallback object if not yet seeded
    return BKTParameters(concept_id=None, p_l0=0.25, p_t=0.15, p_g=0.20, p_s=0.10)


def _build_bkt_explanation(
    concept_name: str,
    p_mastery: float,
    attempts_count: int,
    correct_count: int,
    params: BKTParameters,
) -> tuple[str, str]:
    if attempts_count == 0:
        return (
            "insufficient_data",
            f"No attempts recorded for {concept_name}; showing prior P(L0)={params.p_l0:.2f}.",
        )
    if attempts_count < MIN_OBSERVATIONS_FOR_ACTIVE_MASTERY:
        return (
            "insufficient_data",
            f"Only {attempts_count} attempt(s) recorded ({correct_count} correct). "
            f"Posterior P(L)={p_mastery:.2f} accounts for guess P(G)={params.p_g:.2f} and slip P(S)={params.p_s:.2f}, "
            f"but >= {MIN_OBSERVATIONS_FOR_ACTIVE_MASTERY} observations are recommended for stable estimation.",
        )
    return (
        "active",
        f"Estimated mastery P(L)={p_mastery:.2f} across {attempts_count} attempts ({correct_count} correct) "
        f"using BKT parameters P(L0)={params.p_l0:.2f}, P(T)={params.p_t:.2f}, P(G)={params.p_g:.2f}, P(S)={params.p_s:.2f}.",
    )


def recompute_learner_bkt_for_concept(
    db: Session,
    user_id: int,
    concept_id: int,
    rebuild_history: bool = False,
) -> LearnerConceptMastery:
    """Recompute BKT mastery chronologically from all recorded attempts for (user_id, concept_id)."""
    concept = db.query(Concept).filter(Concept.id == concept_id).first()
    params = get_bkt_params_for_concept(db, concept_id)
    bkt_model = db.query(ModelVersion).filter(ModelVersion.name == "bkt_standard").first()

    attempts = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id == user_id, QuestionAttempt.concept_id == concept_id)
        .order_by(QuestionAttempt.created_at.asc(), QuestionAttempt.id.asc())
        .all()
    )

    if rebuild_history:
        db.query(MasterySnapshot).filter(
            MasterySnapshot.user_id == user_id,
            MasterySnapshot.concept_id == concept_id,
            MasterySnapshot.estimation_method == "bkt_standard",
        ).delete(synchronize_session=False)

    p_l = float(params.p_l0)
    running_correct = 0
    for idx, att in enumerate(attempts, start=1):
        p_l, _ = bkt_step(p_l, bool(att.is_correct), params.p_t, params.p_g, params.p_s)
        if att.is_correct:
            running_correct += 1
        if rebuild_history:
            db.add(
                MasterySnapshot(
                    user_id=user_id,
                    concept_id=concept_id,
                    mastery_score=round(p_l, 4),
                    attempts_count=idx,
                    accuracy_rate=round(running_correct / idx, 4),
                    estimation_method="bkt_standard",
                    model_version_id=bkt_model.id if bkt_model else None,
                    computed_at=att.created_at,
                )
            )

    attempts_count = len(attempts)
    correct_count = running_correct
    accuracy_rate = round(correct_count / attempts_count, 4) if attempts_count > 0 else 0.0
    status, explanation = _build_bkt_explanation(
        concept.name if concept else f"Concept {concept_id}",
        p_l,
        attempts_count,
        correct_count,
        params,
    )

    record = (
        db.query(LearnerConceptMastery)
        .filter(LearnerConceptMastery.user_id == user_id, LearnerConceptMastery.concept_id == concept_id)
        .first()
    )
    if not record:
        record = LearnerConceptMastery(
            user_id=user_id,
            concept_id=concept_id,
            p_mastery=round(p_l, 4),
            attempts_count=attempts_count,
            correct_count=correct_count,
            estimation_status=status,
            explanation=explanation,
            model_version_id=bkt_model.id if bkt_model else None,
        )
        db.add(record)
    else:
        record.p_mastery = round(p_l, 4)
        record.attempts_count = attempts_count
        record.correct_count = correct_count
        record.estimation_status = status
        record.explanation = explanation
        record.model_version_id = bkt_model.id if bkt_model else None
        record.updated_at = datetime.now(timezone.utc)

    if not rebuild_history and attempts_count > 0:
        db.add(
            MasterySnapshot(
                user_id=user_id,
                concept_id=concept_id,
                mastery_score=round(p_l, 4),
                attempts_count=attempts_count,
                accuracy_rate=accuracy_rate,
                estimation_method="bkt_standard",
                model_version_id=bkt_model.id if bkt_model else None,
            )
        )
    db.flush()
    return record


def recompute_bkt_for_user(db: Session, user_id: int, concept_id: Optional[int] = None) -> int:
    """Explicitly recompute BKT mastery and snapshot history from persisted attempts for a user."""
    query = db.query(QuestionAttempt.concept_id).filter(QuestionAttempt.user_id == user_id)
    if concept_id is not None:
        query = query.filter(QuestionAttempt.concept_id == concept_id)
    concept_ids = [cid for (cid,) in query.distinct().all()]
    for cid in concept_ids:
        recompute_learner_bkt_for_concept(db, user_id, cid, rebuild_history=True)
    db.commit()
    return len(concept_ids)


def backfill_missing_bkt_states(db: Session) -> int:
    """Safely backfill BKT mastery and bkt_standard snapshots for any persisted attempts missing them."""
    pairs = db.query(QuestionAttempt.user_id, QuestionAttempt.concept_id).distinct().all()
    recomputed = 0
    for uid, cid in pairs:
        att_count = (
            db.query(QuestionAttempt)
            .filter(QuestionAttempt.user_id == uid, QuestionAttempt.concept_id == cid)
            .count()
        )
        mastery_row = (
            db.query(LearnerConceptMastery)
            .filter(LearnerConceptMastery.user_id == uid, LearnerConceptMastery.concept_id == cid)
            .first()
        )
        bkt_snap_count = (
            db.query(MasterySnapshot)
            .filter(
                MasterySnapshot.user_id == uid,
                MasterySnapshot.concept_id == cid,
                MasterySnapshot.estimation_method == "bkt_standard",
            )
            .count()
        )
        if not mastery_row or mastery_row.attempts_count != att_count or bkt_snap_count != att_count:
            recompute_learner_bkt_for_concept(db, uid, cid, rebuild_history=True)
            recomputed += 1
    if recomputed > 0:
        db.commit()
    return recomputed


def get_learner_bkt_profile(db: Session, user_id: int) -> dict:
    """Return full BKT mastery profile across all concepts for a learner."""
    concepts = db.query(Concept).order_by(Concept.difficulty_level.asc(), Concept.id.asc()).all()
    bkt_model = db.query(ModelVersion).filter(ModelVersion.name == "bkt_standard").first()
    default_params = get_bkt_params_for_concept(db, None)

    existing_rows = {
        r.concept_id: r
        for r in db.query(LearnerConceptMastery).filter(LearnerConceptMastery.user_id == user_id).all()
    }

    concept_masteries = []
    for c in concepts:
        row = existing_rows.get(c.id)
        params = get_bkt_params_for_concept(db, c.id)
        if row:
            concept_masteries.append({
                "concept_id": c.id,
                "slug": c.slug,
                "name": c.name,
                "difficulty_level": c.difficulty_level,
                "p_mastery": round(row.p_mastery, 4),
                "attempts_count": row.attempts_count,
                "correct_count": row.correct_count,
                "raw_accuracy": round(row.correct_count / row.attempts_count, 4) if row.attempts_count > 0 else None,
                "estimation_status": row.estimation_status,
                "explanation": row.explanation,
                "updated_at": row.updated_at,
            })
        else:
            status, explanation = _build_bkt_explanation(c.name, params.p_l0, 0, 0, params)
            concept_masteries.append({
                "concept_id": c.id,
                "slug": c.slug,
                "name": c.name,
                "difficulty_level": c.difficulty_level,
                "p_mastery": round(params.p_l0, 4),
                "attempts_count": 0,
                "correct_count": 0,
                "raw_accuracy": None,
                "estimation_status": status,
                "explanation": explanation,
                "updated_at": None,
            })

    return {
        "user_id": user_id,
        "model_name": bkt_model.name if bkt_model else "bkt_standard",
        "model_version": bkt_model.version if bkt_model else "1.0.0",
        "default_parameters": {
            "p_l0": default_params.p_l0,
            "p_t": default_params.p_t,
            "p_g": default_params.p_g,
            "p_s": default_params.p_s,
        },
        "concepts": concept_masteries,
    }
