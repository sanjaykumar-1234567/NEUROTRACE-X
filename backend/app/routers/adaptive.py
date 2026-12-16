from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import assert_learner_access, get_current_user, require_educator, resolve_learner_or_synthetic_access
from ..database import get_db
from ..models import User
from ..services.adaptive_practice import PracticeMode, recommend_practice_questions
from ..services.adaptive_revision import generate_adaptive_revision_plan
from ..services.educator_analytics import build_educator_dashboard
from ..services.what_if_simulator import run_what_if_simulation

router = APIRouter(prefix="/api", tags=["adaptive-and-educator"])


class WhatIfRequest(BaseModel):
    concept_id: int
    user_id: Optional[int] = None
    daily_practice_minutes: int = Field(default=20, ge=0, le=180)
    days_horizon: int = Field(default=7, ge=1, le=30)
    assumed_accuracy: float = Field(default=0.75, ge=0.2, le=1.0)
    revise_after_days: int = Field(default=2, ge=1, le=14)
    strengthen_prerequisite_first: bool = False


@router.get("/adaptive/revision-plan")
def read_revision_plan(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, user_id, current_user)
    return generate_adaptive_revision_plan(db, target_id)


@router.get("/adaptive/practice-recommendations")
def read_practice_recommendations(
    mode: PracticeMode = Query(default="mixed_practice"),
    limit: int = Query(default=5, ge=1, le=21),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return recommend_practice_questions(db, current_user.id, mode=mode, limit=limit)


@router.post("/adaptive/what-if")
def simulate_what_if(
    payload: WhatIfRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = resolve_learner_or_synthetic_access(db, payload.user_id, current_user)
    return run_what_if_simulation(
        db=db,
        user_id=target_id,
        concept_id=payload.concept_id,
        daily_practice_minutes=payload.daily_practice_minutes,
        days_horizon=payload.days_horizon,
        assumed_accuracy=payload.assumed_accuracy,
        revise_after_days=payload.revise_after_days,
        strengthen_prerequisite_first=payload.strengthen_prerequisite_first,
    )


@router.get("/educator/intelligence")
def read_educator_intelligence(
    cohort: str = Query(default="real"),
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    """Strictly educator-only cohort intelligence endpoint (isolated real vs synthetic_research)."""
    res = build_educator_dashboard(db, cohort=cohort)
    res["cohort_filter"] = cohort
    res["cohort_disclosure"] = (
        "Synthetic Research Cohort (simulated personas, isolated from real learners)."
        if cohort == "synthetic"
        else ("Combined Real + Synthetic Cohorts." if cohort == "all" else "Real NEUROTRACE Learners only.")
    )
    return res
