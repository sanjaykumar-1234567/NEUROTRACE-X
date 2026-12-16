from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import assert_learner_access, get_current_user, require_educator
from ..database import get_db
from ..models import User
from ..services.ml_behaviour import run_behaviour_clustering
from ..services.ml_bkt import get_learner_bkt_profile
from ..services.ml_calibration import compute_confidence_calibration
from ..services.ml_friction import compute_learning_friction
from ..services.ml_retention import get_learner_retention_profile
from ..services.research_intelligence import (
    TRANSFER_CHALLENGES,
    analyze_dependency_propagation,
    build_concept_stability_observatory,
    build_intervention_observatory,
    build_learning_path_intelligence,
    build_synthetic_cohort_aggregate,
    compare_counterfactual_strategies,
    submit_transfer_challenge,
)
from ..services.synthetic_cohort import (
    SYNTHETIC_COHORT_TAG,
    get_synthetic_cohort_summary,
    reset_synthetic_cohort,
    seed_synthetic_cohort,
)

router = APIRouter(prefix="/api/research", tags=["research-intelligence"])


class TransferSubmitRequest(BaseModel):
    challenge_slug: str
    chosen_option: str = Field(..., min_length=1, max_length=16)
    explanation_text: str = Field(default="", max_length=2000)


def _resolve_target_user(db: Session, user_id: Optional[int], current_user: User) -> int:
    """Allow reading synthetic_research personas read-only for cohort exploration; enforce strict isolation on real users."""
    if user_id is None:
        return current_user.id
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.cohort_type == SYNTHETIC_COHORT_TAG:
        return target.id
    assert_learner_access(target.id, current_user)
    return target.id


@router.get("/synthetic-cohort/summary")
def synthetic_cohort_summary(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_synthetic_cohort_summary(db)


@router.post("/synthetic-cohort/seed")
def synthetic_cohort_seed(
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    return seed_synthetic_cohort(db)


@router.delete("/synthetic-cohort/reset")
def synthetic_cohort_reset(
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    return reset_synthetic_cohort(db)


@router.get("/synthetic-cohort/persona/{persona_user_id}/overview")
def synthetic_persona_overview(
    persona_user_id: int,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == persona_user_id).first()
    if not target or target.cohort_type != SYNTHETIC_COHORT_TAG:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Synthetic persona not found")
    return {
        "persona": {
            "user_id": target.id,
            "full_name": target.full_name,
            "email": target.email,
            "cohort_type": target.cohort_type,
        },
        "bkt": get_learner_bkt_profile(db, target.id),
        "retention": get_learner_retention_profile(db, target.id),
        "calibration": compute_confidence_calibration(db, target.id),
        "friction": compute_learning_friction(db, target.id),
        "behaviour": run_behaviour_clustering(db, user_id=target.id),
        "stability": build_concept_stability_observatory(db, target.id),
    }


@router.get("/dependency-propagation")
def dependency_propagation(
    concept_id: int = Query(...),
    user_id: Optional[int] = Query(default=None),
    simulated_gain: float = Query(default=0.25, ge=0.05, le=0.8),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tid = _resolve_target_user(db, user_id, current_user)
    return analyze_dependency_propagation(db, concept_id, tid, simulated_prereq_gain=simulated_gain)


@router.get("/counterfactuals")
def counterfactual_comparison(
    concept_id: int = Query(...),
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tid = _resolve_target_user(db, user_id, current_user)
    return compare_counterfactual_strategies(db, tid, concept_id)


@router.get("/concept-stability")
def concept_stability(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tid = _resolve_target_user(db, user_id, current_user)
    return build_concept_stability_observatory(db, tid)


@router.get("/transfer-challenges")
def list_transfer_challenges(_current_user: User = Depends(get_current_user)):
    return [
        {k: v for k, v in ch.items() if k not in ("correct_option", "explanation")}
        for ch in TRANSFER_CHALLENGES
    ]


@router.post("/transfer-challenges/submit")
def submit_transfer(
    payload: TransferSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return submit_transfer_challenge(
            db,
            current_user.id,
            payload.challenge_slug,
            payload.chosen_option,
            payload.explanation_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/intervention-observatory")
def intervention_observatory(
    user_id: Optional[int] = Query(default=None),
    cohort: str = Query(default="real"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user_id is not None:
        tid = _resolve_target_user(db, user_id, current_user)
        return build_intervention_observatory(db, user_id=tid, cohort=cohort)
    if cohort == "synthetic":
        return build_intervention_observatory(db, user_id=None, cohort="synthetic")
    if current_user.role == "educator":
        return build_intervention_observatory(db, user_id=None, cohort=cohort)
    return build_intervention_observatory(db, user_id=current_user.id, cohort="real")


@router.get("/synthetic-cohort/aggregate")
def synthetic_cohort_aggregate(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_synthetic_cohort_aggregate(db)


@router.get("/learning-paths")
def learning_path_intelligence(
    user_id: Optional[int] = Query(default=None),
    cohort: str = Query(default="real"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user_id is not None:
        tid = _resolve_target_user(db, user_id, current_user)
        return build_learning_path_intelligence(db, user_id=tid, cohort=cohort)
    if cohort == "synthetic":
        return build_learning_path_intelligence(db, user_id=None, cohort="synthetic")
    return build_learning_path_intelligence(db, user_id=current_user.id, cohort="real")


class ResearchExpRequest(BaseModel):
    experiment_name: str = Field(..., min_length=3, max_length=120)
    dataset_scope: str = Field(default="ednet_kt1_benchmark_subset")
    strategy_a: str = Field(default="bkt_standard")
    strategy_b: str = Field(default="dkt_lstm_ednet")
    notes: str = Field(default="", max_length=1000)


@router.get("/experiments")
def list_research_experiments(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import json
    from ..models import ModelExperiment
    rows = db.query(ModelExperiment).order_by(ModelExperiment.created_at.desc(), ModelExperiment.id.desc()).limit(30).all()
    return [
        {
            "id": r.id,
            "model_name": r.model_name,
            "model_family": r.model_family,
            "model_version": r.model_version,
            "dataset_name": r.dataset_name,
            "sample_size": r.sample_size,
            "split_strategy": r.split_strategy,
            "status": r.status,
            "metrics": json.loads(r.metrics_json) if r.metrics_json else None,
            "notes": r.notes,
            "evaluated_at": r.evaluated_at,
        }
        for r in rows
    ]


@router.post("/experiments")
def create_research_experiment(
    payload: ResearchExpRequest,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import json
    from datetime import datetime, timezone
    from ..models import ModelExperiment
    from ml.evaluation.evaluate_all import load_latest_benchmark_report

    rep = load_latest_benchmark_report()
    metrics = {}
    sample_size = 0
    if payload.dataset_scope == "ednet_kt1_benchmark_subset" and rep:
        sample_size = rep.get("dataset", {}).get("interactions_count", 0)
        metrics = {
            "bkt_auc": rep.get("knowledge_tracing", {}).get("bkt", {}).get("metrics", {}).get("roc_auc"),
            "dkt_auc": rep.get("knowledge_tracing", {}).get("dkt", {}).get("metrics", {}).get("roc_auc"),
            "logreg_auc": rep.get("response_prediction", {}).get("logistic_regression", {}).get("metrics", {}).get("roc_auc"),
            "xgb_auc": rep.get("response_prediction", {}).get("xgboost", {}).get("metrics", {}).get("roc_auc"),
        }
    elif payload.dataset_scope == "synthetic_research_cohort":
        agg = build_synthetic_cohort_aggregate(db)
        sample_size = agg.get("attempts_count", 0)
        metrics = {
            "overall_accuracy": agg.get("overall_accuracy"),
            "mean_intervention_gain": agg.get("mean_intervention_gain"),
            "near_transfer_accuracy": agg.get("transfer_summary", {}).get("near_transfer_accuracy"),
            "far_transfer_accuracy": agg.get("transfer_summary", {}).get("far_transfer_accuracy"),
        }

    exp = ModelExperiment(
        model_name=payload.experiment_name,
        model_family="research_comparison",
        model_version="1.0.0",
        dataset_name=payload.dataset_scope,
        sample_size=sample_size,
        split_strategy="explicit_provenance_protocol",
        status="evaluated" if sample_size > 0 else "insufficient_data",
        metrics_json=json.dumps(metrics),
        config_json=json.dumps({"strategy_a": payload.strategy_a, "strategy_b": payload.strategy_b}),
        notes=payload.notes or f"Comparison {payload.strategy_a} vs {payload.strategy_b} on {payload.dataset_scope}.",
        evaluated_at=datetime.now(timezone.utc),
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return {
        "id": exp.id,
        "model_name": exp.model_name,
        "dataset_name": exp.dataset_name,
        "sample_size": exp.sample_size,
        "status": exp.status,
        "metrics": metrics,
        "notes": exp.notes,
        "evaluated_at": exp.evaluated_at,
    }


@router.get("/evidence-lineage")
def get_evidence_lineage(
    user_id: Optional[int] = Query(default=None),
    concept_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..services.cognitive_integration import build_evidence_lineage
    tid = _resolve_target_user(db, user_id, current_user)
    return build_evidence_lineage(db, tid, concept_id=concept_id)


@router.get("/explain")
def get_xai_explanation(
    user_id: Optional[int] = Query(default=None),
    concept_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..services.explainable_ai import explain_prediction_and_diagnosis
    tid = _resolve_target_user(db, user_id, current_user)
    return explain_prediction_and_diagnosis(db, tid, concept_id=concept_id)


class LearningExperimentCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    research_question: str = Field(..., min_length=5, max_length=500)
    hypothesis: str = Field(..., min_length=5, max_length=500)
    treatment_strategy: str = Field(default="prerequisite_reinforcement")
    control_strategy: str = Field(default="conventional_practice")
    cohort_scope: str = Field(default="synthetic_research")
    random_seed: int = Field(default=42, ge=1, le=99999)


@router.get("/learning-experiments")
def list_learning_experiments(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..models import LearningExperiment
    from ..services.experiment_engine import serialize_learning_experiment
    rows = db.query(LearningExperiment).order_by(LearningExperiment.created_at.desc(), LearningExperiment.id.desc()).limit(30).all()
    return [serialize_learning_experiment(r) for r in rows]


@router.post("/learning-experiments")
def create_learning_experiment(
    payload: LearningExperimentCreateRequest,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..services.experiment_engine import create_and_run_learning_experiment, serialize_learning_experiment
    try:
        exp = create_and_run_learning_experiment(
            db=db,
            title=payload.title,
            research_question=payload.research_question,
            hypothesis=payload.hypothesis,
            treatment_strategy=payload.treatment_strategy,
            control_strategy=payload.control_strategy,
            cohort_scope=payload.cohort_scope,
            random_seed=payload.random_seed,
        )
        return serialize_learning_experiment(exp)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/learning-experiments/{exp_id}/report")
def get_learning_experiment_report(
    exp_id: int,
    format: str = Query(default="json"),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from fastapi.responses import Response
    from ..models import LearningExperiment
    from ..services.experiment_engine import export_experiment_report
    exp = db.query(LearningExperiment).filter(LearningExperiment.id == exp_id).first()
    if not exp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learning experiment not found")
    body, media_type = export_experiment_report(exp, fmt=format)
    return Response(content=body, media_type=media_type)


@router.get("/signature-demo")
def get_signature_recursion_demo(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..services.signature_demo import build_signature_recursion_demo
    return build_signature_recursion_demo(db)
