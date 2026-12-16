from collections import defaultdict
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import (
    BenchmarkEvent,
    Concept,
    ConceptPrerequisite,
    DatasetIngestionRun,
    InteractionEvent,
    LearningSession,
    ModelVersion,
    QuestionAttempt,
    User,
)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/command-center")
def get_command_center(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempts = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id == current_user.id)
        .order_by(QuestionAttempt.created_at.asc())
        .all()
    )
    sessions_count = (
        db.query(func.count(LearningSession.id))
        .filter(LearningSession.user_id == current_user.id)
        .scalar()
        or 0
    )
    events_count = (
        db.query(func.count(InteractionEvent.id))
        .filter(InteractionEvent.user_id == current_user.id)
        .scalar()
        or 0
    )
    benchmark_events_count = db.query(func.count(BenchmarkEvent.id)).scalar() or 0
    ingestion_runs_count = db.query(func.count(DatasetIngestionRun.id)).scalar() or 0
    active_model = db.query(ModelVersion).filter(ModelVersion.status == "active").first()

    total_attempts = len(attempts)
    correct_attempts = sum(1 for a in attempts if a.is_correct)
    accuracy = round(correct_attempts / total_attempts, 4) if total_attempts > 0 else None
    avg_response_ms = (
        round(sum(a.response_duration_ms for a in attempts) / total_attempts, 1)
        if total_attempts > 0
        else None
    )

    concepts = db.query(Concept).order_by(Concept.difficulty_level.asc()).all()
    concept_breakdown = []
    for c in concepts:
        ca = [a for a in attempts if a.concept_id == c.id]
        concept_breakdown.append({
            "concept_id": c.id,
            "slug": c.slug,
            "name": c.name,
            "attempts": len(ca),
            "correct": sum(1 for a in ca if a.is_correct),
            "accuracy": round(sum(1 for a in ca if a.is_correct) / len(ca), 4) if ca else None,
        })

    return {
        "user_role": current_user.role,
        "data_provenance": "neurotrace_learn",
        "total_sessions": sessions_count,
        "total_attempts": total_attempts,
        "correct_attempts": correct_attempts,
        "empirical_accuracy": accuracy,
        "avg_response_ms": avg_response_ms,
        "total_interaction_events": events_count,
        "concept_breakdown": concept_breakdown,
        "benchmark_isolation": {
            "benchmark_events_count": benchmark_events_count,
            "ingestion_runs_count": ingestion_runs_count,
            "mixed_with_learner_data": False,
        },
        "active_model": {
            "name": active_model.name if active_model else None,
            "version": active_model.version if active_model else None,
            "model_type": active_model.model_type if active_model else None,
        },
    }


@router.get("/knowledge")
def get_knowledge_intelligence(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    concepts = db.query(Concept).order_by(Concept.difficulty_level.asc(), Concept.id.asc()).all()
    prereqs = db.query(ConceptPrerequisite).all()
    attempts = db.query(QuestionAttempt).filter(QuestionAttempt.user_id == current_user.id).all()

    prereq_map: dict[int, list[int]] = defaultdict(list)
    for p in prereqs:
        prereq_map[p.concept_id].append(p.prerequisite_concept_id)

    nodes = []
    for c in concepts:
        ca = [a for a in attempts if a.concept_id == c.id]
        acc = round(sum(1 for a in ca if a.is_correct) / len(ca), 4) if ca else None
        nodes.append({
            "id": c.id,
            "slug": c.slug,
            "name": c.name,
            "difficulty_level": c.difficulty_level,
            "attempts_count": len(ca),
            "correct_count": sum(1 for a in ca if a.is_correct),
            "empirical_mastery": acc,
            "prerequisite_ids": prereq_map.get(c.id, []),
        })

    return {
        "estimation_method": "empirical_accuracy_only",
        "note": "Mastery scores are computed strictly from observed learner attempts. Unpracticed concepts remain null.",
        "nodes": nodes,
        "edges": [
            {
                "from_concept_id": p.prerequisite_concept_id,
                "to_concept_id": p.concept_id,
                "relationship_source": p.relationship_source,
            }
            for p in prereqs
        ],
    }


@router.get("/memory")
def get_memory_intelligence(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempts = (
        db.query(QuestionAttempt, Concept)
        .join(Concept, QuestionAttempt.concept_id == Concept.id)
        .filter(QuestionAttempt.user_id == current_user.id)
        .order_by(QuestionAttempt.created_at.desc())
        .all()
    )

    by_concept: dict[int, dict] = {}
    for a, c in attempts:
        entry = by_concept.setdefault(
            c.id,
            {
                "concept_id": c.id,
                "concept_name": c.name,
                "attempts_count": 0,
                "correct_count": 0,
                "last_practiced_at": a.created_at,
                "first_practiced_at": a.created_at,
            },
        )
        entry["attempts_count"] += 1
        if a.is_correct:
            entry["correct_count"] += 1
        if a.created_at > entry["last_practiced_at"]:
            entry["last_practiced_at"] = a.created_at
        if a.created_at < entry["first_practiced_at"]:
            entry["first_practiced_at"] = a.created_at

    # Transparent rule-based revision queue only for concepts actually attempted with < 80% accuracy
    revision_queue = []
    for item in by_concept.values():
        acc = item["correct_count"] / item["attempts_count"]
        item["accuracy_rate"] = round(acc, 4)
        if acc < 0.8:
            revision_queue.append({
                "concept_id": item["concept_id"],
                "concept_name": item["concept_name"],
                "reason": f"Empirical accuracy is {round(acc * 100)}% across {item['attempts_count']} attempt(s).",
                "priority_score": round(1.0 - acc, 3),
            })
    revision_queue.sort(key=lambda x: x["priority_score"], reverse=True)

    return {
        "retention_model_status": "not_trained",
        "note": "Retention half-life / forgetting curves require longitudinal multi-day review data. Showing actual practice recency and empirical accuracy.",
        "concept_recency": list(by_concept.values()),
        "revision_queue": revision_queue,
    }


@router.get("/behaviour")
def get_learning_behaviour(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempts = (
        db.query(QuestionAttempt, Concept)
        .join(Concept, QuestionAttempt.concept_id == Concept.id)
        .filter(QuestionAttempt.user_id == current_user.id)
        .order_by(QuestionAttempt.created_at.asc())
        .all()
    )
    events = (
        db.query(InteractionEvent)
        .filter(InteractionEvent.user_id == current_user.id)
        .order_by(InteractionEvent.timestamp.desc())
        .limit(100)
        .all()
    )

    confidence_calibration = []
    for level in range(1, 6):
        bucket = [a for a, _ in attempts if a.confidence_before == level]
        if bucket:
            confidence_calibration.append({
                "confidence_level": level,
                "count": len(bucket),
                "actual_accuracy": round(sum(1 for a in bucket if a.is_correct) / len(bucket), 4),
            })

    return {
        "total_attempts": len(attempts),
        "total_events": len(events),
        "hint_events_count": sum(1 for e in events if e.event_type == "hint_requested"),
        "retry_events_count": sum(1 for e in events if e.event_type in ("retry_initiated", "answer_changed")),
        "confidence_calibration": confidence_calibration,
        "attempt_timeline": [
            {
                "attempt_id": a.id,
                "concept_name": c.name,
                "is_correct": a.is_correct,
                "response_duration_ms": a.response_duration_ms,
                "confidence_before": a.confidence_before,
                "hint_used_count": a.hint_used_count,
                "retry_count": a.retry_count,
                "created_at": a.created_at,
            }
            for a, c in attempts[-30:]
        ],
    }
