"""
EdNet KT1 Dataset Acquisition, Validation & Streaming Subset Preparation.

Official Source: https://github.com/riiid/ednet
Official KT1 Link: http://bit.ly/ednet_kt1 -> Google Drive ID 1AmGcOs5U31wIIqvthn9ARqJMrMTFTcaw
License: Creative Commons Attribution-NonCommercial-ShareAlike 4.0 (CC BY-NC-SA 4.0)
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx

from ..config import (
    EDNET_KT1_DIR,
    EDNET_KT1_LEARNERS_DIR,
    EDNET_KT1_ZIP,
    EDNET_QUESTIONS_CSV,
    PROCESSED_DATA_DIR,
)

EDNET_KT1_DRIVE_URL = (
    "https://drive.usercontent.google.com/download"
    "?id=1AmGcOs5U31wIIqvthn9ARqJMrMTFTcaw&export=download&confirm=t"
)
REQUIRED_KT1_COLUMNS = {"timestamp", "solving_id", "question_id", "user_answer", "elapsed_time"}
REQUIRED_QUESTIONS_COLUMNS = {"question_id", "bundle_id", "correct_answer", "part", "tags"}


def load_questions_metadata(questions_csv: Path = EDNET_QUESTIONS_CSV) -> dict[str, dict]:
    if not questions_csv.exists():
        raise FileNotFoundError(f"EdNet questions metadata not found at {questions_csv}")
    with questions_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = set(reader.fieldnames or [])
        missing = REQUIRED_QUESTIONS_COLUMNS - fieldnames
        if missing:
            raise ValueError(f"questions.csv missing required columns: {sorted(missing)}")
        lookup: dict[str, dict] = {}
        for row in reader:
            qid = (row.get("question_id") or "").strip()
            if qid:
                lookup[qid] = {
                    "bundle_id": (row.get("bundle_id") or "").strip(),
                    "correct_answer": (row.get("correct_answer") or "").strip(),
                    "part": (row.get("part") or "").strip(),
                    "tags": (row.get("tags") or "").strip(),
                }
        return lookup


def validate_kt1_header(fieldnames: list[str] | None) -> None:
    cols = set(fieldnames or [])
    missing = REQUIRED_KT1_COLUMNS - cols
    if missing:
        raise ValueError(f"EdNet KT1 CSV missing required columns: {sorted(missing)}")


def download_ednet_kt1(
    dest_zip: Path = EDNET_KT1_ZIP,
    url: str = EDNET_KT1_DRIVE_URL,
    timeout_sec: float = 60.0,
) -> Path:
    """
    Download EdNet-KT1.zip with HTTP Range resume support and ZIP integrity check.
    Skips download if dest_zip already exists and is a valid zip archive.
    """
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    if dest_zip.exists() and dest_zip.stat().st_size > 0:
        try:
            with zipfile.ZipFile(dest_zip, "r") as zf:
                if len(zf.namelist()) > 0:
                    return dest_zip
        except zipfile.BadZipFile:
            dest_zip.unlink()

    part_path = dest_zip.with_suffix(".zip.part")
    existing_bytes = part_path.stat().st_size if part_path.exists() else 0
    headers = {"Range": f"bytes={existing_bytes}-"} if existing_bytes > 0 else {}

    with httpx.stream("GET", url, headers=headers, timeout=timeout_sec, follow_redirects=True) as resp:
        if resp.status_code == 416:
            # Already complete
            pass
        elif resp.status_code in (200, 206):
            ct = resp.headers.get("content-type", "")
            if "text/html" in ct.lower():
                raise RuntimeError(
                    "Google Drive returned an HTML page instead of the EdNet-KT1.zip binary stream."
                )
            mode = "ab" if (resp.status_code == 206 and existing_bytes > 0) else "wb"
            with part_path.open(mode) as out:
                for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                    if chunk:
                        out.write(chunk)
        else:
            raise RuntimeError(f"Failed to download EdNet-KT1.zip: HTTP {resp.status_code}")

    if not part_path.exists() or part_path.stat().st_size == 0:
        raise RuntimeError("Downloaded EdNet-KT1.zip.part is empty.")

    # Verify ZIP central directory before promoting
    with zipfile.ZipFile(part_path, "r") as zf:
        if len(zf.namelist()) == 0:
            raise RuntimeError("Downloaded archive contains no files.")
    part_path.replace(dest_zip)
    return dest_zip


def prepare_ednet_kt1_subset(
    zip_path: Path = EDNET_KT1_ZIP,
    learners_dir: Path = EDNET_KT1_LEARNERS_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
    questions_csv: Path = EDNET_QUESTIONS_CSV,
    max_learners: int = 800,
    min_interactions_per_learner: int = 20,
    max_interactions_total: int = 100000,
) -> dict:
    """
    Stream EdNet KT1 learner CSVs from zip_path (or existing learners_dir CSVs),
    validate schema, join questions.csv, preserve chronological ordering, and write
    a reproducible processed subset to data/processed/ednet_kt1_subset.csv.
    """
    questions_meta = load_questions_metadata(questions_csv)
    learners_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    processed_csv = processed_dir / "ednet_kt1_subset.csv"
    manifest_path = processed_dir / "ednet_kt1_manifest.json"

    selected_learners = 0
    total_interactions = 0
    unique_questions: set[str] = set()
    unique_skills: set[str] = set()
    correct_count = 0

    def _process_stream(user_id: str, text_stream: io.TextIOBase, raw_csv_bytes: Optional[bytes] = None) -> list[dict]:
        reader = csv.DictReader(text_stream)
        validate_kt1_header(reader.fieldnames)
        rows: list[tuple[int, int, dict]] = []
        for idx, row in enumerate(reader):
            ts_raw = (row.get("timestamp") or "").strip()
            qid = (row.get("question_id") or "").strip()
            u_ans = (row.get("user_answer") or "").strip()
            if not ts_raw or not qid or qid not in questions_meta:
                continue
            try:
                ts_ms = int(ts_raw)
                elapsed_ms = int(float(row.get("elapsed_time") or 0))
            except ValueError:
                continue
            qmeta = questions_meta[qid]
            if not qmeta["correct_answer"] or not u_ans:
                continue
            is_correct = 1 if u_ans == qmeta["correct_answer"] else 0
            primary_skill = (qmeta["tags"].split(";")[0].strip() if qmeta["tags"] else qid) or qid
            rows.append(
                (
                    ts_ms,
                    idx,
                    {
                        "learner_id": user_id,
                        "timestamp_ms": ts_ms,
                        "solving_id": (row.get("solving_id") or "").strip(),
                        "question_id": qid,
                        "primary_skill_id": primary_skill,
                        "tags": qmeta["tags"],
                        "part": qmeta["part"],
                        "user_answer": u_ans,
                        "correct_answer": qmeta["correct_answer"],
                        "is_correct": is_correct,
                        "elapsed_time_ms": max(0, elapsed_ms),
                    },
                )
            )
        if len(rows) < min_interactions_per_learner:
            return []
        rows.sort(key=lambda item: (item[0], item[1]))
        if raw_csv_bytes is not None:
            raw_out = learners_dir / f"{user_id}.csv"
            if not raw_out.exists():
                raw_out.write_bytes(raw_csv_bytes)
        return [item[2] for item in rows]

    out_fields = [
        "learner_id",
        "timestamp_ms",
        "solving_id",
        "question_id",
        "primary_skill_id",
        "tags",
        "part",
        "user_answer",
        "correct_answer",
        "is_correct",
        "elapsed_time_ms",
    ]

    existing_csvs = sorted(learners_dir.glob("*.csv")) if learners_dir.exists() else []
    if not zip_path.exists() and not existing_csvs:
        raise FileNotFoundError(
            f"Neither {zip_path} nor any CSVs in {learners_dir} exist."
        )

    with processed_csv.open("w", encoding="utf-8", newline="") as out_f:
        writer = csv.DictWriter(out_f, fieldnames=out_fields)
        writer.writeheader()

        if zip_path.exists():
            with zipfile.ZipFile(zip_path, "r") as zf:
                members = [
                    m for m in sorted(zf.namelist())
                    if m.endswith(".csv") and not m.startswith("__MACOSX")
                ]
                for member in members:
                    if selected_learners >= max_learners or total_interactions >= max_interactions_total:
                        break
                    user_id = Path(member).stem
                    raw_bytes = zf.read(member)
                    text_io = io.TextIOWrapper(io.BytesIO(raw_bytes), encoding="utf-8", newline="")
                    cleaned = _process_stream(user_id, text_io, raw_csv_bytes=raw_bytes)
                    if not cleaned:
                        continue
                    remaining = max_interactions_total - total_interactions
                    if len(cleaned) > remaining:
                        cleaned = cleaned[:remaining]
                    if len(cleaned) < min_interactions_per_learner:
                        continue
                    writer.writerows(cleaned)
                    selected_learners += 1
                    total_interactions += len(cleaned)
                    for r in cleaned:
                        unique_questions.add(r["question_id"])
                        unique_skills.add(r["primary_skill_id"])
                        correct_count += r["is_correct"]
        elif existing_csvs:
            for csv_path in existing_csvs:
                if selected_learners >= max_learners or total_interactions >= max_interactions_total:
                    break
                user_id = csv_path.stem
                with csv_path.open("r", encoding="utf-8", newline="") as f:
                    cleaned = _process_stream(user_id, f)
                if not cleaned:
                    continue
                remaining = max_interactions_total - total_interactions
                if len(cleaned) > remaining:
                    cleaned = cleaned[:remaining]
                if len(cleaned) < min_interactions_per_learner:
                    continue
                writer.writerows(cleaned)
                selected_learners += 1
                total_interactions += len(cleaned)
                for r in cleaned:
                    unique_questions.add(r["question_id"])
                    unique_skills.add(r["primary_skill_id"])
                    correct_count += r["is_correct"]
        else:
            raise FileNotFoundError(
                f"Neither {zip_path} nor any CSVs in {learners_dir} exist."
            )

    sha256 = hashlib.sha256(processed_csv.read_bytes()).hexdigest()
    manifest = {
        "dataset_name": "ednet_kt1_benchmark_subset",
        "official_source": "https://github.com/riiid/ednet",
        "license": "CC BY-NC-SA 4.0",
        "raw_zip_path": str(zip_path) if zip_path.exists() else None,
        "raw_zip_bytes": zip_path.stat().st_size if zip_path.exists() else None,
        "processed_csv_path": str(processed_csv),
        "processed_csv_bytes": processed_csv.stat().st_size,
        "processed_csv_sha256": sha256,
        "learners_count": selected_learners,
        "interactions_count": total_interactions,
        "unique_questions": len(unique_questions),
        "unique_primary_skills": len(unique_skills),
        "overall_correct_rate": round(correct_count / total_interactions, 4) if total_interactions else 0.0,
        "missing_fields_preserved_null": [
            "confidence_rating",
            "hint_usage",
            "retry_count",
            "attempt_number",
            "prerequisite_relationships",
        ],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
