import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import Concept, ConceptPrerequisite, Course, Question, User
from ..schemas import ConceptOut, CourseOut, PrerequisiteRef, QuestionOption, QuestionOut

router = APIRouter(prefix="/api", tags=["curriculum"])


@router.get("/courses", response_model=list[CourseOut])
def list_courses(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(Course).order_by(Course.id.asc()).all()


@router.get("/concepts", response_model=list[ConceptOut])
def list_concepts(
    course_id: Optional[int] = Query(default=None),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Concept)
    if course_id is not None:
        query = query.filter(Concept.course_id == course_id)
    concepts = query.order_by(Concept.difficulty_level.asc(), Concept.id.asc()).all()

    counts = dict(
        db.query(Question.concept_id, func.count(Question.id))
        .group_by(Question.concept_id)
        .all()
    )
    prereq_rows = db.query(ConceptPrerequisite).all()
    concept_by_id = {c.id: c for c in db.query(Concept).all()}

    prereqs_by_concept: dict[int, list[PrerequisiteRef]] = {}
    for row in prereq_rows:
        target = concept_by_id.get(row.prerequisite_concept_id)
        if target:
            prereqs_by_concept.setdefault(row.concept_id, []).append(
                PrerequisiteRef(
                    prerequisite_concept_id=target.id,
                    slug=target.slug,
                    name=target.name,
                    relationship_source=row.relationship_source,
                )
            )

    return [
        ConceptOut(
            id=c.id,
            course_id=c.course_id,
            slug=c.slug,
            name=c.name,
            description=c.description,
            difficulty_level=c.difficulty_level,
            question_count=counts.get(c.id, 0),
            prerequisites=prereqs_by_concept.get(c.id, []),
        )
        for c in concepts
    ]


def _serialize_question(q: Question, concept: Concept) -> QuestionOut:
    raw_options = json.loads(q.options_json)
    return QuestionOut(
        id=q.id,
        course_id=q.course_id,
        concept_id=q.concept_id,
        concept_name=concept.name,
        concept_slug=concept.slug,
        prompt=q.prompt,
        options=[QuestionOption(**opt) for opt in raw_options],
        difficulty=q.difficulty,
        has_hint=bool(q.hint_text),
        source_provenance=q.source_provenance,
    )


@router.get("/questions", response_model=list[QuestionOut])
def list_questions(
    concept_id: Optional[int] = Query(default=None),
    concept_slug: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Question, Concept).join(Concept, Question.concept_id == Concept.id)
    if concept_id is not None:
        query = query.filter(Question.concept_id == concept_id)
    if concept_slug is not None:
        query = query.filter(Concept.slug == concept_slug)
    if difficulty is not None:
        query = query.filter(Question.difficulty == difficulty)
    rows = query.order_by(Concept.difficulty_level.asc(), Question.id.asc()).all()
    return [_serialize_question(q, c) for q, c in rows]


@router.get("/questions/{question_id}", response_model=QuestionOut)
def get_question(
    question_id: int,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Question, Concept)
        .join(Concept, Question.concept_id == Concept.id)
        .filter(Question.id == question_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    q, c = row
    return _serialize_question(q, c)
