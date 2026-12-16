import csv
import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from sqlalchemy.orm import Session

from ..config import RAW_DATA_DIR
from ..models import BenchmarkEvent, DatasetIngestionRun

EDNET_VERIFIED_FIELDS = [
    "timestamp (Unix ms)",
    "solving_id (session/bundle id)",
    "question_id",
    "user_answer",
    "elapsed_time (ms)",
    "questions.csv: correct_answer",
    "questions.csv: tags",
    "questions.csv: part",
    "questions.csv: bundle_id",
]

EDNET_MISSING_FIELDS = [
    "confidence_rating (NULL - not in EdNet KT1)",
    "hint_usage (NULL - not in EdNet KT1)",
    "retry_count (NULL - not in EdNet KT1)",
    "attempt_number (NULL - not in EdNet KT1)",
    "prerequisite_relationships (not in EdNet)",
]


def load_ednet_question_metadata(questions_csv_path: Optional[Path] = None) -> dict[str, dict]:
    """Load EdNet questions.csv into a lightweight lookup dict keyed by question_id."""
    path = questions_csv_path or (RAW_DATA_DIR / "ednet_contents" / "contents" / "questions.csv")
    if not path.exists():
        return {}

    lookup: dict[str, dict] = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            qid = row.get("question_id")
            if qid:
                lookup[qid] = {
                    "correct_answer": row.get("correct_answer"),
                    "tags": row.get("tags"),
                    "part": row.get("part"),
                    "bundle_id": row.get("bundle_id"),
                }
    return lookup


def _iter_ednet_csv_streams(source_dir: Path) -> Iterator[tuple[str, io.TextIOWrapper]]:
    """Yield (external_user_id, text_stream) from .csv files or .zip archives without loading all files into memory."""
    if not source_dir.exists():
        return

    for csv_path in sorted(source_dir.glob("*.csv")):
        user_id = csv_path.stem
        with csv_path.open("r", encoding="utf-8", newline="") as f:
            yield user_id, f

    for zip_path in sorted(source_dir.glob("*.zip")):
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in sorted(zf.namelist()):
                if member.endswith(".csv") and not member.startswith("__MACOSX"):
                    user_id = Path(member).stem
                    with zf.open(member, "r") as raw_stream:
                        yield user_id, io.TextIOWrapper(raw_stream, encoding="utf-8", newline="")


def ingest_ednet_kt1_subset(
    db: Session,
    source_dir: Optional[Path] = None,
    questions_csv_path: Optional[Path] = None,
    max_records: int = 500,
) -> DatasetIngestionRun:
    """Stream and ingest a bounded subset of EdNet KT1 learner CSVs into benchmark_events."""
    target_dir = source_dir or (RAW_DATA_DIR / "ednet_kt1")
    run = DatasetIngestionRun(
        dataset_name="ednet_kt1",
        source_url="https://github.com/riiid/ednet",
        file_path=str(target_dir),
        records_processed=0,
        records_inserted=0,
        status="running",
        verified_fields_json=json.dumps(EDNET_VERIFIED_FIELDS),
        missing_fields_json=json.dumps(EDNET_MISSING_FIELDS),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    question_meta = load_ednet_question_metadata(questions_csv_path)
    processed = 0
    inserted = 0
    batch: list[BenchmarkEvent] = []

    try:
        for ext_user_id, stream in _iter_ednet_csv_streams(target_dir):
            if inserted >= max_records:
                break
            reader = csv.DictReader(stream)
            user_rows: list[tuple[int, int, dict]] = []
            for idx, row in enumerate(reader):
                processed += 1
                ts_raw = row.get("timestamp")
                if not ts_raw or not row.get("question_id"):
                    continue
                try:
                    ts_ms = int(ts_raw)
                except ValueError:
                    continue
                user_rows.append((ts_ms, idx, row))

            # Preserve temporal ordering per learner sequence
            user_rows.sort(key=lambda item: (item[0], item[1]))

            for ts_ms, idx, row in user_rows:
                if inserted >= max_records:
                    break
                qid = row["question_id"].strip()
                user_ans = row.get("user_answer", "").strip() or None
                elapsed_raw = row.get("elapsed_time", "").strip()
                elapsed_ms = int(elapsed_raw) if elapsed_raw.isdigit() else None
                solving_id = row.get("solving_id", "").strip() or None

                q_info = question_meta.get(qid)
                correctness = None
                ext_concept_id = None
                if q_info:
                    ext_concept_id = q_info.get("tags") or None
                    if user_ans and q_info.get("correct_answer"):
                        correctness = user_ans.lower() == q_info["correct_answer"].strip().lower()

                batch.append(
                    BenchmarkEvent(
                        ingestion_run_id=run.id,
                        source_provenance="ednet_kt1",
                        external_user_id=ext_user_id,
                        external_question_id=qid,
                        external_concept_id=ext_concept_id,
                        timestamp=datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc),
                        submitted_answer=user_ans,
                        correctness=correctness,
                        response_duration_ms=elapsed_ms,
                        confidence_rating=None,
                        hint_usage=None,
                        retry_count=None,
                        attempt_number=None,
                        session_id=solving_id,
                        source_record_id=f"{ext_user_id}:{idx}",
                        raw_metadata_json=json.dumps({
                            "part": q_info.get("part") if q_info else None,
                            "bundle_id": q_info.get("bundle_id") if q_info else None,
                        }),
                    )
                )
                inserted += 1

                if len(batch) >= 250:
                    db.bulk_save_objects(batch)
                    db.commit()
                    batch.clear()

        if batch:
            db.bulk_save_objects(batch)
            db.commit()

        run.records_processed = processed
        run.records_inserted = inserted
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        if inserted == 0:
            run.notes = (
                f"No EdNet KT1 CSV/ZIP files found in {target_dir}. "
                "Place {user_id}.csv files from EdNet KT1 there to ingest real learner sequences."
            )
        else:
            run.notes = f"Streamed and ingested {inserted} temporally ordered EdNet KT1 events."
        db.commit()
        db.refresh(run)
        return run
    except Exception as exc:
        run.status = "failed"
        run.notes = f"Ingestion error: {exc}"
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
        raise
