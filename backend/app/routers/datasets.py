import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_educator
from ..config import RAW_DATA_DIR
from ..database import get_db
from ..models import BenchmarkEvent, DatasetIngestionRun, User
from ..schemas import BenchmarkEventOut, DatasetIngestRequest, DatasetIngestionRunOut
from ..services.dataset_ingestor import (
    EDNET_MISSING_FIELDS,
    EDNET_VERIFIED_FIELDS,
    ingest_ednet_kt1_subset,
)

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


def _serialize_run(run: DatasetIngestionRun) -> DatasetIngestionRunOut:
    return DatasetIngestionRunOut(
        id=run.id,
        dataset_name=run.dataset_name,
        source_url=run.source_url,
        file_path=run.file_path,
        records_processed=run.records_processed,
        records_inserted=run.records_inserted,
        status=run.status,
        verified_fields=json.loads(run.verified_fields_json) if run.verified_fields_json else [],
        missing_fields=json.loads(run.missing_fields_json) if run.missing_fields_json else [],
        notes=run.notes,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


@router.get("/status")
def get_dataset_status(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    runs = db.query(DatasetIngestionRun).order_by(DatasetIngestionRun.started_at.desc()).all()
    total_benchmark_events = db.query(func.count(BenchmarkEvent.id)).scalar() or 0
    ednet_questions_path = RAW_DATA_DIR / "ednet_contents" / "contents" / "questions.csv"
    ednet_kt1_dir = RAW_DATA_DIR / "ednet_kt1"
    kt1_files = list(ednet_kt1_dir.glob("*.csv")) + list(ednet_kt1_dir.glob("*.zip")) if ednet_kt1_dir.exists() else []

    return {
        "total_benchmark_events": total_benchmark_events,
        "isolated_from_neurotrace_users": True,
        "datasets": {
            "ednet_kt1": {
                "official_source": "https://github.com/riiid/ednet",
                "contents_metadata_present": ednet_questions_path.exists(),
                "raw_subset_files_detected": len(kt1_files),
                "verified_fields": EDNET_VERIFIED_FIELDS,
                "missing_fields": EDNET_MISSING_FIELDS,
            },
            "oulad": {
                "official_source": "https://analyse.kmi.open.ac.uk/open_dataset",
                "status": "inspected_strategy_documented",
                "notes": "Course-level activity and assessment analytics strategy documented; deferred to avoid delaying core app.",
            },
        },
        "ingestion_runs": [_serialize_run(r) for r in runs],
    }


@router.post("/ingest", response_model=DatasetIngestionRunOut, status_code=status.HTTP_201_CREATED)
def trigger_dataset_ingestion(
    payload: DatasetIngestRequest,
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    if payload.dataset_name == "oulad":
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="OULAD ingestion is documented as a secondary strategy and not yet enabled.",
        )
    source_dir = Path(payload.raw_path) if payload.raw_path else None
    run = ingest_ednet_kt1_subset(db=db, source_dir=source_dir, max_records=payload.max_records)
    return _serialize_run(run)


@router.get("/events", response_model=list[BenchmarkEventOut])
def list_benchmark_events(
    source_provenance: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    query = db.query(BenchmarkEvent)
    if source_provenance:
        query = query.filter(BenchmarkEvent.source_provenance == source_provenance)
    rows = query.order_by(BenchmarkEvent.timestamp.asc()).limit(limit).all()
    return [
        BenchmarkEventOut(
            id=e.id,
            ingestion_run_id=e.ingestion_run_id,
            source_provenance=e.source_provenance,
            external_user_id=e.external_user_id,
            external_question_id=e.external_question_id,
            external_concept_id=e.external_concept_id,
            timestamp=e.timestamp,
            submitted_answer=e.submitted_answer,
            correctness=e.correctness,
            response_duration_ms=e.response_duration_ms,
            confidence_rating=e.confidence_rating,
            hint_usage=e.hint_usage,
            retry_count=e.retry_count,
            attempt_number=e.attempt_number,
            session_id=e.session_id,
            source_record_id=e.source_record_id,
        )
        for e in rows
    ]
