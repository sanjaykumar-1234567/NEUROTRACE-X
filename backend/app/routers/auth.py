from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import (
    assert_learner_access,
    create_access_token,
    get_current_user,
    hash_password,
    require_educator,
    verify_password,
)
from ..database import get_db
from ..models import Concept, LearningSession, QuestionAttempt, User
from ..schemas import (
    ConceptMasteryStat,
    LearnerProfileOut,
    TokenResponse,
    UserLoginRequest,
    UserOut,
    UserRegisterRequest,
)

router = APIRouter(prefix="/api", tags=["auth-and-users"])


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    user = User(
        email=payload.email.lower().strip(),
        full_name=payload.full_name.strip(),
        role=payload.role,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email, user.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/auth/login", response_model=TokenResponse)
def login_user(payload: UserLoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive")
    token = create_access_token(user.id, user.email, user.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.get("/users", response_model=list[UserOut])
def list_users(
    _educator: User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    """Educator-only endpoint to list registered NEUROTRACE accounts."""
    return db.query(User).order_by(User.created_at.desc()).all()


def _build_learner_profile(user: User, db: Session) -> LearnerProfileOut:
    total_sessions = db.query(func.count(LearningSession.id)).filter(LearningSession.user_id == user.id).scalar() or 0
    attempts = db.query(QuestionAttempt).filter(QuestionAttempt.user_id == user.id).all()
    total_attempts = len(attempts)
    correct_attempts = sum(1 for a in attempts if a.is_correct)
    overall_accuracy = round(correct_attempts / total_attempts, 4) if total_attempts > 0 else None
    avg_response_ms = round(sum(a.response_duration_ms for a in attempts) / total_attempts, 1) if total_attempts > 0 else None
    conf_values = [a.confidence_before for a in attempts if a.confidence_before is not None]
    avg_confidence = round(sum(conf_values) / len(conf_values), 2) if conf_values else None

    concepts = db.query(Concept).order_by(Concept.difficulty_level.asc(), Concept.id.asc()).all()
    concept_stats: list[ConceptMasteryStat] = []
    for concept in concepts:
        c_attempts = [a for a in attempts if a.concept_id == concept.id]
        c_count = len(c_attempts)
        c_correct = sum(1 for a in c_attempts if a.is_correct)
        c_conf = [a.confidence_before for a in c_attempts if a.confidence_before is not None]
        concept_stats.append(
            ConceptMasteryStat(
                concept_id=concept.id,
                slug=concept.slug,
                name=concept.name,
                difficulty_level=concept.difficulty_level,
                attempts_count=c_count,
                correct_count=c_correct,
                accuracy_rate=round(c_correct / c_count, 4) if c_count > 0 else None,
                avg_response_ms=round(sum(a.response_duration_ms for a in c_attempts) / c_count, 1) if c_count > 0 else None,
                avg_confidence=round(sum(c_conf) / len(c_conf), 2) if c_conf else None,
                total_hints_used=sum(a.hint_used_count for a in c_attempts),
                total_retries=sum(a.retry_count for a in c_attempts),
                last_practiced_at=max((a.created_at for a in c_attempts), default=None),
            )
        )

    return LearnerProfileOut(
        user=UserOut.model_validate(user),
        total_sessions=total_sessions,
        total_attempts=total_attempts,
        correct_attempts=correct_attempts,
        overall_accuracy=overall_accuracy,
        avg_response_ms=avg_response_ms,
        avg_confidence=avg_confidence,
        concept_stats=concept_stats,
    )


@router.get("/learners/me/profile", response_model=LearnerProfileOut)
def get_my_learner_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _build_learner_profile(current_user, db)


@router.get("/learners/{user_id}/profile", response_model=LearnerProfileOut)
def get_learner_profile_by_id(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_learner_access(user_id, current_user)
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learner not found")
    return _build_learner_profile(target, db)
