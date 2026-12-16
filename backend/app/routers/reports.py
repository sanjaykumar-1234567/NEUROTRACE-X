from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from ..auth import assert_learner_access, get_current_user, require_educator
from ..database import get_db
from ..models import User
from ..services.reports import (
    build_educator_report,
    build_learner_report,
    export_educator_report_csv,
    export_learner_report_csv,
)

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/learner")
def get_learner_report(
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = user_id if user_id is not None else current_user.id
    assert_learner_access(target_id, current_user)
    target_user = db.query(User).filter(User.id == target_id).first()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learner not found")
    return build_learner_report(db, target_user)


@router.get("/learner/export")
def export_learner_report(
    format: Literal["csv", "json"] = Query(default="csv"),
    user_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_id = user_id if user_id is not None else current_user.id
    assert_learner_access(target_id, current_user)
    target_user = db.query(User).filter(User.id == target_id).first()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learner not found")
    report = build_learner_report(db, target_user)
    if format == "json":
        return report
    csv_text = export_learner_report_csv(report)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="neurotrace_learner_{target_id}_report.csv"'},
    )


@router.get("/educator")
def get_educator_report(
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    return build_educator_report(db)


@router.get("/educator/export")
def export_educator_report(
    format: Literal["csv", "json"] = Query(default="csv"),
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    report = build_educator_report(db)
    if format == "json":
        return report
    csv_text = export_educator_report_csv(report)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="neurotrace_educator_cohort_report.csv"'},
    )
