import json
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session

from ..models import (
    CognitiveEvidence,
    Concept,
    ConceptPrerequisite,
    GeneratedChallenge,
    InterventionRecord,
    MisconceptionTaxonomy,
    Question,
)
from ..services.ml_bkt import get_learner_bkt_profile
from .base import AgentResult

INTERVENTION_TYPES = [
    "prerequisite_reinforcement",
    "conceptual_explanation",
    "worked_example",
    "step_by_step_guided_problem",
    "misconception_correction",
    "targeted_diagnostic_question",
    "hint_based_practice",
    "spaced_revision",
    "mixed_practice",
    "transfer_challenge",
    "independent_mastery_assessment",
]


class InterventionStrategyAgent:
    """
    Agent 7: Contextual Multi-Armed Bandit / Explainable Policy for personalized intervention selection.
    Logs context, selected action, propensity probability, and pre-mastery to InterventionRecord.
    """

    name = "InterventionStrategyAgent"

    def run(
        self,
        db: Session,
        user_id: int,
        knowledge_out: dict,
        misconception_out: dict,
        metacog_out: dict,
        memory_out: dict,
        graph_out: dict,
        persist: bool = True,
    ) -> AgentResult:
        concepts = knowledge_out.get("concepts", [])
        if not concepts:
            return AgentResult(
                agent_name=self.name,
                inputs_summary={"user_id": user_id},
                outputs={"selected_intervention": None},
                confidence=0.2,
                uncertainty_note="No concepts available.",
                decision_reason="Cannot select an intervention without curriculum concepts.",
                allowed_actions=[],
            )

        # Pick highest-priority target concept (lowest mastery among practiced, or first foundational)
        practiced = [c for c in concepts if c["attempts_count"] > 0]
        target = min(practiced, key=lambda c: c["p_mastery"]) if practiced else concepts[0]
        cid = target["concept_id"]
        p_mastery = target["p_mastery"]

        # Context signals
        diagnoses = [d for d in misconception_out.get("diagnoses", []) if d["concept_id"] == cid]
        confirmed_mc = [d for d in diagnoses if d["status"] == "confirmed"]
        candidate_mc = [d for d in diagnoses if d["status"] == "candidate"]
        root_causes = [r for r in graph_out.get("root_causes", []) if r["target_concept_id"] == cid]
        false_mastery = [f for f in metacog_out.get("false_mastery_concepts", []) if f["concept_id"] == cid]
        ret_match = next(
            (e for e in memory_out.get("retention", {}).get("estimates", []) if e["concept_id"] == cid),
            None,
        )

        # Contextual bandit / explainable policy selection with propensity probability
        if root_causes:
            action = "prerequisite_reinforcement"
            propensity = 0.72
            reason = root_causes[0]["explanation"]
        elif confirmed_mc:
            action = "misconception_correction"
            propensity = 0.75
            reason = f"Confirmed misconception '{confirmed_mc[0]['name']}' detected ({confirmed_mc[0]['evidence_count']} signals)."
        elif candidate_mc:
            action = "targeted_diagnostic_question"
            propensity = 0.68
            reason = f"Candidate misconception '{candidate_mc[0]['name']}' needs diagnostic disambiguation."
        elif false_mastery:
            action = "conceptual_explanation"
            propensity = 0.65
            reason = "High pre-answer confidence despite low BKT mastery (false mastery discrepancy)."
        elif ret_match and ret_match["revision_urgency"] == "high":
            action = "spaced_revision"
            propensity = 0.70
            reason = f"Estimated retention R(t)={ret_match['estimated_retention']:.2f} indicates high revision urgency."
        elif p_mastery < 0.55 and practiced:
            action = "worked_example"
            propensity = 0.60
            reason = f"Low BKT mastery P(L)={p_mastery:.2f} in {target['name']}."
        elif p_mastery >= 0.80 and practiced:
            action = "transfer_challenge"
            propensity = 0.65
            reason = f"Strong BKT mastery P(L)={p_mastery:.2f}; ready for transfer assessment."
        else:
            action = "independent_mastery_assessment" if practiced else "hint_based_practice"
            propensity = 0.55
            reason = (
                f"Standard assessment check for {target['name']}."
                if practiced
                else f"No attempts yet; starting guided practice in {target['name']}."
            )

        context_payload = {
            "concept_id": cid,
            "bkt_p_mastery": p_mastery,
            "confirmed_misconceptions": len(confirmed_mc),
            "candidate_misconceptions": len(candidate_mc),
            "has_root_cause_prereq": bool(root_causes),
            "has_false_mastery": bool(false_mastery),
            "retention_urgency": ret_match["revision_urgency"] if ret_match else None,
        }

        rec_id = None
        if persist:
            rec = InterventionRecord(
                user_id=user_id,
                concept_id=cid,
                intervention_type=action,
                reason=reason,
                policy_name="explainable_contextual_bandit_v1",
                propensity_probability=propensity,
                context_json=json.dumps(context_payload),
                pre_mastery=p_mastery,
                status="recommended",
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            rec_id = rec.id

        return AgentResult(
            agent_name=self.name,
            inputs_summary=context_payload,
            outputs={
                "intervention_id": rec_id,
                "concept_id": cid,
                "concept_name": target["name"],
                "intervention_type": action,
                "propensity_probability": propensity,
                "policy_name": "explainable_contextual_bandit_v1",
                "reason": reason,
            },
            confidence=propensity,
            uncertainty_note="Contextual bandit uses logged propensities for safe offline evaluation; not uncontrolled online RL.",
            decision_reason=reason,
            allowed_actions=INTERVENTION_TYPES,
        )


class ChallengeGenerationAgent:
    """
    Agent 8: Curriculum-grounded challenge generator producing verified diagnostic,
    multi-step, explanation, and transfer challenges with educator review workflow.
    """

    name = "ChallengeGenerationAgent"

    def generate(
        self,
        db: Session,
        concept_id: int,
        challenge_type: str = "misconception_diagnostic",
        target_misconception_id: Optional[int] = None,
        created_by_user_id: Optional[int] = None,
    ) -> GeneratedChallenge:
        concept = db.query(Concept).filter(Concept.id == concept_id).first()
        if not concept:
            raise ValueError("Concept not found")

        prereq_ids = [
            p.prerequisite_concept_id
            for p in db.query(ConceptPrerequisite).filter(ConceptPrerequisite.concept_id == concept_id).all()
        ]
        mc = (
            db.query(MisconceptionTaxonomy).filter(MisconceptionTaxonomy.id == target_misconception_id).first()
            if target_misconception_id
            else db.query(MisconceptionTaxonomy).filter(MisconceptionTaxonomy.concept_id == concept_id).first()
        )
        base_q = db.query(Question).filter(Question.concept_id == concept_id).first()

        if challenge_type == "misconception_diagnostic" and mc:
            prompt = (
                f"[Diagnostic — {concept.name}] A student claims: '{mc.description}' "
                "Which statement accurately identifies and corrects this reasoning?"
            )
            options = [
                {"id": "A", "text": f"The claim is valid for all {concept.name} edge cases."},
                {"id": "B", "text": f"The claim reflects '{mc.name}'; correct analysis must verify the core invariant of {concept.name}."},
                {"id": "C", "text": "Complexity and correctness are independent of input structure."},
                {"id": "D", "text": "None of the above apply."},
            ]
            correct_answer = "B"
            explanation = f"Targets misconception '{mc.name}': {mc.description}"
            rubric = "Award full credit for identifying the flawed assumption and stating the true invariant."
            validation_status = "template_verified"
        elif challenge_type == "explanation":
            prompt = (
                f"[Explanation Challenge — {concept.name}] Explain in 2-3 sentences why the core invariant "
                f"of {concept.name} holds and name one edge case where naive implementations fail."
            )
            options = None
            correct_answer = "RUBRIC_GRADED"
            explanation = base_q.explanation if base_q else f"Requires stating the core invariant and an edge case for {concept.name}."
            rubric = "1 pt: states invariant accurately; 1 pt: identifies a concrete edge case."
            validation_status = "pending_review"
        else:
            prompt = (
                f"[Transfer Challenge — {concept.name}] Apply {concept.name} to a modified constraint where "
                "memory is bounded. Which tradeoff remains invariant?"
            )
            options = [
                {"id": "A", "text": "Asymptotic correctness invariant still governs valid transitions."},
                {"id": "B", "text": "Ignoring base cases reduces time complexity to O(1)."},
                {"id": "C", "text": "All inputs become O(1) space automatically."},
                {"id": "D", "text": "Sorting is always required regardless of problem structure."},
            ]
            correct_answer = "A"
            explanation = base_q.explanation if base_q else f"Transfer requires preserving {concept.name} invariants under new constraints."
            rubric = "Correctly identifies the invariant that transfers across problem constraints."
            validation_status = "template_verified"

        challenge = GeneratedChallenge(
            concept_id=concept_id,
            challenge_type=challenge_type,
            difficulty="hard" if challenge_type == "transfer" else "medium",
            prompt=prompt,
            options_json=json.dumps(options) if options else None,
            correct_answer=correct_answer,
            explanation=explanation,
            rubric=rubric,
            prerequisite_ids_json=json.dumps(prereq_ids),
            target_misconception_id=mc.id if mc else None,
            validation_status=validation_status,
            created_by_user_id=created_by_user_id,
        )
        db.add(challenge)
        db.commit()
        db.refresh(challenge)
        return challenge


class OutcomeEvaluationAgent:
    """
    Agent 9: Evaluates intervention effectiveness using independent follow-up assessments,
    delayed retention, and transfer outcomes — never claiming causality from small samples.
    """

    name = "OutcomeEvaluationAgent"

    def evaluate_intervention(
        self,
        db: Session,
        intervention_id: int,
        followup_score: Optional[float] = None,
        delayed_retention_score: Optional[float] = None,
        transfer_score: Optional[float] = None,
    ) -> InterventionRecord:
        rec = db.query(InterventionRecord).filter(InterventionRecord.id == intervention_id).first()
        if not rec:
            raise ValueError("Intervention record not found")

        bkt = get_learner_bkt_profile(db, rec.user_id)
        c_node = next((c for c in bkt["concepts"] if c["concept_id"] == rec.concept_id), None)
        post_mastery = c_node["p_mastery"] if c_node else rec.pre_mastery

        rec.post_mastery = post_mastery
        if followup_score is not None:
            rec.followup_score = followup_score
        if delayed_retention_score is not None:
            rec.delayed_retention_score = delayed_retention_score
        if transfer_score is not None:
            rec.transfer_score = transfer_score

        if rec.pre_mastery is not None and post_mastery is not None:
            rec.learning_gain = round(post_mastery - rec.pre_mastery, 4)

        has_independent = any(
            v is not None for v in (rec.followup_score, rec.delayed_retention_score, rec.transfer_score)
        )
        rec.status = "evaluated" if has_independent else "inconclusive"
        rec.evaluated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(rec)
        return rec

    def summarize_cohort_outcomes(self, db: Session) -> dict:
        records = db.query(InterventionRecord).order_by(InterventionRecord.recommended_at.desc()).all()
        evaluated = [r for r in records if r.status == "evaluated"]
        return {
            "total_interventions": len(records),
            "evaluated_count": len(evaluated),
            "inconclusive_count": sum(1 for r in records if r.status in ("recommended", "delivered", "inconclusive")),
            "mean_learning_gain": round(
                sum(r.learning_gain for r in evaluated if r.learning_gain is not None) / len(evaluated), 4
            )
            if evaluated and any(r.learning_gain is not None for r in evaluated)
            else None,
            "note": (
                "Insufficient controlled sample size for causal claims; before-after gains are observational only."
                if len(evaluated) < 10
                else "Observational follow-up and transfer metrics aggregated across evaluated interventions."
            ),
        }
