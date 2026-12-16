import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy.orm import Session

from ..agents.autonomous_agents import InterventionStrategyAgent
from ..agents.cognitive_agents import (
    CognitiveGraphReasoningAgent,
    KnowledgeStateAgent,
    MemoryRetentionAgent,
    MetacognitiveAgent,
    MisconceptionDiagnosisAgent,
)
from ..models import AgentExecutionLog, CognitiveEvidence, CognitiveMission


def add_evidence_idempotent(
    db: Session,
    user_id: int,
    concept_id: int,
    evidence_type: str,
    written_answer: Optional[str],
    explanation_text: Optional[str],
    is_correct: Optional[bool],
    source_provenance: str,
    session_id: Optional[int] = None,
    question_id: Optional[int] = None,
    reasoning_steps_json: Optional[str] = None,
    response_duration_ms: Optional[int] = None,
    confidence_before: Optional[int] = None,
    intervention_id: Optional[int] = None,
    source_activity_key: Optional[str] = None,
) -> tuple[CognitiveEvidence, bool]:
    """
    Insert CognitiveEvidence idempotently using stable source_activity_key when provided
    (with 5s fallback for legacy callers). Prevents duplicate rows on retries/reprocessing.
    """
    if source_activity_key:
        existing_by_key = (
            db.query(CognitiveEvidence)
            .filter(
                CognitiveEvidence.user_id == user_id,
                CognitiveEvidence.source_activity_key == source_activity_key,
            )
            .first()
        )
        if existing_by_key:
            return existing_by_key, False

    cutoff = datetime.now(timezone.utc) - timedelta(seconds=5)
    existing = (
        db.query(CognitiveEvidence)
        .filter(
            CognitiveEvidence.user_id == user_id,
            CognitiveEvidence.concept_id == concept_id,
            CognitiveEvidence.evidence_type == evidence_type,
            CognitiveEvidence.written_answer == written_answer,
            CognitiveEvidence.created_at >= cutoff,
        )
        .first()
    )
    if existing:
        return existing, False

    ev = CognitiveEvidence(
        user_id=user_id,
        session_id=session_id,
        question_id=question_id,
        concept_id=concept_id,
        evidence_type=evidence_type,
        written_answer=written_answer,
        explanation_text=explanation_text,
        reasoning_steps_json=reasoning_steps_json,
        is_correct=is_correct,
        response_duration_ms=response_duration_ms,
        confidence_before=confidence_before,
        intervention_id=intervention_id,
        source_activity_key=source_activity_key,
        source_provenance=source_provenance,
    )
    db.add(ev)
    db.flush()
    return ev, True


def advance_active_mission_if_matched(
    db: Session,
    user_id: int,
    completed_studio: str,
    concept_id: Optional[int] = None,
) -> Optional[dict]:
    """Advance active CognitiveMission if its current step matches the completed studio."""
    mission = (
        db.query(CognitiveMission)
        .filter(CognitiveMission.user_id == user_id, CognitiveMission.status == "active")
        .order_by(CognitiveMission.created_at.desc())
        .first()
    )
    if not mission:
        return None

    steps = json.loads(mission.steps_json)
    idx = mission.current_step_index
    if idx >= len(steps):
        return None

    current_step = steps[idx]
    if current_step.get("studio") != completed_studio:
        return None

    steps[idx]["completed"] = True
    steps[idx]["completed_at"] = datetime.now(timezone.utc).isoformat()
    next_idx = idx + 1
    mission.steps_json = json.dumps(steps)
    mission.current_step_index = next_idx
    if next_idx >= len(steps):
        mission.status = "completed"
    mission.updated_at = datetime.now(timezone.utc)
    db.flush()

    return {
        "mission_id": mission.id,
        "completed_step": idx + 1,
        "current_step_index": mission.current_step_index,
        "status": mission.status,
    }


def run_automatic_cognitive_update(
    db: Session,
    user_id: int,
    trigger_activity: str,
    studio_key: Optional[str] = None,
    concept_id: Optional[int] = None,
    persist_recommendation: bool = False,
) -> dict:
    """
    Transaction-safe automatic cognitive integration triggered after learner submissions.
    Runs MisconceptionDiagnosisAgent + relevant state agents, logs AgentExecutionLog trace,
    advances matching active mission step, and returns an explainable state-change summary.
    """
    run_id = f"auto_{uuid.uuid4().hex[:10]}"

    r_knowledge = KnowledgeStateAgent().run(db, user_id)
    r_misconception = MisconceptionDiagnosisAgent().run(db, user_id, persist=False)
    r_metacog = MetacognitiveAgent().run(db, user_id)
    r_memory = MemoryRetentionAgent().run(db, user_id)
    r_graph = CognitiveGraphReasoningAgent().run(db, user_id)
    r_intervention = InterventionStrategyAgent().run(
        db=db,
        user_id=user_id,
        knowledge_out=r_knowledge.outputs,
        misconception_out=r_misconception.outputs,
        metacog_out=r_metacog.outputs,
        memory_out=r_memory.outputs,
        graph_out=r_graph.outputs,
        persist=persist_recommendation,
    )

    for res in (r_misconception, r_intervention):
        db.add(
            AgentExecutionLog(
                user_id=user_id,
                orchestrator_run_id=run_id,
                agent_name=res.agent_name,
                inputs_summary_json=json.dumps(
                    {"trigger_activity": trigger_activity, "concept_id": concept_id, **res.inputs_summary},
                    default=str,
                ),
                outputs_summary_json=json.dumps(res.outputs, default=str),
                confidence=res.confidence,
                uncertainty_note=res.uncertainty_note,
                decision_reason=f"[{trigger_activity}] {res.decision_reason}",
            )
        )

    mission_progress = (
        advance_active_mission_if_matched(db, user_id, studio_key, concept_id)
        if studio_key
        else None
    )

    diagnoses = r_misconception.outputs.get("diagnoses", [])
    next_rec = r_intervention.outputs
    explanation_parts = [f"Processed {trigger_activity} evidence."]
    if diagnoses:
        top = diagnoses[0]
        explanation_parts.append(
            f"Top misconception signal: {top['name']} ({top['status']}, p={top['probability']})."
        )
    if next_rec.get("intervention_type"):
        explanation_parts.append(
            f"Recommended next focus: {next_rec['intervention_type'].replace('_', ' ')} for {next_rec.get('concept_name', 'concept')}."
        )
    if mission_progress:
        explanation_parts.append(
            f"Mission #{mission_progress['mission_id']} advanced to step {mission_progress['current_step_index']} ({mission_progress['status']})."
        )

    return {
        "orchestrator_run_id": run_id,
        "trigger_activity": trigger_activity,
        "diagnoses_count": len(diagnoses),
        "top_diagnoses": diagnoses[:3],
        "recommended_next_activity": next_rec,
        "mission_progress": mission_progress,
        "change_explanation": " ".join(explanation_parts),
    }


def build_evidence_lineage(db: Session, user_id: int, concept_id: Optional[int] = None) -> dict:
    """Part A: Traceable Evidence-to-Intelligence Lineage from raw activity to Digital Twin."""
    from ..models import Concept, InterventionRecord, LearnerConceptMastery, LearnerMisconceptionState, QuestionAttempt, RetentionEstimate

    q_ev = db.query(CognitiveEvidence).filter(CognitiveEvidence.user_id == user_id)
    q_att = db.query(QuestionAttempt).filter(QuestionAttempt.user_id == user_id)
    q_misc = db.query(LearnerMisconceptionState).filter(LearnerMisconceptionState.user_id == user_id)
    q_intv = db.query(InterventionRecord).filter(InterventionRecord.user_id == user_id)
    q_bkt = db.query(LearnerConceptMastery).filter(LearnerConceptMastery.user_id == user_id)
    q_ret = db.query(RetentionEstimate).filter(RetentionEstimate.user_id == user_id)

    if concept_id is not None:
        q_ev = q_ev.filter(CognitiveEvidence.concept_id == concept_id)
        q_att = q_att.filter(QuestionAttempt.concept_id == concept_id)
        q_misc = q_misc.filter(LearnerMisconceptionState.concept_id == concept_id)
        q_intv = q_intv.filter(InterventionRecord.concept_id == concept_id)
        q_bkt = q_bkt.filter(LearnerConceptMastery.concept_id == concept_id)
        q_ret = q_ret.filter(RetentionEstimate.concept_id == concept_id)

    ev_rows = q_ev.order_by(CognitiveEvidence.created_at.desc()).limit(25).all()
    att_count = q_att.count()
    misc_rows = q_misc.all()
    intv_rows = q_intv.order_by(InterventionRecord.recommended_at.desc()).limit(10).all()
    bkt_rows = q_bkt.all()
    ret_rows = q_ret.all()
    c_map = {c.id: c.name for c in db.query(Concept).all()}

    stages = [
        {"stage": "1. Learner Activity", "count": att_count, "epistemic_type": "Observed", "summary": f"{att_count} recorded practice attempt(s) in scope."},
        {"stage": "2. Evidence Collection", "count": len(ev_rows), "epistemic_type": "Observed", "summary": f"{len(ev_rows)} structured CognitiveEvidence record(s) with provenance."},
        {"stage": "3. Cognitive Diagnosis", "count": len(misc_rows), "epistemic_type": "Estimated", "summary": f"{len(misc_rows)} misconception hypothesis state(s) evaluated."},
        {"stage": "4. BKT & Retention", "count": len(bkt_rows), "epistemic_type": "Estimated", "summary": f"{len(bkt_rows)} BKT posterior(s) and {len(ret_rows)} retention curve(s)."},
        {"stage": "5. Adaptive Intervention", "count": len(intv_rows), "epistemic_type": "Recommended / Delivered", "summary": f"{len(intv_rows)} intervention record(s) linked to diagnoses."},
        {"stage": "6. Independent Outcomes", "count": sum(1 for i in intv_rows if i.delayed_retention_score is not None or i.transfer_score is not None), "epistemic_type": "Observed Follow-Up", "summary": "Delayed retention and transfer follow-up measurements."},
    ]

    return {
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": c_map.get(concept_id) if concept_id else "All Concepts",
        "stages": stages,
        "evidence_records": [
            {
                "id": e.id,
                "concept_name": c_map.get(e.concept_id, f"Concept {e.concept_id}"),
                "evidence_type": e.evidence_type,
                "is_correct": e.is_correct,
                "source_activity_key": e.source_activity_key,
                "source_provenance": e.source_provenance,
                "created_at": e.created_at,
            }
            for e in ev_rows
        ],
        "interventions": [
            {
                "id": i.id,
                "intervention_type": i.intervention_type,
                "status": i.status,
                "pre_mastery": i.pre_mastery,
                "post_mastery": i.post_mastery,
                "delayed_retention_score": i.delayed_retention_score,
                "transfer_score": i.transfer_score,
                "learning_gain": i.learning_gain,
            }
            for i in intv_rows
        ],
    }
