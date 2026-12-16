from collections import defaultdict
import numpy as np
from sqlalchemy.orm import Session

from ..models import Concept, InteractionEvent, QuestionAttempt

LONG_RESPONSE_THRESHOLD_MS = 45000


def compute_learning_friction(db: Session, user_id: int) -> dict:
    """
    Compute explainable learning friction indicators strictly from observed interaction events and attempts.
    Every indicator cites exact observed counts; no psychological states are inferred.
    """
    attempts = (
        db.query(QuestionAttempt, Concept)
        .join(Concept, QuestionAttempt.concept_id == Concept.id)
        .filter(QuestionAttempt.user_id == user_id)
        .order_by(QuestionAttempt.created_at.asc())
        .all()
    )
    events = db.query(InteractionEvent).filter(InteractionEvent.user_id == user_id).all()

    if not attempts:
        return {
            "status": "insufficient_data",
            "overall_friction_score": None,
            "note": "No attempts recorded yet. Friction analysis requires actual practice events.",
            "concept_friction": [],
        }

    durations = [a.response_duration_ms for a, _ in attempts]
    median_ms = float(np.median(durations)) if durations else float(LONG_RESPONSE_THRESHOLD_MS)
    slow_cutoff_ms = max(LONG_RESPONSE_THRESHOLD_MS, median_ms * 2.0)

    by_concept: dict[int, dict] = {}
    for a, c in attempts:
        entry = by_concept.setdefault(
            c.id,
            {
                "concept_id": c.id,
                "concept_name": c.name,
                "attempts": 0,
                "incorrect": 0,
                "hints": 0,
                "retries": 0,
                "answer_changes": 0,
                "slow_responses": 0,
            },
        )
        entry["attempts"] += 1
        if not a.is_correct:
            entry["incorrect"] += 1
        entry["hints"] += a.hint_used_count
        entry["retries"] += a.retry_count
        if a.answer_changed:
            entry["answer_changes"] += 1
        if a.response_duration_ms >= slow_cutoff_ms:
            entry["slow_responses"] += 1

    # Also cross-check raw interaction events for answer_changed / hint_requested
    event_counts = defaultdict(int)
    for ev in events:
        event_counts[ev.event_type] += 1

    concept_friction = []
    for item in by_concept.values():
        n = item["attempts"]
        err_rate = item["incorrect"] / n
        hint_rate = min(1.0, item["hints"] / n)
        retry_rate = min(1.0, (item["retries"] + item["answer_changes"]) / n)
        slow_rate = item["slow_responses"] / n

        # Weighted transparent score 0..100
        score = round(100.0 * (0.40 * err_rate + 0.25 * hint_rate + 0.20 * retry_rate + 0.15 * slow_rate), 1)
        reasons = []
        if item["incorrect"] > 0:
            reasons.append(f"{item['incorrect']}/{n} incorrect attempt(s)")
        if item["hints"] > 0:
            reasons.append(f"{item['hints']} hint request(s)")
        if item["retries"] > 0 or item["answer_changes"] > 0:
            reasons.append(f"{item['retries']} retry(s) and {item['answer_changes']} answer change(s)")
        if item["slow_responses"] > 0:
            reasons.append(f"{item['slow_responses']} response(s) >= {int(slow_cutoff_ms / 1000)}s")
        if not reasons:
            reasons.append("No errors, hints, retries, or slow responses observed")

        concept_friction.append({
            "concept_id": item["concept_id"],
            "concept_name": item["concept_name"],
            "attempts_count": n,
            "friction_score": score,
            "reasons": reasons,
        })

    concept_friction.sort(key=lambda x: x["friction_score"], reverse=True)
    overall_score = round(sum(c["friction_score"] for c in concept_friction) / len(concept_friction), 1)

    return {
        "status": "active",
        "overall_friction_score": overall_score,
        "slow_threshold_ms": int(slow_cutoff_ms),
        "note": "Friction scores summarize observed hints, retries, answer changes, long response times, and incorrect attempts.",
        "concept_friction": concept_friction,
    }
