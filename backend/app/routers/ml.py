import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import assert_learner_access, get_current_user, require_educator, resolve_learner_or_synthetic_access
from ..database import get_db
from ..models import (
    BKTParameters,
    Concept,
    DigitalTwinSnapshot,
    LearnerConceptMastery,
    MasterySnapshot,
    ModelExperiment,
    ModelVersion,
    User,
)
from ml.evaluation.evaluate_all import load_latest_benchmark_report
from ..services.digital_twin import build_learning_digital_twin
from ..services.ml_audit import build_unified_model_reliability_audit
from ..services.ml_behaviour import run_behaviour_clustering
from ..services.ml_bkt import (
    get_bkt_params_for_concept,
    get_learner_bkt_profile,
    recompute_bkt_for_user,
    recompute_learner_bkt_for_concept,
)
from ..services.ml_calibration import compute_confidence_calibration
from ..services.ml_comparison import evaluate_bkt_on_held_out_data, get_model_comparison
from ..services.ml_difficulty import run_difficulty_prediction
from ..services.ml_dkt import get_dkt_status, run_dkt_experiment
from ..services.ml_friction import compute_learning_friction
from ..services.ml_prediction import build_learner_ml_predictions
from ..services.ml_retention import (
    get_learner_retention_profile,
    validate_retention_against_delayed_attempts,
)

router = APIRouter(prefix="/api/ml", tags=["machine-learning"])


class BKTParametersUpdate(BaseModel):
    concept_id: Optional[int] = None
    p_l0: float = Field(..., ge=0.01, le=0.99)
    p_t: float = Field(..., ge=0.01, le=0.99)
    p_g: float = Field(..., ge=0.01, le=0.49)
    p_s: float = Field(..., ge=0.01, le=0.49)


@router.get("/bkt/parameters")
def get_bkt_parameters(
    concept_id: Optional[int] = Query(default=None),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    params = get_bkt_params_for_concept(db, concept_id)
    return {
        "concept_id": params.concept_id,
        "p_l0": params.p_l0,
        "p_t": params.p_t,
        "p_g": params.p_g,
        "p_s": params.p_s,
    }


@router.put("/bkt/parameters")
def update_bkt_parameters(
    payload: BKTParametersUpdate,
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    if payload.concept_id is not None:
        if not db.query(Concept).filter(Concept.id == payload.concept_id).first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found")
        row = db.query(BKTParameters).filter(BKTParameters.concept_id == payload.concept_id).first()
    else:
        row = db.query(BKTParameters).filter(BKTParameters.concept_id.is_(None)).first()

    if not row:
        row = BKTParameters(
            concept_id=payload.concept_id,
            p_l0=payload.p_l0,
            p_t=payload.p_t,
            p_g=payload.p_g,
            p_s=payload.p_s,
        )
        db.add(row)
    else:
        row.p_l0 = payload.p_l0
        row.p_t = payload.p_t
        row.p_g = payload.p_g
        row.p_s = payload.p_s
    db.commit()

    # Recompute affected learner masteries
    affected = db.query(LearnerConceptMastery)
    if payload.concept_id is not None:
        affected = affected.filter(LearnerConceptMastery.concept_id == payload.concept_id)
    for item in affected.all():
        recompute_learner_bkt_for_concept(db, item.user_id, item.concept_id, rebuild_history=True)
    db.commit()

    return {
        "status": "updated",
        "concept_id": row.concept_id,
        "p_l0": row.p_l0,
        "p_t": row.p_t,
        "p_g": row.p_g,
        "p_s": row.p_s,
    }


@router.get("/bkt/mastery")
def get_bkt_mastery(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return get_learner_bkt_profile(db, target_id)


@router.get("/bkt/history")
def get_bkt_history(
    user_id: Optional[int] = Query(default=None),
    concept_id: Optional[int] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)

    query = (
        db.query(MasterySnapshot, Concept)
        .join(Concept, MasterySnapshot.concept_id == Concept.id)
        .filter(
            MasterySnapshot.user_id == target_id,
            MasterySnapshot.estimation_method == "bkt_standard",
        )
    )
    if concept_id is not None:
        query = query.filter(MasterySnapshot.concept_id == concept_id)
    rows = query.order_by(MasterySnapshot.computed_at.desc(), MasterySnapshot.id.desc()).limit(limit).all()

    return [
        {
            "id": s.id,
            "concept_id": s.concept_id,
            "concept_name": c.name,
            "bkt_posterior": s.mastery_score,
            "mastery_score": s.mastery_score,
            "empirical_accuracy": s.accuracy_rate,
            "accuracy_rate": s.accuracy_rate,
            "attempts_count": s.attempts_count,
            "estimation_method": s.estimation_method,
            "computed_at": s.computed_at,
        }
        for s, c in rows
    ]


@router.post("/bkt/recompute")
def recompute_bkt_mastery(
    user_id: Optional[int] = Query(default=None),
    concept_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly recompute BKT mastery & bkt_standard snapshot history from persisted attempts."""
    target_id = user_id if user_id is not None else current_user.id
    assert_learner_access(target_id, current_user)
    updated_concepts = recompute_bkt_for_user(db, target_id, concept_id=concept_id)
    return {
        "status": "recomputed",
        "user_id": target_id,
        "concepts_recomputed": updated_concepts,
    }


@router.post("/dkt/run")
def trigger_dkt_experiment(
    epochs: int = Query(default=10, ge=1, le=50),
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    exp = run_dkt_experiment(db, epochs=epochs)
    return {
        "id": exp.id,
        "model_name": exp.model_name,
        "status": exp.status,
        "sample_size": exp.sample_size,
        "split_strategy": exp.split_strategy,
        "metrics": json.loads(exp.metrics_json) if exp.metrics_json else None,
        "notes": exp.notes,
    }


@router.get("/dkt/status")
def read_dkt_status(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_dkt_status(db)


@router.get("/comparison")
def read_model_comparison(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_model_comparison(db)


@router.get("/retention")
def read_retention(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return get_learner_retention_profile(db, target_id)


@router.get("/difficulty")
def read_difficulty_prediction(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return run_difficulty_prediction(db)


@router.get("/behaviour/clusters")
def read_behaviour_clusters(
    scope: str = Query(default="self"),
    cohort: Optional[str] = Query(default=None),
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if cohort == "synthetic":
        if user_id is not None:
            tid = resolve_learner_or_synthetic_access(db, user_id, current_user)
            return run_behaviour_clustering(db, user_id=tid)
        return run_behaviour_clustering(db, user_id=None, cohort="synthetic")
    if scope == "cohort":
        if current_user.role != "educator":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Educator role required for cohort-wide clustering",
            )
        return run_behaviour_clustering(db, user_id=None, cohort="real")
    tid = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return run_behaviour_clustering(db, user_id=tid)


@router.get("/calibration")
def read_confidence_calibration(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return compute_confidence_calibration(db, target_id)


@router.get("/friction")
def read_learning_friction(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return compute_learning_friction(db, target_id)


@router.get("/digital-twin")
def read_digital_twin(
    user_id: Optional[int] = Query(default=None),
    save_snapshot: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    target_user = db.query(User).filter(User.id == target_id).first()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learner not found")
    return build_learning_digital_twin(db, target_user, persist_snapshot=save_snapshot)


@router.get("/digital-twin/snapshots")
def list_digital_twin_snapshots(
    user_id: Optional[int] = Query(default=None),
    limit: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = user_id if user_id is not None else current_user.id
    assert_learner_access(target_id, current_user)
    rows = (
        db.query(DigitalTwinSnapshot)
        .filter(DigitalTwinSnapshot.user_id == target_id)
        .order_by(DigitalTwinSnapshot.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "created_at": r.created_at,
            "snapshot": json.loads(r.snapshot_json),
        }
        for r in rows
    ]


@router.get("/audit")
def read_unified_model_audit(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_unified_model_reliability_audit(
        db,
        user_id=current_user.id if current_user.role == "learner" else None,
    )


@router.get("/bkt/evaluate")
def read_bkt_evaluation(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return evaluate_bkt_on_held_out_data(db)


@router.get("/retention/validate")
def read_retention_validation(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return validate_retention_against_delayed_attempts(db)


@router.get("/predictions/shadow")
def read_shadow_predictions(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return build_learner_ml_predictions(db, target_id)


@router.get("/research/benchmark-report")
def read_benchmark_report(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = load_latest_benchmark_report()
    experiments = (
        db.query(ModelExperiment)
        .order_by(ModelExperiment.created_at.desc(), ModelExperiment.id.desc())
        .limit(25)
        .all()
    )
    versions = db.query(ModelVersion).order_by(ModelVersion.trained_at.desc(), ModelVersion.id.desc()).all()
    return {
        "status": "available" if report else "not_run",
        "report": report,
        "experiments": [
            {
                "id": e.id,
                "model_name": e.model_name,
                "model_family": e.model_family,
                "model_version": e.model_version,
                "dataset_name": e.dataset_name,
                "sample_size": e.sample_size,
                "split_strategy": e.split_strategy,
                "status": e.status,
                "metrics": json.loads(e.metrics_json) if e.metrics_json else None,
                "checkpoint_path": e.checkpoint_path,
                "notes": e.notes,
                "evaluated_at": e.evaluated_at,
                "created_at": e.created_at,
            }
            for e in experiments
        ],
        "model_versions": [
            {
                "id": v.id,
                "name": v.name,
                "version": v.version,
                "model_type": v.model_type,
                "status": v.status,
                "metrics": json.loads(v.metrics_json) if v.metrics_json else None,
                "trained_at": v.trained_at,
            }
            for v in versions
        ],
    }


@router.post("/research/run-benchmark")
def trigger_benchmark_pipeline(
    max_learners: int = Query(default=800, ge=50, le=5000),
    max_interactions: int = Query(default=100000, ge=1000, le=500000),
    epochs: int = Query(default=12, ge=1, le=30),
    _educator: User = Depends(require_educator),
):
    from ml.config import EDNET_KT1_LEARNERS_DIR, EDNET_KT1_ZIP, PROCESSED_DATA_DIR
    from ml.run_pipeline import run_phase10_pipeline

    processed_csv = PROCESSED_DATA_DIR / "ednet_kt1_subset.csv"
    has_raw = EDNET_KT1_ZIP.exists() or any(EDNET_KT1_LEARNERS_DIR.glob("*.csv"))
    if not processed_csv.exists() and not has_raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="EdNet KT1 dataset is not available locally yet. Run dataset acquisition first.",
        )
    return run_phase10_pipeline(
        max_learners=max_learners,
        max_interactions=max_interactions,
        epochs=epochs,
        download_if_missing=False,
        persist_to_db=True,
    )
