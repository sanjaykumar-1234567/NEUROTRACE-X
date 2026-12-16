import json
from typing import Literal
from sqlalchemy.orm import Session

from ..models import Concept, ConceptPrerequisite, Question, QuestionAttempt
from .ml_bkt import get_learner_bkt_profile
from .ml_retention import get_learner_retention_profile

PracticeMode = Literal[
    "weak_concept_reinforcement",
    "prerequisite_strengthening",
    "mixed_practice",
    "revision_practice",
    "challenge_practice",
]

DIFFICULTY_ORDER = {"easy": 1, "medium": 2, "hard": 3}


def recommend_practice_questions(
    db: Session,
    user_id: int,
    mode: PracticeMode = "mixed_practice",
    limit: int = 5,
) -> dict:
    """
    Recommend questions tailored to the learner's mastery, difficulty, recent mistakes,
    prerequisite readiness, and prior question exposure.
    """
    all_questions = (
        db.query(Question, Concept)
        .join(Concept, Question.concept_id == Concept.id)
        .order_by(Concept.difficulty_level.asc(), Question.id.asc())
        .all()
    )
    attempts = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id == user_id)
        .order_by(QuestionAttempt.created_at.asc(), QuestionAttempt.id.asc())
        .all()
    )

    bkt_profile = get_learner_bkt_profile(db, user_id)
    ret_profile = get_learner_retention_profile(db, user_id)
    bkt_by_cid = {c["concept_id"]: c for c in bkt_profile["concepts"]}
    ret_by_cid = {e["concept_id"]: e for e in ret_profile["estimates"]}

    prereq_rows = db.query(ConceptPrerequisite).all()
    prereqs_by_cid: dict[int, list[int]] = {}
    is_prereq_of: set[int] = set()
    for p in prereq_rows:
        prereqs_by_cid.setdefault(p.concept_id, []).append(p.prerequisite_concept_id)
        is_prereq_of.add(p.prerequisite_concept_id)

    attempts_by_qid: dict[int, list[QuestionAttempt]] = {}
    for a in attempts:
        attempts_by_qid.setdefault(a.question_id, []).append(a)

    scored = []
    for q, concept in all_questions:
        cid = concept.id
        bkt_info = bkt_by_cid.get(cid, {})
        p_mastery = float(bkt_info.get("p_mastery", 0.25))
        ret_info = ret_by_cid.get(cid)
        est_ret = float(ret_info["estimated_retention"]) if ret_info else p_mastery

        q_attempts = attempts_by_qid.get(q.id, [])
        already_mastered_q = bool(q_attempts and q_attempts[-1].is_correct)
        last_wrong_q = bool(q_attempts and not q_attempts[-1].is_correct)
        exposure_penalty = 0.45 if already_mastered_q else (0.10 * len(q_attempts))

        q_diff = DIFFICULTY_ORDER.get(q.difficulty, 2)
        score = 0.0
        reasons = []

        if mode == "weak_concept_reinforcement":
            score = (1.0 - p_mastery) * 1.2 + (0.35 if last_wrong_q else 0.0) - exposure_penalty
            reasons.append(f"Targets concept mastery gap (BKT P(L)={p_mastery:.2f}).")
        elif mode == "prerequisite_strengthening":
            prereq_bonus = 0.60 if cid in is_prereq_of else 0.0
            score = prereq_bonus + (1.0 - p_mastery) * 0.8 - exposure_penalty
            reasons.append(
                "Foundational prerequisite concept" if cid in is_prereq_of else "Supporting concept"
            )
            reasons.append(f"(BKT P(L)={p_mastery:.2f}).")
        elif mode == "revision_practice":
            score = (1.0 - est_ret) * 1.1 + (0.25 if q_attempts else 0.0) - (0.20 if already_mastered_q else 0.0)
            reasons.append(
                f"Estimated retention R(t)={est_ret:.2f}." if ret_info else "Not yet practiced."
            )
        elif mode == "challenge_practice":
            diff_bonus = 0.35 * q_diff
            score = diff_bonus + p_mastery * 0.4 - exposure_penalty
            reasons.append(f"Difficulty '{q.difficulty}' selected for challenge (P(L)={p_mastery:.2f}).")
        else:  # mixed_practice
            score = (1.0 - p_mastery) * 0.5 + (1.0 - est_ret) * 0.4 + (0.30 if last_wrong_q else 0.0) - exposure_penalty
            reasons.append(f"Balanced selection (P(L)={p_mastery:.2f}, R(t)={est_ret:.2f}).")

        if last_wrong_q:
            reasons.append("Previously answered incorrectly — prioritized for follow-up.")
        elif not q_attempts:
            reasons.append("Unseen question.")

        scored.append({
            "score": round(score, 4),
            "question": {
                "id": q.id,
                "course_id": q.course_id,
                "concept_id": q.concept_id,
                "concept_name": concept.name,
                "concept_slug": concept.slug,
                "prompt": q.prompt,
                "options": json.loads(q.options_json),
                "difficulty": q.difficulty,
                "has_hint": bool(q.hint_text),
                "source_provenance": q.source_provenance,
            },
            "selection_reason": " ".join(reasons),
            "concept_bkt_mastery": round(p_mastery, 4),
            "concept_estimated_retention": round(est_ret, 4) if ret_info else None,
            "prior_attempts_on_question": len(q_attempts),
        })

    scored.sort(key=lambda x: x["score"], reverse=True)
    return {
        "mode": mode,
        "total_available": len(scored),
        "recommendations": scored[:limit],
    }
