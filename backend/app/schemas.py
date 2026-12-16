from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


# --- Auth & Users ---

class UserRegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["learner", "educator"] = "learner"


class UserLoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Curriculum & Questions ---

class CourseOut(BaseModel):
    id: int
    code: str
    title: str
    description: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PrerequisiteRef(BaseModel):
    prerequisite_concept_id: int
    slug: str
    name: str
    relationship_source: str


class ConceptOut(BaseModel):
    id: int
    course_id: int
    slug: str
    name: str
    description: Optional[str] = None
    difficulty_level: int
    question_count: int = 0
    prerequisites: list[PrerequisiteRef] = []


class QuestionOption(BaseModel):
    id: str
    text: str


class QuestionOut(BaseModel):
    id: int
    course_id: int
    concept_id: int
    concept_name: str
    concept_slug: str
    prompt: str
    options: list[QuestionOption]
    difficulty: str
    has_hint: bool
    source_provenance: str


class QuestionRevealOut(BaseModel):
    question_id: int
    correct_answer: str
    explanation: str


# --- Common Event Schema ---

class CommonEventSchema(BaseModel):
    user_identifier: str
    question_identifier: str
    concept_identifier: Optional[str] = None
    timestamp: datetime
    submitted_answer: Optional[str] = None
    correctness: Optional[bool] = None
    response_duration_ms: Optional[int] = None
    confidence_rating: Optional[int] = None
    hint_usage: Optional[int] = None
    retry_count: Optional[int] = None
    attempt_number: Optional[int] = None
    session_identifier: Optional[str] = None
    source_provenance: str
    source_record_id: Optional[str] = None


# --- Practice Sessions, Confidence, Hints, Retries, Attempts ---

class SessionCreateRequest(BaseModel):
    course_id: Optional[int] = None
    concept_id: Optional[int] = None
    mode: str = "practice"


class SessionOut(BaseModel):
    id: int
    user_id: int
    course_id: Optional[int] = None
    concept_id: Optional[int] = None
    mode: str
    status: str
    started_at: datetime
    ended_at: Optional[datetime] = None
    attempt_count: int = 0
    correct_count: int = 0

    model_config = {"from_attributes": True}


class ConfidenceCreateRequest(BaseModel):
    session_id: Optional[int] = None
    question_id: int
    confidence_rating: int = Field(..., ge=1, le=5)
    recorded_before_answer: bool = True


class ConfidenceOut(BaseModel):
    id: int
    user_id: int
    session_id: Optional[int] = None
    question_id: int
    concept_id: int
    confidence_rating: int
    recorded_before_answer: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class HintEventRequest(BaseModel):
    session_id: int
    question_id: int
    attempt_number: int = Field(default=1, ge=1)


class HintEventOut(BaseModel):
    question_id: int
    hint_text: str
    event_id: int
    timestamp: datetime


class RetryEventRequest(BaseModel):
    session_id: int
    question_id: int
    previous_answer: Optional[str] = None
    new_answer: Optional[str] = None
    event_type: Literal["retry_initiated", "answer_changed"] = "retry_initiated"
    retry_count: int = Field(default=1, ge=0)
    attempt_number: int = Field(default=1, ge=1)


class RetryEventOut(BaseModel):
    event_id: int
    event_type: str
    timestamp: datetime


class AttemptSubmitRequest(BaseModel):
    session_id: int
    question_id: int
    submitted_answer: str
    response_duration_ms: int = Field(..., ge=0)
    confidence_before: Optional[int] = Field(default=None, ge=1, le=5)
    hint_used_count: int = Field(default=0, ge=0)
    retry_count: int = Field(default=0, ge=0)
    answer_changed: bool = False


class AttemptOut(BaseModel):
    id: int
    user_id: int
    session_id: int
    question_id: int
    concept_id: int
    concept_name: str
    attempt_number: int
    submitted_answer: str
    is_correct: bool
    correct_answer: str
    explanation: str
    response_duration_ms: int
    confidence_before: Optional[int] = None
    hint_used_count: int
    retry_count: int
    answer_changed: bool
    source_provenance: str
    created_at: datetime


class AttemptHistoryItem(BaseModel):
    id: int
    session_id: int
    question_id: int
    question_prompt: str
    concept_id: int
    concept_name: str
    attempt_number: int
    submitted_answer: str
    correct_answer: str
    is_correct: bool
    response_duration_ms: int
    confidence_before: Optional[int] = None
    hint_used_count: int
    retry_count: int
    answer_changed: bool
    source_provenance: str
    created_at: datetime


# --- Learner Profile & Real Analytics ---

class ConceptMasteryStat(BaseModel):
    concept_id: int
    slug: str
    name: str
    difficulty_level: int
    attempts_count: int
    correct_count: int
    accuracy_rate: Optional[float] = None
    avg_response_ms: Optional[float] = None
    avg_confidence: Optional[float] = None
    total_hints_used: int
    total_retries: int
    last_practiced_at: Optional[datetime] = None


class LearnerProfileOut(BaseModel):
    user: UserOut
    total_sessions: int
    total_attempts: int
    correct_attempts: int
    overall_accuracy: Optional[float] = None
    avg_response_ms: Optional[float] = None
    avg_confidence: Optional[float] = None
    concept_stats: list[ConceptMasteryStat]
    data_provenance: str = "neurotrace_learn"


# --- Datasets ---

class DatasetIngestionRunOut(BaseModel):
    id: int
    dataset_name: str
    source_url: str
    file_path: Optional[str] = None
    records_processed: int
    records_inserted: int
    status: str
    verified_fields: list[str]
    missing_fields: list[str]
    notes: Optional[str] = None
    started_at: datetime
    completed_at: Optional[datetime] = None


class BenchmarkEventOut(BaseModel):
    id: int
    ingestion_run_id: int
    source_provenance: str
    external_user_id: str
    external_question_id: str
    external_concept_id: Optional[str] = None
    timestamp: datetime
    submitted_answer: Optional[str] = None
    correctness: Optional[bool] = None
    response_duration_ms: Optional[int] = None
    confidence_rating: Optional[int] = None
    hint_usage: Optional[int] = None
    retry_count: Optional[int] = None
    attempt_number: Optional[int] = None
    session_id: Optional[str] = None
    source_record_id: Optional[str] = None


class DatasetIngestRequest(BaseModel):
    dataset_name: Literal["ednet_kt1", "oulad"]
    max_records: int = Field(default=500, ge=1, le=50000)
    raw_path: Optional[str] = None
