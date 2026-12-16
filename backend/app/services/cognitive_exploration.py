import json
import math
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..agents.orchestrator import CognitiveIntelligenceOrchestrator
from ..models import (
    AgentExecutionLog,
    CognitiveEvidence,
    CognitiveMission,
    Concept,
    ConceptMapRecord,
    DebuggingAttempt,
    ExperimentRecord,
    InterventionRecord,
    ProjectSubmission,
    QuestionAttempt,
    ScenarioDecision,
    TeachBackSession,
    User,
)
from ..services.ml_bkt import get_learner_bkt_profile
from ..services.ml_calibration import compute_confidence_calibration
from ..services.ml_retention import validate_retention_against_delayed_attempts


def _binary_entropy(p: float) -> float:
    p = max(1e-6, min(1.0 - 1e-6, p))
    return -(p * math.log2(p) + (1.0 - p) * math.log2(1.0 - p))


def run_active_cognitive_debugger(db: Session, user_id: int) -> dict:
    """
    Studio 7A: Active Cognitive Debugger using Bayesian hypothesis uncertainty & expected information gain.
    """
    from ..agents.cognitive_agents import MisconceptionDiagnosisAgent

    mc_res = MisconceptionDiagnosisAgent().run(db, user_id, persist=False)
    bkt = get_learner_bkt_profile(db, user_id)
    diagnoses = mc_res.outputs["diagnoses"]

    hypotheses = []
    for d in diagnoses[:4]:
        p = float(d["probability"])
        # Expected information gain is highest near maximum entropy (p ~ 0.5)
        info_gain = round(_binary_entropy(p) * 0.6, 4)
        hypotheses.append({
            "hypothesis_id": f"mc_{d['misconception_id']}",
            "label": d["name"],
            "concept_id": d["concept_id"],
            "concept_name": d["concept_name"],
            "probability": p,
            "status": d["status"],
            "evidence_count": d["evidence_count"],
            "expected_information_gain": info_gain,
            "recommended_diagnostic": (
                f"Run a targeted diagnostic explanation or debugging check on {d['concept_name']} "
                f"to confirm or rule out '{d['name']}'."
            ),
        })

    if not hypotheses:
        low_concepts = sorted(bkt["concepts"], key=lambda c: c["p_mastery"])[:2]
        for c in low_concepts:
            hypotheses.append({
                "hypothesis_id": f"gap_{c['concept_id']}",
                "label": f"Unverified baseline understanding in {c['name']}",
                "concept_id": c["concept_id"],
                "concept_name": c["name"],
                "probability": round(1.0 - c["p_mastery"], 4),
                "status": "missing_evidence",
                "evidence_count": c["attempts_count"],
                "expected_information_gain": round(_binary_entropy(c["p_mastery"]), 4),
                "recommended_diagnostic": f"Complete a Discovery Experiment or Teach-Back explanation in {c['name']}.",
            })

    hypotheses.sort(key=lambda h: h["expected_information_gain"], reverse=True)
    return {
        "user_id": user_id,
        "hypotheses": hypotheses,
        "selected_diagnostic": hypotheses[0] if hypotheses else None,
        "uncertainty_note": "Single incorrect answers remain candidate hypotheses until corroborated by diagnostic evidence.",
    }


def compute_mastery_integrity_index(db: Session, user_id: int) -> dict:
    """
    Studio 7B: Multi-dimensional Mastery Integrity Index.
    Separates 7 dimensions; never blindly merges untested dimensions into a verified score.
    """
    attempts = db.query(QuestionAttempt).filter(QuestionAttempt.user_id == user_id).all()
    exps = db.query(ExperimentRecord).filter(ExperimentRecord.user_id == user_id).all()
    tbs = db.query(TeachBackSession).filter(TeachBackSession.user_id == user_id).all()
    dbgs = db.query(DebuggingAttempt).filter(DebuggingAttempt.user_id == user_id).all()
    maps = db.query(ConceptMapRecord).filter(ConceptMapRecord.user_id == user_id, ConceptMapRecord.is_reference_map.is_(False)).all()
    scenarios = db.query(ScenarioDecision).filter(ScenarioDecision.user_id == user_id).all()
    transfers = db.query(CognitiveEvidence).filter(
        CognitiveEvidence.user_id == user_id, CognitiveEvidence.evidence_type == "transfer"
    ).all()
    cal = compute_confidence_calibration(db, user_id)
    ret_val = validate_retention_against_delayed_attempts(db)

    dimensions = [
        {
            "dimension": "Familiar Question Performance",
            "score": round(sum(1 for a in attempts if a.is_correct) / len(attempts), 4) if attempts else None,
            "evidence_count": len(attempts),
            "status": "measured" if len(attempts) >= 3 else ("limited" if attempts else "untested"),
        },
        {
            "dimension": "Conceptual Explanation (Teach-Back)",
            "score": round(sum(t.concept_coverage_score for t in tbs) / len(tbs), 4) if tbs else None,
            "evidence_count": len(tbs),
            "status": "measured" if tbs else "untested",
        },
        {
            "dimension": "Application & Experimentation",
            "score": round(
                (sum(e.prediction_accuracy for e in exps) + sum(1.0 if d.is_correct_repair else 0.0 for d in dbgs))
                / (len(exps) + len(dbgs)),
                4,
            )
            if (exps or dbgs)
            else None,
            "evidence_count": len(exps) + len(dbgs),
            "status": "measured" if (exps or dbgs) else "untested",
        },
        {
            "dimension": "Knowledge Structure (Concept Maps)",
            "score": round(sum((m.relationship_correctness_score or 0.0) for m in maps) / len(maps), 4) if maps else None,
            "evidence_count": len(maps),
            "status": "measured" if maps else "untested",
        },
        {
            "dimension": "Reasoning & Decision Quality",
            "score": round(sum(s.reasoning_quality_score for s in scenarios) / len(scenarios), 4) if scenarios else None,
            "evidence_count": len(scenarios),
            "status": "measured" if scenarios else "untested",
        },
        {
            "dimension": "Knowledge Transfer",
            "score": round(sum(1.0 if t.is_correct else 0.0 for t in transfers) / len(transfers), 4) if transfers else None,
            "evidence_count": len(transfers),
            "status": "measured" if transfers else "untested",
        },
        {
            "dimension": "Confidence Calibration",
            "score": round(max(0.0, 1.0 - cal["brier_score"]), 4) if cal.get("brier_score") is not None else None,
            "evidence_count": cal.get("sample_size", 0),
            "status": "measured" if cal.get("sample_size", 0) >= 3 else ("limited" if cal.get("sample_size", 0) > 0 else "untested"),
        },
    ]

    tested = [d for d in dimensions if d["score"] is not None]
    untested = [d["dimension"] for d in dimensions if d["score"] is None]
    is_provisional = len(tested) < 4
    overall = round(sum(d["score"] for d in tested) / len(tested), 4) if tested else None

    return {
        "user_id": user_id,
        "overall_index": overall,
        "status": "provisional" if is_provisional else "verified",
        "tested_dimensions_count": len(tested),
        "untested_dimensions": untested,
        "delayed_recall_sample_size": ret_val.get("sample_size", 0),
        "dimensions": dimensions,
        "note": (
            "Provisional Mastery Integrity Index: >=4 cognitive dimensions with evidence are required for full verification."
            if is_provisional
            else "Composite Mastery Integrity Index across multiple independent cognitive evidence dimensions."
        ),
    }


def assemble_adaptive_cognitive_mission(db: Session, user: User) -> dict:
    """
    Studio 7C: Assemble personalized Adaptive Cognitive Exploration Missions using the Orchestrator & Digital Twin.
    """
    twin = CognitiveIntelligenceOrchestrator().run_cycle(db, user, persist=False)
    rec_int = twin["recommended_intervention"]
    cid = rec_int.get("concept_id")
    cname = rec_int.get("concept_name", "Core Foundations")
    int_type = rec_int.get("intervention_type", "worked_example")

    if int_type in ("misconception_correction", "targeted_diagnostic_question"):
        steps = [
            {"step": 1, "studio": "discovery", "title": f"Diagnostic Experiment on {cname}", "reason": "Test predictions against observed behavior."},
            {"step": 2, "studio": "teach-back", "title": f"Explain {cname} in Your Own Words", "reason": "Surface missing conceptual elements."},
            {"step": 3, "studio": "debugging", "title": f"Debug Faulty Reasoning in {cname}", "reason": "Contrast common error patterns."},
            {"step": 4, "studio": "learn", "title": f"Independent Follow-Up Check on {cname}", "reason": "Verify mastery after intervention."},
        ]
    else:
        steps = [
            {"step": 1, "studio": "knowledge-map", "title": f"Map Prerequisites for {cname}", "reason": "Verify dependency structure."},
            {"step": 2, "studio": "discovery", "title": f"Explore Parameters in {cname}", "reason": "Build intuitive causal model."},
            {"step": 3, "studio": "scenarios", "title": f"Apply {cname} in Decision Arena", "reason": "Practice transfer & justification."},
            {"step": 4, "studio": "learn", "title": f"Independent Assessment Check", "reason": "Measure genuine learning gain."},
        ]

    mission = CognitiveMission(
        user_id=user.id,
        mission_title=f"Cognitive Exploration Mission: {cname}",
        target_concept_id=cid,
        mission_reason=rec_int.get("reason", "Personalized from Digital Twin state."),
        steps_json=json.dumps(steps),
        current_step_index=0,
        status="active",
    )
    db.add(mission)
    db.commit()
    db.refresh(mission)

    return {
        "mission_id": mission.id,
        "mission_title": mission.mission_title,
        "target_concept_id": cid,
        "mission_reason": mission.mission_reason,
        "steps": steps,
        "status": mission.status,
    }


def build_digital_twin_v3(db: Session, user: User) -> dict:
    """Part 3: Unified Digital Twin integrating all 8 studios + multi-agent orchestrator."""
    twin = CognitiveIntelligenceOrchestrator().run_cycle(db, user, persist=False)
    integrity = compute_mastery_integrity_index(db, user.id)
    debugger = run_active_cognitive_debugger(db, user.id)
    from .ml_prediction import build_learner_ml_predictions
    ml_predictions = build_learner_ml_predictions(db, user.id)
    latest_log = (
        db.query(AgentExecutionLog)
        .filter(AgentExecutionLog.user_id == user.id)
        .order_by(AgentExecutionLog.executed_at.desc(), AgentExecutionLog.id.desc())
        .first()
    )

    studio_counts = {
        "experiments": db.query(ExperimentRecord).filter(ExperimentRecord.user_id == user.id).count(),
        "teach_backs": db.query(TeachBackSession).filter(TeachBackSession.user_id == user.id).count(),
        "concept_maps": db.query(ConceptMapRecord).filter(ConceptMapRecord.user_id == user.id).count(),
        "debugging_attempts": db.query(DebuggingAttempt).filter(DebuggingAttempt.user_id == user.id).count(),
        "projects": db.query(ProjectSubmission).filter(ProjectSubmission.user_id == user.id).count(),
        "scenario_decisions": db.query(ScenarioDecision).filter(ScenarioDecision.user_id == user.id).count(),
        "interventions": db.query(InterventionRecord).filter(InterventionRecord.user_id == user.id).count(),
    }

    return {
        **twin,
        "mastery_integrity": integrity,
        "active_debugger": debugger,
        "ml_predictions": ml_predictions,
        "state_change_explanation": (
            f"Updated by {latest_log.agent_name} (confidence {round(latest_log.confidence * 100)}%)"
            if latest_log
            else "Digital Twin initialized from persisted attempts and studio evidence."
        ),
        "studio_activity_counts": studio_counts,
        "epistemic_separation": {
            "observed_evidence": "Persisted attempts, studio submissions, and written explanations.",
            "model_estimates": "BKT posteriors, retention R(t), misconception probabilities, Mastery Integrity Index.",
            "predictions": "Struggle risk forecasts and DKT (when available).",
            "hypothetical_simulations": "Counterfactual What-If projections (never persisted as observed state).",
        },
    }
