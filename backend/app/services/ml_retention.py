import math
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from ..models import (
    Concept,
    LearnerConceptMastery,
    QuestionAttempt,
    RetentionEstimate,
    RevisionActivity,
)

BASE_LAMBDA_PER_HOUR = 0.015  # ~50% retention after ~46 hours without revision (unvalidated prior)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_retention_value(m0: float, decay_lambda: float, elapsed_hours: float) -> float:
    t = max(0.0, elapsed_hours)
    return max(0.0, min(1.0, m0 * math.exp(-decay_lambda * t)))


def update_retention_for_concept(db: Session, user_id: int, concept_id: int) -> RetentionEstimate | None:
    """Update time-aware exponential-decay retention estimate R(t) = M0 * exp(-lambda * t) from real attempts & revisions."""
    attempts = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id == user_id, QuestionAttempt.concept_id == concept_id)
        .order_by(QuestionAttempt.created_at.asc())
        .all()
    )
    if not attempts:
        return None

    revisions = (
        db.query(RevisionActivity)
        .filter(
            RevisionActivity.user_id == user_id,
            RevisionActivity.concept_id == concept_id,
            RevisionActivity.status == "completed",
            RevisionActivity.completed_at.isnot(None),
        )
        .order_by(RevisionActivity.completed_at.asc())
        .all()
    )

    last_attempt_at = _ensure_utc(attempts[-1].created_at)
    last_revision_at = _ensure_utc(revisions[-1].completed_at) if revisions and revisions[-1].completed_at else None
    last_event_at = max(last_attempt_at, last_revision_at) if last_revision_at else last_attempt_at

    mastery_row = (
        db.query(LearnerConceptMastery)
        .filter(LearnerConceptMastery.user_id == user_id, LearnerConceptMastery.concept_id == concept_id)
        .first()
    )
    m0 = float(mastery_row.p_mastery) if mastery_row else (sum(1 for a in attempts if a.is_correct) / len(attempts))
    revision_count = len(revisions)
    # Revisions slow the assumed decay rate (spaced repetition effect), capped cleanly
    decay_lambda = round(BASE_LAMBDA_PER_HOUR / (1.0 + 0.35 * revision_count), 5)

    now = datetime.now(timezone.utc)
    elapsed_hours = max(0.0, (now - last_event_at).total_seconds() / 3600.0)
    estimated_r = round(compute_retention_value(m0, decay_lambda, elapsed_hours), 4)

    uncertainty_note = (
        "Exponential decay R(t) = M0 * exp(-lambda * t) uses an unvalidated prior decay parameter "
        f"(lambda={decay_lambda}/hr, {revision_count} completed revision(s)). "
        "It is a heuristic estimate, not a universal law of human memory, and has not been empirically fitted to delayed re-tests."
    )

    record = (
        db.query(RetentionEstimate)
        .filter(RetentionEstimate.user_id == user_id, RetentionEstimate.concept_id == concept_id)
        .first()
    )
    if not record:
        record = RetentionEstimate(
            user_id=user_id,
            concept_id=concept_id,
            m0=round(m0, 4),
            decay_lambda=decay_lambda,
            estimated_retention=estimated_r,
            elapsed_hours=round(elapsed_hours, 2),
            last_event_at=last_event_at,
            revision_count=revision_count,
            is_empirically_validated=False,
            uncertainty_note=uncertainty_note,
        )
        db.add(record)
    else:
        record.m0 = round(m0, 4)
        record.decay_lambda = decay_lambda
        record.estimated_retention = estimated_r
        record.elapsed_hours = round(elapsed_hours, 2)
        record.last_event_at = last_event_at
        record.revision_count = revision_count
        record.is_empirically_validated = False
        record.uncertainty_note = uncertainty_note
        record.updated_at = now

    db.flush()
    return record


def get_learner_retention_profile(db: Session, user_id: int) -> dict:
    concepts = {c.id: c for c in db.query(Concept).all()}
    practiced_concept_ids = [
        cid
        for (cid,) in db.query(QuestionAttempt.concept_id)
        .filter(QuestionAttempt.user_id == user_id)
        .distinct()
        .all()
    ]

    estimates = []
    for cid in practiced_concept_ids:
        rec = update_retention_for_concept(db, user_id, cid)
        if not rec:
            continue
        c = concepts.get(cid)
        c_attempts = (
            db.query(QuestionAttempt)
            .filter(QuestionAttempt.user_id == user_id, QuestionAttempt.concept_id == cid)
            .all()
        )
        obs_acc = round(sum(1 for a in c_attempts if a.is_correct) / len(c_attempts), 4) if c_attempts else None

        # Revision urgency & suggested next revision date (target threshold R >= 0.70)
        target_r = 0.70
        if rec.estimated_retention < 0.55:
            urgency = "high"
        elif rec.estimated_retention < target_r:
            urgency = "moderate"
        else:
            urgency = "low"

        if rec.estimated_retention <= target_r or rec.m0 <= target_r:
            suggested_next_revision_at = datetime.now(timezone.utc).isoformat()
            hours_until_threshold = 0.0
        else:
            # Solve M0 * exp(-lambda * t_target) = 0.70
            t_target_hours = -math.log(target_r / rec.m0) / max(rec.decay_lambda, 1e-6)
            remaining_hours = max(0.0, t_target_hours - rec.elapsed_hours)
            hours_until_threshold = round(remaining_hours, 1)
            suggested_next_revision_at = (
                datetime.now(timezone.utc) + timedelta(hours=remaining_hours)
            ).isoformat()

        curve_points = [
            {
                "hours": h,
                "retention": round(compute_retention_value(rec.m0, rec.decay_lambda, float(h)), 4),
            }
            for h in (0, 6, 12, 24, 48, 72, 120, 168)
        ]
        estimates.append({
            "concept_id": cid,
            "concept_name": c.name if c else f"Concept {cid}",
            "m0": rec.m0,
            "decay_lambda": rec.decay_lambda,
            "estimated_retention": rec.estimated_retention,
            "elapsed_hours": rec.elapsed_hours,
            "last_event_at": rec.last_event_at,
            "revision_count": rec.revision_count,
            "revision_urgency": urgency,
            "suggested_next_revision_at": suggested_next_revision_at,
            "hours_until_threshold": hours_until_threshold,
            "observed_attempts_count": len(c_attempts),
            "observed_empirical_accuracy": obs_acc,
            "is_empirically_validated": rec.is_empirically_validated,
            "uncertainty_note": rec.uncertainty_note,
            "forgetting_curve": curve_points,
        })
    db.commit()

    estimates.sort(key=lambda x: x["estimated_retention"])
    return {
        "formula": "R(t) = M0 * exp(-lambda * t)",
        "is_empirically_validated": False,
        "evidence_separation": {
            "observed_evidence": "Actual attempt timestamps, empirical accuracy, and completed revision counts.",
            "model_estimated": "Estimated retention R(t) and projected forgetting trajectory.",
            "unvalidated_assumptions": "Prior decay rate lambda=0.015/hr (not yet fitted against delayed re-tests).",
        },
        "disclaimer": (
            "Retention estimates use an interpretable exponential-decay heuristic anchored to BKT mastery (M0) "
            "and actual attempt/revision timestamps. Decay parameters are not yet empirically validated against longitudinal delayed re-tests."
        ),
        "estimates": estimates,
    }


def validate_retention_against_delayed_attempts(db: Session, min_delay_hours: float = 1.0) -> dict:
    """
    Audit R(t) = M0 * exp(-lambda * t) against actual delayed learner attempts (>= min_delay_hours after prior attempt).
    Never fabricates delayed-recall observations; reports insufficient_data when delayed pairs are scarce.
    """
    from .ml_bkt import bkt_step, get_bkt_params_for_concept

    attempts = (
        db.query(QuestionAttempt)
        .order_by(QuestionAttempt.user_id.asc(), QuestionAttempt.concept_id.asc(), QuestionAttempt.created_at.asc(), QuestionAttempt.id.asc())
        .all()
    )

    by_pair: dict[tuple[int, int], list[QuestionAttempt]] = {}
    for a in attempts:
        by_pair.setdefault((a.user_id, a.concept_id), []).append(a)

    observations = []
    for (_uid, cid), seq in by_pair.items():
        params = get_bkt_params_for_concept(db, cid)
        p_l = float(params.p_l0)
        for i, att in enumerate(seq):
            if i > 0:
                prev_dt = _ensure_utc(seq[i - 1].created_at)
                curr_dt = _ensure_utc(att.created_at)
                elapsed_h = max(0.0, (curr_dt - prev_dt).total_seconds() / 3600.0)
                if elapsed_h >= min_delay_hours:
                    pred_r = compute_retention_value(p_l, BASE_LAMBDA_PER_HOUR, elapsed_h)
                    actual = 1.0 if att.is_correct else 0.0
                    observations.append({
                        "concept_id": cid,
                        "elapsed_hours": round(elapsed_h, 2),
                        "predicted_retention": round(pred_r, 4),
                        "actual_correctness": int(actual),
                        "abs_error": round(abs(pred_r - actual), 4),
                        "squared_error": round((pred_r - actual) ** 2, 4),
                    })
            p_l, _ = bkt_step(p_l, bool(att.is_correct), params.p_t, params.p_g, params.p_s)

    n = len(observations)
    if n == 0:
        return {
            "status": "insufficient_data",
            "sample_size": 0,
            "min_delay_hours": min_delay_hours,
            "parameters_fitted": False,
            "decay_lambda_prior": BASE_LAMBDA_PER_HOUR,
            "mae": None,
            "brier_score": None,
            "time_intervals_hours": None,
            "observations_vs_predictions": [],
            "notes": (
                f"No delayed re-test pairs (>={min_delay_hours}h between consecutive attempts on the same concept) "
                "exist in the database yet. Decay parameter lambda remains an unvalidated heuristic prior."
            ),
        }

    elapsed_list = [o["elapsed_hours"] for o in observations]
    mae = round(sum(o["abs_error"] for o in observations) / n, 4)
    brier = round(sum(o["squared_error"] for o in observations) / n, 4)

    return {
        "status": "preliminary_evaluation" if n >= 5 else "insufficient_data",
        "sample_size": n,
        "min_delay_hours": min_delay_hours,
        "parameters_fitted": False,
        "decay_lambda_prior": BASE_LAMBDA_PER_HOUR,
        "mae": mae,
        "brier_score": brier,
        "time_intervals_hours": {
            "min_hours": min(elapsed_list),
            "max_hours": max(elapsed_list),
            "mean_hours": round(sum(elapsed_list) / n, 2),
        },
        "observations_vs_predictions": observations[:50],
        "notes": (
            f"Evaluated {n} delayed attempt pair(s) (>= {min_delay_hours}h) against unvalidated prior lambda={BASE_LAMBDA_PER_HOUR}/hr. "
            + ("Need >=5 delayed pairs for preliminary statistical summary." if n < 5 else "Parameters are heuristic priors, not empirically fitted.")
        ),
    }
