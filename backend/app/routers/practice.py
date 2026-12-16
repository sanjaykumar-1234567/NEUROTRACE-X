import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import assert_learner_access, get_current_user
from ..database import get_db
from ..models import (
    Concept,
    ConfidenceRecord,
    InteractionEvent,
    LearningSession,
    MasterySnapshot,
    ModelVersion,
    Question,
    QuestionAttempt,
    User,
)
from ..services.cognitive_integration import run_automatic_cognitive_update
from ..services.ml_bkt import recompute_learner_bkt_for_concept
from ..services.ml_retention import update_retention_for_concept
from ..schemas import (
    AttemptHistoryItem,
    AttemptOut,
    AttemptSubmitRequest,
    CommonEventSchema,
    ConfidenceCreateRequest,
    ConfidenceOut,
    HintEventOut,
    HintEventRequest,
    RetryEventOut,
    RetryEventRequest,
    SessionCreateRequest,
    SessionOut,
)

router = APIRouter(prefix="/api", tags=["practice"])


def _get_owned_session(session_id: int, current_user: User, db: Session) -> LearningSession:
    session = db.query(LearningSession).filter(LearningSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learning session not found")
    assert_learner_access(session.user_id, current_user)
    return session


@router.post("/sessions", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.concept_id is not None:
        concept = db.query(Concept).filter(Concept.id == payload.concept_id).first()
        if not concept:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found")
    session = LearningSession(
        user_id=current_user.id,
        course_id=payload.course_id,
        concept_id=payload.concept_id,
        mode=payload.mode,
        status="active",
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return SessionOut(
        id=session.id,
        user_id=session.user_id,
        course_id=session.course_id,
        concept_id=session.concept_id,
        mode=session.mode,
        status=session.status,
        started_at=session.started_at,
        ended_at=session.ended_at,
        attempt_count=0,
        correct_count=0,
    )


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(LearningSession)
        .filter(LearningSession.user_id == current_user.id)
        .order_by(LearningSession.started_at.desc())
        .all()
    )
    results: list[SessionOut] = []
    for s in sessions:
        attempts = db.query(QuestionAttempt).filter(QuestionAttempt.session_id == s.id).all()
        results.append(
            SessionOut(
                id=s.id,
                user_id=s.user_id,
                course_id=s.course_id,
                concept_id=s.concept_id,
                mode=s.mode,
                status=s.status,
                started_at=s.started_at,
                ended_at=s.ended_at,
                attempt_count=len(attempts),
                correct_count=sum(1 for a in attempts if a.is_correct),
            )
        )
    return results


@router.post("/sessions/{session_id}/end", response_model=SessionOut)
def end_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = _get_owned_session(session_id, current_user, db)
    if session.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot end another user's session")
    session.status = "completed"
    session.ended_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    attempts = db.query(QuestionAttempt).filter(QuestionAttempt.session_id == session.id).all()
    return SessionOut(
        id=session.id,
        user_id=session.user_id,
        course_id=session.course_id,
        concept_id=session.concept_id,
        mode=session.mode,
        status=session.status,
        started_at=session.started_at,
        ended_at=session.ended_at,
        attempt_count=len(attempts),
        correct_count=sum(1 for a in attempts if a.is_correct),
    )


@router.post("/confidence", response_model=ConfidenceOut, status_code=status.HTTP_201_CREATED)
def record_confidence(
    payload: ConfidenceCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    question = db.query(Question).filter(Question.id == payload.question_id).first()
    if not question:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    if payload.session_id is not None:
        session = _get_owned_session(payload.session_id, current_user, db)
        if session.user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Session belongs to another user")

    record = ConfidenceRecord(
        user_id=current_user.id,
        session_id=payload.session_id,
        question_id=question.id,
        concept_id=question.concept_id,
        confidence_rating=payload.confidence_rating,
        recorded_before_answer=payload.recorded_before_answer,
    )
    db.add(record)
    db.add(
        InteractionEvent(
            user_id=current_user.id,
            session_id=payload.session_id,
            question_id=question.id,
            concept_id=question.concept_id,
            event_type="confidence_recorded",
            confidence_rating=payload.confidence_rating,
            source_provenance="neurotrace_learn",
            metadata_json=json.dumps({"recorded_before_answer": payload.recorded_before_answer}),
        )
    )
    db.commit()
    db.refresh(record)
    return record


@router.post("/events/hint", response_model=HintEventOut)
def request_hint(
    payload: HintEventRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = _get_owned_session(payload.session_id, current_user, db)
    if session.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Session belongs to another user")
    question = db.query(Question).filter(Question.id == payload.question_id).first()
    if not question:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")

    event = InteractionEvent(
        user_id=current_user.id,
        session_id=session.id,
        question_id=question.id,
        concept_id=question.concept_id,
        event_type="hint_requested",
        hint_usage=1,
        attempt_number=payload.attempt_number,
        source_provenance="neurotrace_learn",
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return HintEventOut(
        question_id=question.id,
        hint_text=question.hint_text or "Break the problem down into smaller subproblems and check edge cases.",
        event_id=event.id,
        timestamp=event.timestamp,
    )


@router.post("/events/retry", response_model=RetryEventOut)
def record_retry_or_change(
    payload: RetryEventRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = _get_owned_session(payload.session_id, current_user, db)
    if session.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Session belongs to another user")
    question = db.query(Question).filter(Question.id == payload.question_id).first()
    if not question:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")

    event = InteractionEvent(
        user_id=current_user.id,
        session_id=session.id,
        question_id=question.id,
        concept_id=question.concept_id,
        event_type=payload.event_type,
        submitted_answer=payload.new_answer,
        retry_count=payload.retry_count,
        attempt_number=payload.attempt_number,
        source_provenance="neurotrace_learn",
        metadata_json=json.dumps({
            "previous_answer": payload.previous_answer,
            "new_answer": payload.new_answer,
        }),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return RetryEventOut(event_id=event.id, event_type=event.event_type, timestamp=event.timestamp)


@router.post("/attempts", response_model=AttemptOut, status_code=status.HTTP_201_CREATED)
def submit_attempt(
    payload: AttemptSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = _get_owned_session(payload.session_id, current_user, db)
    if session.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Session belongs to another user")

    row = (
        db.query(Question, Concept)
        .join(Concept, Question.concept_id == Concept.id)
        .filter(Question.id == payload.question_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    question, concept = row

    prior_count = (
        db.query(func.count(QuestionAttempt.id))
        .filter(
            QuestionAttempt.user_id == current_user.id,
            QuestionAttempt.question_id == question.id,
        )
        .scalar()
        or 0
    )
    attempt_number = prior_count + 1
    is_correct = payload.submitted_answer.strip().upper() == question.correct_answer.strip().upper()

    attempt = QuestionAttempt(
        user_id=current_user.id,
        session_id=session.id,
        question_id=question.id,
        concept_id=concept.id,
        attempt_number=attempt_number,
        submitted_answer=payload.submitted_answer.strip(),
        is_correct=is_correct,
        response_duration_ms=payload.response_duration_ms,
        confidence_before=payload.confidence_before,
        hint_used_count=payload.hint_used_count,
        retry_count=payload.retry_count,
        answer_changed=payload.answer_changed,
        source_provenance="neurotrace_learn",
    )
    db.add(attempt)

    event = InteractionEvent(
        user_id=current_user.id,
        session_id=session.id,
        question_id=question.id,
        concept_id=concept.id,
        event_type="answer_submitted",
        submitted_answer=payload.submitted_answer.strip(),
        correctness=is_correct,
        response_duration_ms=payload.response_duration_ms,
        confidence_rating=payload.confidence_before,
        hint_usage=payload.hint_used_count,
        retry_count=payload.retry_count,
        attempt_number=attempt_number,
        source_provenance="neurotrace_learn",
        metadata_json=json.dumps({"answer_changed": payload.answer_changed}),
    )
    db.add(event)

    # Update BKT concept mastery, Retention estimate, and Cognitive Integration atomically
    try:
        db.flush()
        recompute_learner_bkt_for_concept(db, current_user.id, concept.id, rebuild_history=False)
        update_retention_for_concept(db, current_user.id, concept.id)
        run_automatic_cognitive_update(
            db=db,
            user_id=current_user.id,
            trigger_activity="practice_attempt",
            studio_key="learn",
            concept_id=concept.id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(attempt)

    return AttemptOut(
        id=attempt.id,
        user_id=attempt.user_id,
        session_id=attempt.session_id,
        question_id=attempt.question_id,
        concept_id=attempt.concept_id,
        concept_name=concept.name,
        attempt_number=attempt.attempt_number,
        submitted_answer=attempt.submitted_answer,
        is_correct=attempt.is_correct,
        correct_answer=question.correct_answer,
        explanation=question.explanation,
        response_duration_ms=attempt.response_duration_ms,
        confidence_before=attempt.confidence_before,
        hint_used_count=attempt.hint_used_count,
        retry_count=attempt.retry_count,
        answer_changed=attempt.answer_changed,
        source_provenance=attempt.source_provenance,
        created_at=attempt.created_at,
    )


@router.get("/attempts/history", response_model=list[AttemptHistoryItem])
def get_attempt_history(
    user_id: Optional[int] = Query(default=None),
    session_id: Optional[int] = Query(default=None),
    concept_id: Optional[int] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_user_id = user_id if user_id is not None else current_user.id
    assert_learner_access(target_user_id, current_user)

    query = (
        db.query(QuestionAttempt, Question, Concept)
        .join(Question, QuestionAttempt.question_id == Question.id)
        .join(Concept, QuestionAttempt.concept_id == Concept.id)
        .filter(QuestionAttempt.user_id == target_user_id)
    )
    if session_id is not None:
        query = query.filter(QuestionAttempt.session_id == session_id)
    if concept_id is not None:
        query = query.filter(QuestionAttempt.concept_id == concept_id)

    rows = query.order_by(QuestionAttempt.created_at.desc()).limit(limit).all()
    return [
        AttemptHistoryItem(
            id=a.id,
            session_id=a.session_id,
            question_id=a.question_id,
            question_prompt=q.prompt,
            concept_id=a.concept_id,
            concept_name=c.name,
            attempt_number=a.attempt_number,
            submitted_answer=a.submitted_answer,
            correct_answer=q.correct_answer,
            is_correct=a.is_correct,
            response_duration_ms=a.response_duration_ms,
            confidence_before=a.confidence_before,
            hint_used_count=a.hint_used_count,
            retry_count=a.retry_count,
            answer_changed=a.answer_changed,
            source_provenance=a.source_provenance,
            created_at=a.created_at,
        )
        for a, q, c in rows
    ]


@router.get("/events/common", response_model=list[CommonEventSchema])
def get_common_events(
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    events = (
        db.query(InteractionEvent)
        .filter(InteractionEvent.user_id == current_user.id)
        .order_by(InteractionEvent.timestamp.desc())
        .limit(limit)
        .all()
    )
    return [
        CommonEventSchema(
            user_identifier=f"neurotrace_user_{e.user_id}",
            question_identifier=f"question_{e.question_id}" if e.question_id else "none",
            concept_identifier=f"concept_{e.concept_id}" if e.concept_id else None,
            timestamp=e.timestamp,
            submitted_answer=e.submitted_answer,
            correctness=e.correctness,
            response_duration_ms=e.response_duration_ms,
            confidence_rating=e.confidence_rating,
            hint_usage=e.hint_usage,
            retry_count=e.retry_count,
            attempt_number=e.attempt_number,
            session_identifier=f"session_{e.session_id}" if e.session_id else None,
            source_provenance=e.source_provenance,
            source_record_id=f"ie_{e.id}",
        )
        for e in events
    ]
