import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import assert_learner_access, get_current_user, require_educator, resolve_learner_or_synthetic_access
from ..database import get_db
from ..models import (
    CognitiveEvidence,
    CognitiveMission,
    Concept,
    ConceptMapRecord,
    DebuggingAttempt,
    ExperimentRecord,
    ProjectSubmission,
    ScenarioDecision,
    SubjectPack,
    TeachBackSession,
    User,
)
from ..services.cognitive_exploration import (
    assemble_adaptive_cognitive_mission,
    build_digital_twin_v3,
    compute_mastery_integrity_index,
    run_active_cognitive_debugger,
)
from ..services.cognitive_integration import add_evidence_idempotent, run_automatic_cognitive_update
from ..services.studios_engine import (
    DEBUGGING_CASES,
    DECISION_SCENARIOS,
    EXPERIMENT_TEMPLATES,
    PROJECT_MISSIONS,
    evaluate_and_save_concept_map,
    evaluate_teach_back,
    record_experiment,
    run_experiment_simulation,
    submit_debugging_attempt,
    submit_scenario_decision,
)

router = APIRouter(prefix="/api", tags=["studios-neurotrace-x2"])


class ExperimentPreviewRequest(BaseModel):
    template_slug: str
    parameters: dict


class ExperimentSubmitRequest(BaseModel):
    concept_id: int
    template_slug: str
    hypothesis: str = Field(..., min_length=3)
    parameters: dict
    predicted_value: float
    explanation_text: str = ""
    conclusion: str = ""


class TeachBackSubmitRequest(BaseModel):
    concept_id: int
    learner_explanation: str = Field(..., min_length=5)
    learner_followup_response: Optional[str] = None


class ConceptMapSubmitRequest(BaseModel):
    title: str = Field(..., min_length=2)
    subject_slug: str = "computer-science"
    nodes: list[dict]
    edges: list[dict]
    is_reference_map: bool = False


class DebuggingSubmitRequest(BaseModel):
    case_slug: str
    identified_error: str = Field(..., min_length=3)
    repair_explanation: str = Field(..., min_length=3)
    repaired_solution: str = Field(..., min_length=2)
    hints_used: int = Field(default=0, ge=0)


class ProjectSubmitRequest(BaseModel):
    mission_slug: str
    concept_id: Optional[int] = None
    proposal_text: Optional[str] = None
    research_notes: Optional[str] = None
    completed_milestones: list[str] = []
    decisions_justification: Optional[str] = None
    final_submission: Optional[str] = None
    status: str = "in_progress"


class ProjectReviewRequest(BaseModel):
    educator_feedback: str
    rubric_score: float = Field(..., ge=0.0, le=1.0)
    status: str = "reviewed"  # reviewed | revision_requested


class ScenarioSubmitRequest(BaseModel):
    scenario_slug: str
    chosen_option: str
    justification_text: str = Field(..., min_length=5)


@router.get("/subjects")
def list_subject_packs(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    packs = db.query(SubjectPack).order_by(SubjectPack.id.asc()).all()
    concepts = db.query(Concept).all()
    return [
        {
            "id": p.id,
            "slug": p.slug,
            "name": p.name,
            "description": p.description,
            "course_id": p.course_id,
            "concept_count": sum(1 for c in concepts if c.course_id == p.course_id),
        }
        for p in packs
    ]


# --- Studio 1: Discovery & Experimentation ---

@router.get("/studios/experiments/templates")
def get_experiment_templates(_current_user: User = Depends(get_current_user)):
    return EXPERIMENT_TEMPLATES


@router.post("/studios/experiments/preview")
def preview_experiment(payload: ExperimentPreviewRequest, _current_user: User = Depends(get_current_user)):
    return run_experiment_simulation(payload.template_slug, payload.parameters)


@router.post("/studios/experiments", status_code=status.HTTP_201_CREATED)
def submit_experiment(
    payload: ExperimentSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return record_experiment(
        db=db,
        user_id=current_user.id,
        concept_id=payload.concept_id,
        template_slug=payload.template_slug,
        hypothesis=payload.hypothesis,
        parameters=payload.parameters,
        predicted_value=payload.predicted_value,
        explanation_text=payload.explanation_text,
        conclusion=payload.conclusion,
    )


@router.get("/studios/experiments")
def list_experiments(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(ExperimentRecord)
        .filter(ExperimentRecord.user_id == current_user.id)
        .order_by(ExperimentRecord.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "template_slug": r.template_slug,
            "hypothesis": r.hypothesis,
            "prediction_accuracy": r.prediction_accuracy,
            "iteration_count": r.iteration_count,
            "created_at": r.created_at,
        }
        for r in rows
    ]


# --- Studio 2: Reasoning & Teach-Back ---

@router.post("/studios/teach-back", status_code=status.HTTP_201_CREATED)
def submit_teach_back(
    payload: TeachBackSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return evaluate_teach_back(
            db=db,
            user_id=current_user.id,
            concept_id=payload.concept_id,
            learner_explanation=payload.learner_explanation,
            learner_followup_response=payload.learner_followup_response,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/studios/teach-back")
def list_teach_backs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(TeachBackSession)
        .filter(TeachBackSession.user_id == current_user.id)
        .order_by(TeachBackSession.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "concept_id": r.concept_id,
            "ai_followup_question": r.ai_followup_question,
            "concept_coverage_score": r.concept_coverage_score,
            "covered_elements": json.loads(r.covered_elements_json),
            "missing_elements": json.loads(r.missing_elements_json),
            "created_at": r.created_at,
        }
        for r in rows
    ]


# --- Studio 3: Knowledge Construction ---

@router.post("/studios/concept-maps", status_code=status.HTTP_201_CREATED)
def submit_concept_map(
    payload: ConceptMapSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.is_reference_map and current_user.role != "educator":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Educator role required for reference maps")
    return evaluate_and_save_concept_map(
        db=db,
        user_id=current_user.id,
        title=payload.title,
        subject_slug=payload.subject_slug,
        nodes=payload.nodes,
        edges=payload.edges,
        is_reference_map=payload.is_reference_map,
    )


@router.get("/studios/concept-maps")
def list_concept_maps(
    subject_slug: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(ConceptMapRecord).filter(
        (ConceptMapRecord.user_id == current_user.id) | (ConceptMapRecord.is_reference_map.is_(True))
    )
    if subject_slug:
        query = query.filter(ConceptMapRecord.subject_slug == subject_slug)
    rows = query.order_by(ConceptMapRecord.created_at.desc()).limit(30).all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "subject_slug": r.subject_slug,
            "is_reference_map": r.is_reference_map,
            "nodes": json.loads(r.nodes_json),
            "edges": json.loads(r.edges_json),
            "coverage_score": r.coverage_score,
            "relationship_correctness_score": r.relationship_correctness_score,
            "missing_links": json.loads(r.missing_links_json) if r.missing_links_json else [],
            "incorrect_links": json.loads(r.incorrect_links_json) if r.incorrect_links_json else [],
            "circular_links": json.loads(r.circular_links_json) if r.circular_links_json else [],
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.put("/studios/concept-maps/{map_id}")
def update_concept_map(
    map_id: int,
    payload: ConceptMapSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(ConceptMapRecord).filter(ConceptMapRecord.id == map_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept map not found")
    assert_learner_access(rec.user_id, current_user)
    rec.title = payload.title
    rec.subject_slug = payload.subject_slug
    rec.nodes_json = json.dumps(payload.nodes)
    rec.edges_json = json.dumps(payload.edges)
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "title": rec.title,
        "subject_slug": rec.subject_slug,
        "nodes": json.loads(rec.nodes_json),
        "edges": json.loads(rec.edges_json),
    }


# --- Studio 4: Debugging & Error Investigation ---

@router.get("/studios/debugging/cases")
def get_debugging_cases(_current_user: User = Depends(get_current_user)):
    return DEBUGGING_CASES


@router.post("/studios/debugging", status_code=status.HTTP_201_CREATED)
def submit_debugging(
    payload: DebuggingSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return submit_debugging_attempt(
            db=db,
            user_id=current_user.id,
            case_slug=payload.case_slug,
            identified_error=payload.identified_error,
            repair_explanation=payload.repair_explanation,
            repaired_solution=payload.repaired_solution,
            hints_used=payload.hints_used,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/studios/debugging")
def list_debugging(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(DebuggingAttempt)
        .filter(DebuggingAttempt.user_id == current_user.id)
        .order_by(DebuggingAttempt.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "case_slug": r.case_slug,
            "error_category": r.error_category,
            "is_correct_repair": r.is_correct_repair,
            "hints_used": r.hints_used,
            "created_at": r.created_at,
        }
        for r in rows
    ]


# --- Studio 5: Project & Mission Studio ---

@router.get("/studios/projects/templates")
def get_project_templates(_current_user: User = Depends(get_current_user)):
    return PROJECT_MISSIONS


@router.post("/studios/projects", status_code=status.HTTP_201_CREATED)
def submit_project(
    payload: ProjectSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = next((m for m in PROJECT_MISSIONS if m["slug"] == payload.mission_slug), None)
    if not mission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mission template not found")
    concept = db.query(Concept).filter(Concept.slug == mission["concept_slug"]).first()
    cid = payload.concept_id or (concept.id if concept else None)

    rec = ProjectSubmission(
        user_id=current_user.id,
        mission_slug=payload.mission_slug,
        concept_id=cid,
        proposal_text=payload.proposal_text,
        research_notes=payload.research_notes,
        completed_milestones_json=json.dumps(payload.completed_milestones),
        decisions_justification=payload.decisions_justification,
        final_submission=payload.final_submission,
        status=payload.status,
    )
    db.add(rec)
    if cid and payload.status == "submitted":
        _, created_ev = add_evidence_idempotent(
            db=db,
            user_id=current_user.id,
            concept_id=cid,
            evidence_type="project",
            written_answer=payload.final_submission,
            explanation_text=payload.decisions_justification,
            is_correct=True,
            source_provenance="neurotrace_x_studio5",
        )
        if created_ev:
            run_automatic_cognitive_update(
                db=db,
                user_id=current_user.id,
                trigger_activity="studio5_project",
                studio_key="projects",
                concept_id=cid,
            )
    db.commit()
    db.refresh(rec)
    return {"id": rec.id, "mission_slug": rec.mission_slug, "status": rec.status}


@router.get("/studios/projects")
def list_projects(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(ProjectSubmission)
    if current_user.role != "educator":
        query = query.filter(ProjectSubmission.user_id == current_user.id)
    rows = query.order_by(ProjectSubmission.updated_at.desc()).limit(30).all()
    users_by_id = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "learner_name": users_by_id.get(r.user_id, f"Learner {r.user_id}"),
            "mission_slug": r.mission_slug,
            "proposal_text": r.proposal_text,
            "completed_milestones": json.loads(r.completed_milestones_json),
            "decisions_justification": r.decisions_justification,
            "final_submission": r.final_submission,
            "educator_feedback": r.educator_feedback,
            "rubric_score": r.rubric_score,
            "status": r.status,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]


@router.patch("/studios/projects/{project_id}/review")
def review_project(
    project_id: int,
    payload: ProjectReviewRequest,
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    rec = db.query(ProjectSubmission).filter(ProjectSubmission.id == project_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project submission not found")
    rec.educator_feedback = payload.educator_feedback
    rec.rubric_score = payload.rubric_score
    rec.status = payload.status if payload.status in ("reviewed", "revision_requested") else "reviewed"
    db.commit()
    return {"id": rec.id, "status": rec.status, "rubric_score": rec.rubric_score, "educator_feedback": rec.educator_feedback}


# --- Studio 6: Scenario & Decision Arena ---

@router.get("/studios/scenarios/templates")
def get_scenario_templates(_current_user: User = Depends(get_current_user)):
    return DECISION_SCENARIOS


@router.post("/studios/scenarios", status_code=status.HTTP_201_CREATED)
def submit_scenario(
    payload: ScenarioSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return submit_scenario_decision(
            db=db,
            user_id=current_user.id,
            scenario_slug=payload.scenario_slug,
            chosen_option=payload.chosen_option,
            justification_text=payload.justification_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/studios/scenarios")
def list_scenarios(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(ScenarioDecision)
        .filter(ScenarioDecision.user_id == current_user.id)
        .order_by(ScenarioDecision.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "scenario_slug": r.scenario_slug,
            "chosen_option": r.chosen_option,
            "reasoning_quality_score": r.reasoning_quality_score,
            "outcome_summary": r.outcome_summary,
            "created_at": r.created_at,
        }
        for r in rows
    ]


# --- Studio 7: Active Debugger, Mastery Integrity Index & Adaptive Missions ---

@router.get("/studios/cognitive/debugger")
def get_active_debugger(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return run_active_cognitive_debugger(db, target_id)


@router.get("/studios/cognitive/mastery-integrity")
def get_mastery_integrity(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return compute_mastery_integrity_index(db, target_id)


@router.post("/studios/cognitive/missions/assemble", status_code=status.HTTP_201_CREATED)
def create_adaptive_mission(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return assemble_adaptive_cognitive_mission(db, current_user)


@router.get("/studios/cognitive/missions")
def list_adaptive_missions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(CognitiveMission)
        .filter(CognitiveMission.user_id == current_user.id)
        .order_by(CognitiveMission.created_at.desc())
        .limit(10)
        .all()
    )
    return [
        {
            "id": r.id,
            "mission_id": r.id,
            "mission_title": r.mission_title,
            "target_concept_id": r.target_concept_id,
            "mission_reason": r.mission_reason,
            "steps": json.loads(r.steps_json),
            "current_step_index": r.current_step_index,
            "status": r.status,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/studios/cognitive/missions/{mission_id}/advance")
def advance_mission_step(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(CognitiveMission).filter(CognitiveMission.id == mission_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mission not found")
    assert_learner_access(rec.user_id, current_user)
    steps = json.loads(rec.steps_json)
    idx = rec.current_step_index
    if idx < len(steps):
        steps[idx]["completed"] = True
        rec.steps_json = json.dumps(steps)
        rec.current_step_index = idx + 1
        if rec.current_step_index >= len(steps):
            rec.status = "completed"
        db.commit()
        db.refresh(rec)
    return {
        "id": rec.id,
        "mission_id": rec.id,
        "mission_title": rec.mission_title,
        "target_concept_id": rec.target_concept_id,
        "mission_reason": rec.mission_reason,
        "steps": json.loads(rec.steps_json),
        "current_step_index": rec.current_step_index,
        "status": rec.status,
    }


@router.get("/studios/digital-twin/v3")
def get_digital_twin_v3(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    target_user = db.query(User).filter(User.id == target_id).first()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learner not found")
    return build_digital_twin_v3(db, target_user)


class TutorTurnRequest(BaseModel):
    concept_id: int
    turn_type: Literal["explain", "hint", "reasoning_check", "practice_verify"]
    learner_input: str = Field(default="", max_length=2000)
    hint_level: int = Field(default=1, ge=1, le=3)
    question_id: Optional[int] = None
    confidence_before: Optional[int] = Field(default=None, ge=1, le=5)


@router.get("/studios/tutor/context")
def read_tutor_context(
    concept_id: Optional[int] = Query(default=None),
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..services.cognitive_tutor import get_tutor_context
    tid = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return get_tutor_context(db, tid, concept_id=concept_id)


@router.post("/studios/tutor/turn")
def submit_tutor_turn(
    payload: TutorTurnRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..services.cognitive_tutor import process_tutor_turn
    return process_tutor_turn(
        db=db,
        user_id=current_user.id,
        concept_id=payload.concept_id,
        turn_type=payload.turn_type,
        learner_input=payload.learner_input,
        hint_level=payload.hint_level,
        question_id=payload.question_id,
        confidence_before=payload.confidence_before,
    )
