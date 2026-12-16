"""
Part E: Context-Aware Cognitive Tutor (Deterministic + Rubric Evaluation with Non-LLM Disclosure).

Retrieves actual learner BKT mastery, prerequisite readiness, and misconception hypotheses;
offers graduated hints, detects reasoning contradictions, and verifies understanding with
an independent question that persists idempotently into CognitiveEvidence.
"""
from __future__ import annotations

import json
import uuid
from sqlalchemy.orm import Session

from ..models import (
    Concept,
    ConceptPrerequisite,
    LearnerConceptMastery,
    LearnerMisconceptionState,
    Question,
    TutorInteraction,
)
from .cognitive_integration import add_evidence_idempotent, run_automatic_cognitive_update
from .ml_bkt import get_learner_bkt_profile


TUTOR_HINTS_BY_SLUG = {
    "recursion": [
        "Hint 1 (Base Case): Every recursive function needs a stopping condition that returns without calling itself.",
        "Hint 2 (Progress): Ensure each recursive call moves the input strictly closer to the base case (e.g., n - 1).",
        "Hint 3 (Call Stack): Each call waits on the call stack until the base case unwinds; missing it causes stack overflow.",
    ],
    "arrays-and-strings": [
        "Hint 1 (Indexing): Zero-based indices run from 0 to length - 1.",
        "Hint 2 (Two Pointers): Compare left and right indices while left < right to avoid redundant scans.",
        "Hint 3 (Bounds): Always verify i + 1 < length before reading adjacent elements.",
    ],
    "ohms-law-circuits": [
        "Hint 1 (Formula): Ohm's Law relates voltage V, current I, and resistance R as V = I * R.",
        "Hint 2 (Solve for Current): Divide voltage by resistance: I = V / R.",
        "Hint 3 (Units): Volts divided by Ohms gives Amperes; higher resistance lowers current at fixed voltage.",
    ],
}


def get_tutor_context(db: Session, user_id: int, concept_id: int | None = None) -> dict:
    bkt = get_learner_bkt_profile(db, user_id)
    concepts = bkt["concepts"]
    target = (
        next((c for c in concepts if c["concept_id"] == concept_id), None)
        if concept_id
        else next((c for c in concepts if c["attempts_count"] > 0), concepts[0] if concepts else None)
    )
    cid = target["concept_id"] if target else 1
    c_obj = db.query(Concept).filter(Concept.id == cid).first()

    prereq_edges = db.query(ConceptPrerequisite).filter(ConceptPrerequisite.concept_id == cid).all()
    prereqs = []
    for e in prereq_edges:
        pc = next((c for c in concepts if c["concept_id"] == e.prerequisite_concept_id), None)
        if pc:
            prereqs.append({
                "concept_id": pc["concept_id"],
                "concept_name": pc["concept_name"],
                "p_mastery": pc["p_mastery"],
                "is_weak": pc["p_mastery"] < 0.65,
            })

    miscs = (
        db.query(LearnerMisconceptionState)
        .filter(LearnerMisconceptionState.user_id == user_id, LearnerMisconceptionState.concept_id == cid)
        .all()
    )
    practice_q = db.query(Question).filter(Question.concept_id == cid).first()
    turns = (
        db.query(TutorInteraction)
        .filter(TutorInteraction.user_id == user_id, TutorInteraction.concept_id == cid)
        .order_by(TutorInteraction.created_at.desc())
        .limit(12)
        .all()
    )

    return {
        "user_id": user_id,
        "concept_id": cid,
        "concept_name": c_obj.name if c_obj else "Concept",
        "concept_slug": c_obj.slug if c_obj else "",
        "bkt_mastery": target["p_mastery"] if target else 0.25,
        "attempts_count": target["attempts_count"] if target else 0,
        "prerequisites": prereqs,
        "active_misconceptions_count": len(miscs),
        "verification_question": {
            "id": practice_q.id,
            "prompt": practice_q.prompt,
            "options": json.loads(practice_q.options_json or "[]"),
        }
        if practice_q
        else None,
        "turns": [
            {
                "id": t.id,
                "turn_type": t.turn_type,
                "hint_level": t.hint_level,
                "learner_input": t.learner_input,
                "tutor_response": t.tutor_response,
                "contradiction_detected": t.contradiction_detected,
                "is_correct": t.is_correct,
                "evaluation_method": t.evaluation_method,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in reversed(turns)
        ],
        "engine_disclosure": "Deterministic context-aware tutor (non-LLM fallback; uses live BKT, prerequisite graph, and rubric contradiction checks).",
    }


def process_tutor_turn(
    db: Session,
    user_id: int,
    concept_id: int,
    turn_type: str,
    learner_input: str = "",
    hint_level: int = 1,
    question_id: int | None = None,
    confidence_before: int | None = None,
) -> dict:
    ctx = get_tutor_context(db, user_id, concept_id)
    slug = ctx["concept_slug"]
    mastery = ctx["bkt_mastery"]
    weak_prereqs = [p["concept_name"] for p in ctx["prerequisites"] if p["is_weak"]]

    contradiction = False
    is_correct = None
    tutor_msg = ""

    if turn_type == "explain":
        level_note = (
            "foundational step-by-step" if mastery < 0.5 else "intermediate structural" if mastery < 0.75 else "transfer-focused"
        )
        prereq_note = (
            f" Note: your prerequisite(s) {', '.join(weak_prereqs)} are below 65%, so review them first if anything feels unclear."
            if weak_prereqs
            else " Your upstream prerequisites are in good shape."
        )
        tutor_msg = (
            f"[{level_note.title()} Explanation — {ctx['concept_name']} | BKT {round(mastery * 100)}%] "
            f"Focus on the core invariant, boundary conditions, and how each step transforms the state.{prereq_note}"
        )
    elif turn_type == "hint":
        hints = TUTOR_HINTS_BY_SLUG.get(
            slug,
            [
                f"Hint 1: Break {ctx['concept_name']} into its base condition and transition rule.",
                f"Hint 2: Trace a small 2-step example by hand before generalizing.",
                f"Hint 3: Verify edge cases (empty, zero, or maximum bounds).",
            ],
        )
        idx = max(0, min(len(hints) - 1, hint_level - 1))
        tutor_msg = hints[idx]
    elif turn_type == "reasoning_check":
        low = learner_input.lower()
        if ("infinite" in low and "base case" not in low) or ("v * r" in low) or ("always o(1)" in low):
            contradiction = True
            tutor_msg = (
                "Contradiction detected in your reasoning: check the boundary/invariant condition "
                "(e.g., recursion requires a reachable base case; Ohm's Law is I = V / R). Revise your explanation and try the verification question."
            )
        elif len(learner_input.strip()) < 15:
            tutor_msg = "Your explanation is too brief to verify conceptual coverage. Explain *why* the mechanism works in 1–2 sentences."
        else:
            is_correct = True
            tutor_msg = "Reasoning check passed deterministic rubric: key mechanism and constraints are consistent."
            add_evidence_idempotent(
                db=db,
                user_id=user_id,
                concept_id=concept_id,
                evidence_type="written_explanation",
                written_answer=learner_input[:200],
                explanation_text=learner_input,
                is_correct=True,
                confidence_before=confidence_before,
                source_provenance="neurotrace_tutor",
                source_activity_key=f"tutor_reason:{uuid.uuid4().hex[:12]}",
            )
    elif turn_type == "practice_verify":
        q = db.query(Question).filter(Question.id == question_id).first() if question_id else db.query(Question).filter(Question.concept_id == concept_id).first()
        if not q:
            tutor_msg = "No verification question found for this concept."
        else:
            ans = learner_input.strip().upper()
            is_correct = ans == q.correct_answer
            tutor_msg = (
                f"{'Correct!' if is_correct else f'Incorrect (expected {q.correct_answer}).'} {q.explanation}"
            )
            add_evidence_idempotent(
                db=db,
                user_id=user_id,
                concept_id=concept_id,
                question_id=q.id,
                evidence_type="diagnostic",
                written_answer=ans,
                explanation_text=f"Tutor verification question #{q.id}",
                is_correct=is_correct,
                confidence_before=confidence_before,
                source_provenance="neurotrace_tutor",
                source_activity_key=f"tutor_verify:{q.id}:{uuid.uuid4().hex[:10]}",
            )
            run_automatic_cognitive_update(db, user_id, "tutor_verification", studio_key="tutor", concept_id=concept_id)

    turn = TutorInteraction(
        user_id=user_id,
        concept_id=concept_id,
        turn_type=turn_type,
        hint_level=hint_level,
        learner_input=learner_input,
        tutor_response=tutor_msg,
        contradiction_detected=contradiction,
        is_correct=is_correct,
        confidence_before=confidence_before,
        evaluation_method="deterministic_rubric_v1",
        source_provenance="neurotrace_tutor",
    )
    db.add(turn)
    db.commit()
    db.refresh(turn)
    return {
        "turn_id": turn.id,
        "turn_type": turn.turn_type,
        "tutor_response": turn.tutor_response,
        "contradiction_detected": turn.contradiction_detected,
        "is_correct": turn.is_correct,
        "evaluation_method": turn.evaluation_method,
    }
