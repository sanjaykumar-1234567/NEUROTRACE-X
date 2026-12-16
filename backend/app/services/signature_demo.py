"""
Part G: Signature End-to-End Cognitive Demonstration (Recursion Struggle).

Traces a clearly labelled synthetic persona's 14-step journey from initial Recursion errors
through prerequisite dependency analysis, misconception diagnosis, Digital Twin,
explainable prediction, intervention, tutor practice, delayed retention, transfer, and updated Twin.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import Concept, QuestionAttempt, User
from .cognitive_integration import build_evidence_lineage
from .explainable_ai import explain_prediction_and_diagnosis
from .ml_bkt import get_learner_bkt_profile
from .research_intelligence import (
    analyze_dependency_propagation,
    build_concept_stability_observatory,
    compare_counterfactual_strategies,
)


def build_signature_recursion_demo(db: Session) -> dict:
    # Prefer synthetic persona #2 (persistent_misconception) or #11 (struggles_prereq_dependencies)
    persona = (
        db.query(User)
        .filter(User.cohort_type == "synthetic_research")
        .order_by(User.id.asc())
        .offset(1)
        .first()
    )
    recursion_c = db.query(Concept).filter(Concept.slug == "recursion").first() or db.query(Concept).first()
    if not persona or not recursion_c:
        return {"status": "not_ready", "message": "Seed the Synthetic Research Cohort first."}

    cid = recursion_c.id
    bkt = get_learner_bkt_profile(db, persona.id)
    rec_bkt = next((c for c in bkt["concepts"] if c["concept_id"] == cid), None)
    dep = analyze_dependency_propagation(db, cid, persona.id, simulated_prereq_gain=0.25)
    xai = explain_prediction_and_diagnosis(db, persona.id, cid)
    cf = compare_counterfactual_strategies(db, persona.id, cid)
    stab = build_concept_stability_observatory(db, persona.id)
    lineage = build_evidence_lineage(db, persona.id, cid)
    atts = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id == persona.id)
        .order_by(QuestionAttempt.created_at.asc())
        .limit(12)
        .all()
    )

    steps = [
        {"step": 1, "title": "Initial Practice & Errors", "epistemic": "Observed", "detail": f"{len(atts)} chronological attempts inspected for {persona.full_name}."},
        {"step": 2, "title": "Prerequisite Concepts", "epistemic": "Observed", "detail": f"{len(dep['upstream_prerequisites'])} upstream prerequisites traced."},
        {"step": 3, "title": "Dependency & Exposure", "epistemic": "Estimated", "detail": f"Dependency exposure: {round(dep['dependency_exposure_score'] * 100)}%."},
        {"step": 4, "title": "Misconception Diagnosis", "epistemic": "Estimated", "detail": f"{len(xai['alternative_hypotheses'])} candidate misconception hypothesis/es tracked."},
        {"step": 5, "title": "Digital Twin Assessment", "epistemic": "Estimated", "detail": f"BKT P(L) on {recursion_c.name}: {round((rec_bkt['p_mastery'] if rec_bkt else 0.25) * 100)}%."},
        {"step": 6, "title": "Explainable Prediction", "epistemic": "Attribution", "detail": f"{len(xai['individual_factors'])} causal factors + {len(xai['missing_evidence_warnings'])} missing-evidence warning(s)."},
        {"step": 7, "title": "Alternative Strategies", "epistemic": "Hypothetical", "detail": f"{len(cf['scenarios'])} counterfactual strategies compared."},
        {"step": 8, "title": "Recommended Intervention", "epistemic": "Recommended", "detail": "Prerequisite-first reinforcement + worked example before recursion re-assessment."},
        {"step": 9, "title": "Tutor-Guided Practice", "epistemic": "Interactive", "detail": "Graduated base-case hints & deterministic reasoning check available in Cognitive Tutor."},
        {"step": 10, "title": "Immediate Assessment", "epistemic": "Observed", "detail": f"{len(lineage['interventions'])} intervention follow-up(s) recorded."},
        {"step": 11, "title": "Delayed Retention", "epistemic": "Estimated / Observed", "detail": "Delayed retention scores tracked separately from immediate accuracy."},
        {"step": 12, "title": "Independent Transfer", "epistemic": "Observed", "detail": "Near and far transfer evidence tracked in Knowledge Transfer Lab."},
        {"step": 13, "title": "Knowledge Evolution", "epistemic": "Observed + Estimated", "detail": f"{len([c for c in stab['concepts'] if c['attempts_count'] > 0])} concepts tracked across initial/peak/latest."},
        {"step": 14, "title": "Updated Twin & Lineage", "epistemic": "Traceable", "detail": f"{len(lineage['evidence_records'])} CognitiveEvidence records linked to source keys."},
    ]

    return {
        "status": "ready",
        "provenance_disclosure": "Synthetic Research Demonstration Persona (isolated from real learner accounts).",
        "persona": {"user_id": persona.id, "full_name": persona.full_name, "email": persona.email},
        "target_concept": {"id": cid, "name": recursion_c.name},
        "steps": steps,
        "dependency": dep,
        "explainability": xai,
        "counterfactuals": cf,
        "lineage": lineage,
    }
