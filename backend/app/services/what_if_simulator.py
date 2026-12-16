from sqlalchemy.orm import Session

from ..models import Concept, QuestionAttempt
from .ml_bkt import bkt_step, get_bkt_params_for_concept, get_learner_bkt_profile
from .ml_retention import BASE_LAMBDA_PER_HOUR, compute_retention_value, get_learner_retention_profile


def run_what_if_simulation(
    db: Session,
    user_id: int,
    concept_id: int,
    daily_practice_minutes: int = 20,
    days_horizon: int = 7,
    assumed_accuracy: float = 0.75,
    revise_after_days: int = 2,
    strengthen_prerequisite_first: bool = False,
) -> dict:
    """
    Stateless What-If Learning Simulator starting from actual learner BKT & retention state.
    Never writes simulated results to the database or presents projections as observed performance.
    """
    concept = db.query(Concept).filter(Concept.id == concept_id).first()
    if not concept:
        return {"status": "not_found", "notes": "Concept not found."}

    attempts_count = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id == user_id, QuestionAttempt.concept_id == concept_id)
        .count()
    )

    bkt_profile = get_learner_bkt_profile(db, user_id)
    ret_profile = get_learner_retention_profile(db, user_id)
    bkt_node = next((c for c in bkt_profile["concepts"] if c["concept_id"] == concept_id), None)
    ret_node = next((e for e in ret_profile["estimates"] if e["concept_id"] == concept_id), None)

    if not bkt_node or attempts_count == 0:
        return {
            "status": "insufficient_data",
            "is_simulation": True,
            "concept_id": concept_id,
            "concept_name": concept.name,
            "notes": (
                f"No observed attempts exist yet for {concept.name}. "
                "Complete at least 1 real attempt in NEUROTRACE Learn to initialize a grounded simulation."
            ),
            "trajectory": [],
        }

    params = get_bkt_params_for_concept(db, concept_id)
    p_l = float(bkt_node["p_mastery"])
    decay_lambda = float(ret_node["decay_lambda"]) if ret_node else BASE_LAMBDA_PER_HOUR

    # Assume ~1 question per 4 minutes of focused practice (bounded 0..10/day)
    questions_per_day = max(0, min(10, round(daily_practice_minutes / 4)))
    if strengthen_prerequisite_first:
        # Modest assumed boost to effective practice accuracy when prerequisite gaps are addressed first
        effective_acc = min(0.95, assumed_accuracy + 0.08)
    else:
        effective_acc = assumed_accuracy

    trajectory = [
        {
            "day": 0,
            "projected_bkt_mastery": round(p_l, 4),
            "projected_retention": round(ret_node["estimated_retention"], 4) if ret_node else round(p_l, 4),
            "is_observed_baseline": True,
        }
    ]

    hours_since_revision = 0.0
    for day in range(1, days_horizon + 1):
        # Simulate deterministic expected sequence of questions_per_day
        if questions_per_day > 0:
            n_correct = round(questions_per_day * effective_acc)
            for idx in range(questions_per_day):
                is_c = idx < n_correct
                p_l, _ = bkt_step(p_l, is_c, params.p_t, params.p_g, params.p_s)
            hours_since_revision = 0.0
        else:
            hours_since_revision += 24.0

        # If revise_after_days is hit and daily_practice_minutes == 0, model a scheduled revision reset
        if questions_per_day == 0 and revise_after_days > 0 and day % revise_after_days == 0:
            hours_since_revision = 0.0
            decay_lambda = round(decay_lambda / 1.25, 5)

        proj_ret = compute_retention_value(p_l, decay_lambda, hours_since_revision)
        trajectory.append({
            "day": day,
            "projected_bkt_mastery": round(p_l, 4),
            "projected_retention": round(proj_ret, 4),
            "is_observed_baseline": False,
        })

    return {
        "status": "simulated",
        "is_simulation": True,
        "concept_id": concept_id,
        "concept_name": concept.name,
        "observed_baseline": {
            "attempts_count": attempts_count,
            "bkt_posterior_mastery": bkt_node["p_mastery"],
            "raw_accuracy": bkt_node["raw_accuracy"],
            "estimated_retention": ret_node["estimated_retention"] if ret_node else None,
        },
        "assumptions": {
            "daily_practice_minutes": daily_practice_minutes,
            "assumed_questions_per_day": questions_per_day,
            "assumed_accuracy": round(effective_acc, 2),
            "revise_after_days": revise_after_days,
            "strengthen_prerequisite_first": strengthen_prerequisite_first,
            "bkt_parameters": {
                "p_l0": params.p_l0,
                "p_t": params.p_t,
                "p_g": params.p_g,
                "p_s": params.p_s,
            },
            "decay_lambda_per_hour": decay_lambda,
        },
        "limitations": (
            "Hypothetical projection only — not actual learner performance and not a causal guarantee. "
            "Assumes constant BKT transition probability P(T), stationary response accuracy, and an unvalidated exponential decay prior."
        ),
        "trajectory": trajectory,
    }
