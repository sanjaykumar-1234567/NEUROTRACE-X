import json
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..agents.autonomous_agents import ChallengeGenerationAgent, OutcomeEvaluationAgent
from ..agents.cognitive_agents import (
    CognitiveGraphReasoningAgent,
    FutureDifficultyPredictionAgent,
    MisconceptionDiagnosisAgent,
)
from ..agents.orchestrator import CognitiveIntelligenceOrchestrator
from ..auth import assert_learner_access, get_current_user, require_educator, resolve_learner_or_synthetic_access
from ..database import get_db
from ..services.cognitive_integration import add_evidence_idempotent, run_automatic_cognitive_update
from ..models import (
    AgentExecutionLog,
    CognitiveEvidence,
    GeneratedChallenge,
    InterventionRecord,
    MisconceptionTaxonomy,
    User,
)

router = APIRouter(prefix="/api/cognitive", tags=["neurotrace-x"])


class EvidenceCreateRequest(BaseModel):
    concept_id: int
    session_id: Optional[int] = None
    question_id: Optional[int] = None
    evidence_type: Literal[
        "written_explanation",
        "diagnostic",
        "independent_followup",
        "delayed_retest",
        "transfer",
    ]
    written_answer: Optional[str] = None
    explanation_text: Optional[str] = None
    reasoning_steps: Optional[list[str]] = None
    is_correct: Optional[bool] = None
    response_duration_ms: Optional[int] = Field(default=None, ge=0)
    confidence_before: Optional[int] = Field(default=None, ge=1, le=5)
    intervention_id: Optional[int] = None


class InterventionEvaluateRequest(BaseModel):
    followup_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    delayed_retention_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    transfer_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class ChallengeGenerateRequest(BaseModel):
    concept_id: int
    challenge_type: Literal["misconception_diagnostic", "explanation", "transfer"] = "misconception_diagnostic"
    target_misconception_id: Optional[int] = None


class ChallengeReviewRequest(BaseModel):
    validation_status: Literal["approved", "pending_review", "template_verified"]


@router.post("/orchestrate")
def run_cognitive_orchestration(
    user_id: Optional[int] = Query(default=None),
    persist: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = user_id if user_id is not None else current_user.id
    assert_learner_access(target_id, current_user)
    target_user = db.query(User).filter(User.id == target_id).first()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learner not found")
    return CognitiveIntelligenceOrchestrator().run_cycle(db, target_user, persist=persist)


@router.get("/misconceptions")
def get_misconceptions(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    res = MisconceptionDiagnosisAgent().run(db, target_id, persist=False)
    taxonomy_count = db.query(MisconceptionTaxonomy).count()
    return {
        "user_id": target_id,
        "taxonomy_size": taxonomy_count,
        "diagnoses": res.outputs["diagnoses"],
        "uncertainty_note": res.uncertainty_note,
    }


@router.get("/graph-reasoning")
def get_graph_reasoning(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    res = CognitiveGraphReasoningAgent().run(db, target_id)
    return {"user_id": target_id, **res.outputs, "uncertainty_note": res.uncertainty_note}


@router.get("/forecast")
def get_difficulty_forecast(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    res = FutureDifficultyPredictionAgent().run(db, target_id)
    return {"user_id": target_id, **res.outputs, "confidence": res.confidence, "uncertainty_note": res.uncertainty_note}


@router.get("/evidence")
def list_cognitive_evidence(
    user_id: Optional[int] = Query(default=None),
    cohort: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..models import Concept
    q = db.query(CognitiveEvidence, Concept).outerjoin(Concept, CognitiveEvidence.concept_id == Concept.id)
    if cohort == "synthetic" and user_id is None:
        syn_ids = [u.id for u in db.query(User).filter(User.cohort_type == "synthetic_research").all()]
        if not syn_ids:
            return []
        q = q.filter(CognitiveEvidence.user_id.in_(syn_ids))
    else:
        tid = resolve_learner_or_synthetic_access(db, user_id, current_user)
        q = q.filter(CognitiveEvidence.user_id == tid)
    rows = q.order_by(CognitiveEvidence.created_at.desc(), CognitiveEvidence.id.desc()).limit(limit).all()
    return [
        {
            "id": ev.id,
            "user_id": ev.user_id,
            "concept_id": ev.concept_id,
            "concept_name": con.name if con else "General",
            "evidence_type": ev.evidence_type,
            "is_correct": ev.is_correct,
            "confidence_before": ev.confidence_before,
            "response_duration_ms": ev.response_duration_ms,
            "summary": ev.explanation_text or ev.written_answer or ev.evidence_type,
            "source_provenance": ev.source_provenance,
            "created_at": ev.created_at,
        }
        for ev, con in rows
    ]


@router.post("/evidence", status_code=status.HTTP_201_CREATED)
def submit_cognitive_evidence(
    payload: EvidenceCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev, created_new = add_evidence_idempotent(
        db=db,
        user_id=current_user.id,
        concept_id=payload.concept_id,
        session_id=payload.session_id,
        question_id=payload.question_id,
        evidence_type=payload.evidence_type,
        written_answer=payload.written_answer,
        explanation_text=payload.explanation_text,
        reasoning_steps_json=json.dumps(payload.reasoning_steps) if payload.reasoning_steps else None,
        is_correct=payload.is_correct,
        response_duration_ms=payload.response_duration_ms,
        confidence_before=payload.confidence_before,
        intervention_id=payload.intervention_id,
        source_provenance="neurotrace_x",
    )
    cog_update = (
        run_automatic_cognitive_update(
            db=db,
            user_id=current_user.id,
            trigger_activity=f"evidence_{payload.evidence_type}",
            concept_id=payload.concept_id,
        )
        if created_new
        else None
    )
    db.commit()
    db.refresh(ev)
    return {
        "id": ev.id,
        "evidence_type": ev.evidence_type,
        "deduplicated": not created_new,
        "cognitive_update": cog_update,
        "created_at": ev.created_at,
    }


@router.get("/interventions")
def list_interventions(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user_id is not None:
        assert_learner_access(user_id, current_user)
        rows = (
            db.query(InterventionRecord)
            .filter(InterventionRecord.user_id == user_id)
            .order_by(InterventionRecord.recommended_at.desc())
            .limit(30)
            .all()
        )
    elif current_user.role == "educator":
        rows = db.query(InterventionRecord).order_by(InterventionRecord.recommended_at.desc()).limit(50).all()
    else:
        rows = (
            db.query(InterventionRecord)
            .filter(InterventionRecord.user_id == current_user.id)
            .order_by(InterventionRecord.recommended_at.desc())
            .limit(30)
            .all()
        )

    outcome_summary = OutcomeEvaluationAgent().summarize_cohort_outcomes(db)
    return {
        "summary": outcome_summary,
        "interventions": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "concept_id": r.concept_id,
                "intervention_type": r.intervention_type,
                "reason": r.reason,
                "policy_name": r.policy_name,
                "propensity_probability": r.propensity_probability,
                "pre_mastery": r.pre_mastery,
                "post_mastery": r.post_mastery,
                "status": r.status,
                "followup_score": r.followup_score,
                "delayed_retention_score": r.delayed_retention_score,
                "transfer_score": r.transfer_score,
                "learning_gain": r.learning_gain,
                "recommended_at": r.recommended_at,
                "delivered_at": r.delivered_at,
                "evaluated_at": r.evaluated_at,
            }
            for r in rows
        ],
    }


@router.post("/interventions/{intervention_id}/deliver")
def mark_intervention_delivered(
    intervention_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(InterventionRecord).filter(InterventionRecord.id == intervention_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intervention not found")
    assert_learner_access(rec.user_id, current_user)
    rec.status = "delivered"
    rec.delivered_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": rec.id, "status": rec.status, "delivered_at": rec.delivered_at}


@router.post("/interventions/{intervention_id}/evaluate")
def evaluate_intervention_outcome(
    intervention_id: int,
    payload: InterventionEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(InterventionRecord).filter(InterventionRecord.id == intervention_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intervention not found")
    assert_learner_access(rec.user_id, current_user)
    updated = OutcomeEvaluationAgent().evaluate_intervention(
        db=db,
        intervention_id=intervention_id,
        followup_score=payload.followup_score,
        delayed_retention_score=payload.delayed_retention_score,
        transfer_score=payload.transfer_score,
    )
    return {
        "id": updated.id,
        "status": updated.status,
        "pre_mastery": updated.pre_mastery,
        "post_mastery": updated.post_mastery,
        "learning_gain": updated.learning_gain,
        "evaluated_at": updated.evaluated_at,
    }


@router.get("/challenges")
def list_generated_challenges(
    concept_id: Optional[int] = Query(default=None),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(GeneratedChallenge)
    if concept_id is not None:
        query = query.filter(GeneratedChallenge.concept_id == concept_id)
    rows = query.order_by(GeneratedChallenge.created_at.desc()).limit(30).all()
    return [
        {
            "id": c.id,
            "concept_id": c.concept_id,
            "challenge_type": c.challenge_type,
            "difficulty": c.difficulty,
            "prompt": c.prompt,
            "options": json.loads(c.options_json) if c.options_json else None,
            "correct_answer": c.correct_answer,
            "explanation": c.explanation,
            "rubric": c.rubric,
            "validation_status": c.validation_status,
            "created_at": c.created_at,
        }
        for c in rows
    ]


@router.post("/challenges/generate", status_code=status.HTTP_201_CREATED)
def generate_challenge(
    payload: ChallengeGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        c = ChallengeGenerationAgent().generate(
            db=db,
            concept_id=payload.concept_id,
            challenge_type=payload.challenge_type,
            target_misconception_id=payload.target_misconception_id,
            created_by_user_id=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {
        "id": c.id,
        "concept_id": c.concept_id,
        "challenge_type": c.challenge_type,
        "prompt": c.prompt,
        "options": json.loads(c.options_json) if c.options_json else None,
        "correct_answer": c.correct_answer,
        "explanation": c.explanation,
        "rubric": c.rubric,
        "validation_status": c.validation_status,
    }


@router.patch("/challenges/{challenge_id}/review")
def review_generated_challenge(
    challenge_id: int,
    payload: ChallengeReviewRequest,
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    c = db.query(GeneratedChallenge).filter(GeneratedChallenge.id == challenge_id).first()
    if not c:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challenge not found")
    c.validation_status = payload.validation_status
    db.commit()
    return {"id": c.id, "validation_status": c.validation_status}


def _safe_json_loads(raw: Optional[str]):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"truncated_preview": raw[:300]}


@router.get("/agent-logs")
def get_agent_execution_logs(
    user_id: Optional[int] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    rows = (
        db.query(AgentExecutionLog)
        .filter(AgentExecutionLog.user_id == target_id)
        .order_by(AgentExecutionLog.executed_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "orchestrator_run_id": r.orchestrator_run_id,
            "agent_name": r.agent_name,
            "inputs_summary": _safe_json_loads(r.inputs_summary_json),
            "outputs_summary": _safe_json_loads(r.outputs_summary_json),
            "confidence": r.confidence,
            "uncertainty_note": r.uncertainty_note,
            "decision_reason": r.decision_reason,
            "executed_at": r.executed_at,
        }
        for r in rows
    ]
