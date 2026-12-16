from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="learner")  # 'learner' | 'educator'
    cohort_type = Column(String(32), nullable=False, default="real", index=True)  # 'real' | 'synthetic_research'
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    sessions = relationship("LearningSession", back_populates="user", cascade="all, delete-orphan")
    attempts = relationship("QuestionAttempt", back_populates="user", cascade="all, delete-orphan")
    events = relationship("InteractionEvent", back_populates="user", cascade="all, delete-orphan")
    confidence_records = relationship("ConfidenceRecord", back_populates="user", cascade="all, delete-orphan")
    mastery_snapshots = relationship("MasterySnapshot", back_populates="user", cascade="all, delete-orphan")
    revision_activities = relationship("RevisionActivity", back_populates="user", cascade="all, delete-orphan")


class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), unique=True, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    concepts = relationship("Concept", back_populates="course", cascade="all, delete-orphan")
    questions = relationship("Question", back_populates="course", cascade="all, delete-orphan")


class Concept(Base):
    __tablename__ = "concepts"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    slug = Column(String(128), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    difficulty_level = Column(Integer, nullable=False, default=1)  # 1..5
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    course = relationship("Course", back_populates="concepts")
    questions = relationship("Question", back_populates="concept", cascade="all, delete-orphan")
    prerequisites = relationship(
        "ConceptPrerequisite",
        foreign_keys="ConceptPrerequisite.concept_id",
        back_populates="concept",
        cascade="all, delete-orphan",
    )


class ConceptPrerequisite(Base):
    __tablename__ = "concept_prerequisites"
    __table_args__ = (
        UniqueConstraint("concept_id", "prerequisite_concept_id", name="uq_concept_prereq"),
    )

    id = Column(Integer, primary_key=True, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    prerequisite_concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    relationship_source = Column(String(64), nullable=False, default="curriculum_authored")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    concept = relationship("Concept", foreign_keys=[concept_id], back_populates="prerequisites")
    prerequisite_concept = relationship("Concept", foreign_keys=[prerequisite_concept_id])


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    external_id = Column(String(128), nullable=True, index=True)
    prompt = Column(Text, nullable=False)
    options_json = Column(Text, nullable=False)  # JSON array of {id, text}
    correct_answer = Column(String(64), nullable=False)
    hint_text = Column(Text, nullable=True)
    explanation = Column(Text, nullable=False)
    difficulty = Column(String(32), nullable=False, default="medium")  # easy | medium | hard
    source_provenance = Column(String(64), nullable=False, default="neurotrace_curated")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    course = relationship("Course", back_populates="questions")
    concept = relationship("Concept", back_populates="questions")


class LearningSession(Base):
    __tablename__ = "learning_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="SET NULL"), nullable=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True)
    mode = Column(String(64), nullable=False, default="practice")
    status = Column(String(32), nullable=False, default="active")  # active | completed
    started_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="sessions")
    attempts = relationship("QuestionAttempt", back_populates="session", cascade="all, delete-orphan")
    events = relationship("InteractionEvent", back_populates="session", cascade="all, delete-orphan")


class QuestionAttempt(Base):
    __tablename__ = "question_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("learning_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False, default=1)
    submitted_answer = Column(String(64), nullable=False)
    is_correct = Column(Boolean, nullable=False)
    response_duration_ms = Column(Integer, nullable=False)
    confidence_before = Column(Integer, nullable=True)  # 1..5 scale
    hint_used_count = Column(Integer, nullable=False, default=0)
    retry_count = Column(Integer, nullable=False, default=0)
    answer_changed = Column(Boolean, nullable=False, default=False)
    source_provenance = Column(String(64), nullable=False, default="neurotrace_learn")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    user = relationship("User", back_populates="attempts")
    session = relationship("LearningSession", back_populates="attempts")
    question = relationship("Question")
    concept = relationship("Concept")


class InteractionEvent(Base):
    """Common Event Schema storage for first-party NEUROTRACE Learn interactions."""
    __tablename__ = "interaction_events"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("learning_sessions.id", ondelete="CASCADE"), nullable=True, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=True, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True, index=True)
    event_type = Column(String(64), nullable=False, index=True)  # confidence_recorded, hint_requested, answer_changed, answer_submitted, retry_initiated
    timestamp = Column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)
    submitted_answer = Column(String(64), nullable=True)
    correctness = Column(Boolean, nullable=True)
    response_duration_ms = Column(Integer, nullable=True)
    confidence_rating = Column(Integer, nullable=True)
    hint_usage = Column(Integer, nullable=True)
    retry_count = Column(Integer, nullable=True)
    attempt_number = Column(Integer, nullable=True)
    source_provenance = Column(String(64), nullable=False, default="neurotrace_learn")
    metadata_json = Column(Text, nullable=True)

    user = relationship("User", back_populates="events")
    session = relationship("LearningSession", back_populates="events")


class ConfidenceRecord(Base):
    __tablename__ = "confidence_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("learning_sessions.id", ondelete="CASCADE"), nullable=True, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    confidence_rating = Column(Integer, nullable=False)  # 1..5
    recorded_before_answer = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    user = relationship("User", back_populates="confidence_records")


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), nullable=False)
    version = Column(String(64), nullable=False)
    model_type = Column(String(64), nullable=False)  # e.g., empirical_bayesian_baseline, bkt, dkt
    status = Column(String(32), nullable=False, default="registered")  # registered | active | archived
    metrics_json = Column(Text, nullable=True)
    trained_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class MasterySnapshot(Base):
    __tablename__ = "mastery_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    mastery_score = Column(Float, nullable=False)  # Computed strictly from actual attempts
    attempts_count = Column(Integer, nullable=False)
    accuracy_rate = Column(Float, nullable=False)
    estimation_method = Column(String(64), nullable=False, default="empirical_accuracy")
    model_version_id = Column(Integer, ForeignKey("model_versions.id", ondelete="SET NULL"), nullable=True)
    computed_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    user = relationship("User", back_populates="mastery_snapshots")
    concept = relationship("Concept")


class RevisionActivity(Base):
    __tablename__ = "revision_activities"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_type = Column(String(64), nullable=False)  # targeted_practice | prerequisite_review
    reason = Column(Text, nullable=False)
    priority_score = Column(Float, nullable=False)
    status = Column(String(32), nullable=False, default="pending")  # pending | completed | dismissed
    scheduled_for = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    user = relationship("User", back_populates="revision_activities")
    concept = relationship("Concept")


class DatasetIngestionRun(Base):
    """Tracks reproducible public dataset ingestion runs, completely separate from NEUROTRACE users."""
    __tablename__ = "dataset_ingestion_runs"

    id = Column(Integer, primary_key=True, index=True)
    dataset_name = Column(String(64), nullable=False, index=True)  # ednet_kt1 | oulad
    source_url = Column(String(512), nullable=False)
    file_path = Column(String(512), nullable=True)
    records_processed = Column(Integer, nullable=False, default=0)
    records_inserted = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="completed")  # pending | running | completed | failed
    verified_fields_json = Column(Text, nullable=True)
    missing_fields_json = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    events = relationship("BenchmarkEvent", back_populates="ingestion_run", cascade="all, delete-orphan")


class BenchmarkEvent(Base):
    """Common Event Schema storage for public benchmark datasets (EdNet KT1, OULAD), isolated from real users."""
    __tablename__ = "benchmark_events"

    id = Column(Integer, primary_key=True, index=True)
    ingestion_run_id = Column(Integer, ForeignKey("dataset_ingestion_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    source_provenance = Column(String(64), nullable=False, index=True)  # ednet_kt1 | oulad
    external_user_id = Column(String(128), nullable=False, index=True)
    external_question_id = Column(String(128), nullable=False, index=True)
    external_concept_id = Column(String(128), nullable=True, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    submitted_answer = Column(String(64), nullable=True)
    correctness = Column(Boolean, nullable=True)
    response_duration_ms = Column(Integer, nullable=True)
    confidence_rating = Column(Integer, nullable=True)  # NULL for EdNet/OULAD (never fabricated)
    hint_usage = Column(Integer, nullable=True)         # NULL for EdNet/OULAD
    retry_count = Column(Integer, nullable=True)        # NULL for EdNet/OULAD
    attempt_number = Column(Integer, nullable=True)
    session_id = Column(String(128), nullable=True)
    source_record_id = Column(String(256), nullable=True)
    raw_metadata_json = Column(Text, nullable=True)

    ingestion_run = relationship("DatasetIngestionRun", back_populates="events")


class BKTParameters(Base):
    """Configurable Bayesian Knowledge Tracing parameters (global default or per-concept)."""
    __tablename__ = "bkt_parameters"

    id = Column(Integer, primary_key=True, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=True, unique=True, index=True)
    p_l0 = Column(Float, nullable=False, default=0.25)  # Initial mastery probability
    p_t = Column(Float, nullable=False, default=0.15)   # Learning / transition probability
    p_g = Column(Float, nullable=False, default=0.20)   # Guess probability
    p_s = Column(Float, nullable=False, default=0.10)   # Slip probability
    model_version_id = Column(Integer, ForeignKey("model_versions.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class LearnerConceptMastery(Base):
    """Current BKT mastery state per learner and concept."""
    __tablename__ = "learner_concept_mastery"
    __table_args__ = (
        UniqueConstraint("user_id", "concept_id", name="uq_learner_concept_mastery"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    p_mastery = Column(Float, nullable=False)
    attempts_count = Column(Integer, nullable=False, default=0)
    correct_count = Column(Integer, nullable=False, default=0)
    estimation_status = Column(String(32), nullable=False, default="insufficient_data")  # insufficient_data | active
    explanation = Column(Text, nullable=False)
    model_version_id = Column(Integer, ForeignKey("model_versions.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class RetentionEstimate(Base):
    """Time-aware exponential decay retention estimate per learner and concept."""
    __tablename__ = "retention_estimates"
    __table_args__ = (
        UniqueConstraint("user_id", "concept_id", name="uq_retention_user_concept"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    m0 = Column(Float, nullable=False)
    decay_lambda = Column(Float, nullable=False)
    estimated_retention = Column(Float, nullable=False)
    elapsed_hours = Column(Float, nullable=False)
    last_event_at = Column(DateTime(timezone=True), nullable=False)
    revision_count = Column(Integer, nullable=False, default=0)
    is_empirically_validated = Column(Boolean, nullable=False, default=False)
    uncertainty_note = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class ModelExperiment(Base):
    """Persisted ML experiment metadata, split details, checkpoints, and honest evaluation results."""
    __tablename__ = "model_experiments"

    id = Column(Integer, primary_key=True, index=True)
    model_name = Column(String(128), nullable=False, index=True)
    model_family = Column(String(64), nullable=False, index=True)  # bkt | dkt | logreg_difficulty | xgb_difficulty | kmeans_behaviour
    model_version = Column(String(64), nullable=False)
    dataset_name = Column(String(128), nullable=False)
    sample_size = Column(Integer, nullable=False, default=0)
    split_strategy = Column(String(128), nullable=False)
    status = Column(String(64), nullable=False)  # trained | blocked_missing_data | blocked_insufficient_data | blocked_environment
    metrics_json = Column(Text, nullable=True)
    config_json = Column(Text, nullable=True)
    checkpoint_path = Column(String(512), nullable=True)
    notes = Column(Text, nullable=True)
    evaluated_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class DigitalTwinSnapshot(Base):
    """Historical snapshot of a learner's unified Learning Digital Twin."""
    __tablename__ = "digital_twin_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


# --- Phase 6: NEUROTRACE X Additive Cognitive Intelligence Entities ---


class MisconceptionTaxonomy(Base):
    """Structured misconception catalog linked to concepts and upstream prerequisites."""
    __tablename__ = "misconception_taxonomy"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    prerequisite_concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True)
    severity = Column(String(32), nullable=False, default="moderate")  # low | moderate | high
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class QuestionDistractorMisconception(Base):
    """Maps specific MCQ distractor options to candidate misconceptions (evidence, not proof)."""
    __tablename__ = "question_distractor_misconceptions"
    __table_args__ = (
        UniqueConstraint("question_id", "option_id", "misconception_id", name="uq_q_opt_misconception"),
    )

    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    option_id = Column(String(16), nullable=False)
    misconception_id = Column(Integer, ForeignKey("misconception_taxonomy.id", ondelete="CASCADE"), nullable=False, index=True)
    diagnostic_weight = Column(Float, nullable=False, default=0.35)


class LearnerMisconceptionState(Base):
    """Learner-specific probabilistic misconception state with explicit evidence count & status."""
    __tablename__ = "learner_misconception_states"
    __table_args__ = (
        UniqueConstraint("user_id", "misconception_id", name="uq_learner_misconception"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    misconception_id = Column(Integer, ForeignKey("misconception_taxonomy.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    probability = Column(Float, nullable=False, default=0.0)
    evidence_count = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="insufficient_evidence")  # insufficient_evidence | candidate | confirmed
    supporting_evidence_json = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class CognitiveEvidence(Base):
    """Rich multi-modal learning evidence beyond right/wrong MCQ."""
    __tablename__ = "cognitive_evidence"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("learning_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="SET NULL"), nullable=True, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_type = Column(String(64), nullable=False, index=True)  # written_explanation | diagnostic | independent_followup | delayed_retest | transfer
    written_answer = Column(Text, nullable=True)
    explanation_text = Column(Text, nullable=True)
    reasoning_steps_json = Column(Text, nullable=True)
    is_correct = Column(Boolean, nullable=True)
    response_duration_ms = Column(Integer, nullable=True)
    confidence_before = Column(Integer, nullable=True)
    intervention_id = Column(Integer, nullable=True, index=True)
    source_activity_key = Column(String(128), nullable=True, index=True)
    source_provenance = Column(String(64), nullable=False, default="neurotrace_x")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class InterventionRecord(Base):
    """Contextual bandit / policy intervention log with pre-state, propensity, delivery, and follow-up outcome."""
    __tablename__ = "intervention_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    intervention_type = Column(String(64), nullable=False, index=True)
    reason = Column(Text, nullable=False)
    policy_name = Column(String(64), nullable=False, default="explainable_rule_bandit_v1")
    propensity_probability = Column(Float, nullable=False, default=0.5)
    context_json = Column(Text, nullable=True)
    pre_mastery = Column(Float, nullable=True)
    post_mastery = Column(Float, nullable=True)
    status = Column(String(32), nullable=False, default="recommended")  # recommended | delivered | evaluated | inconclusive
    followup_score = Column(Float, nullable=True)
    delayed_retention_score = Column(Float, nullable=True)
    transfer_score = Column(Float, nullable=True)
    learning_gain = Column(Float, nullable=True)
    recommended_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    evaluated_at = Column(DateTime(timezone=True), nullable=True)


class GeneratedChallenge(Base):
    """Curriculum-grounded generated challenges with validation & educator review status."""
    __tablename__ = "generated_challenges"

    id = Column(Integer, primary_key=True, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    challenge_type = Column(String(64), nullable=False)  # conceptual | misconception_diagnostic | progressive | multi_step | explanation | transfer | delayed_mastery
    difficulty = Column(String(32), nullable=False, default="medium")
    prompt = Column(Text, nullable=False)
    options_json = Column(Text, nullable=True)
    correct_answer = Column(String(128), nullable=False)
    explanation = Column(Text, nullable=False)
    rubric = Column(Text, nullable=True)
    prerequisite_ids_json = Column(Text, nullable=True)
    target_misconception_id = Column(Integer, ForeignKey("misconception_taxonomy.id", ondelete="SET NULL"), nullable=True)
    validation_status = Column(String(32), nullable=False, default="template_verified")  # template_verified | pending_review | approved
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class AgentExecutionLog(Base):
    """Audit trail of multi-agent orchestrator runs, agent decisions, confidence, and uncertainty."""
    __tablename__ = "agent_execution_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    orchestrator_run_id = Column(String(64), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False, index=True)
    inputs_summary_json = Column(Text, nullable=True)
    outputs_summary_json = Column(Text, nullable=True)
    confidence = Column(Float, nullable=True)
    uncertainty_note = Column(Text, nullable=True)
    decision_reason = Column(Text, nullable=True)
    executed_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


# --- Phase 7: NEUROTRACE X 2.0 Active Exploration Studios & Multi-Subject Tables ---


class SubjectPack(Base):
    """Reusable subject pack metadata (Computer Science, Mathematics, Physics, etc.)."""
    __tablename__ = "subject_packs"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class ExperimentRecord(Base):
    """Studio 1: Discovery & Experimentation Lab structured evidence."""
    __tablename__ = "experiment_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    template_slug = Column(String(64), nullable=False, index=True)
    hypothesis = Column(Text, nullable=False)
    parameters_json = Column(Text, nullable=False)
    predicted_outcome_json = Column(Text, nullable=False)
    observed_outcome_json = Column(Text, nullable=False)
    prediction_accuracy = Column(Float, nullable=False)
    explanation_text = Column(Text, nullable=True)
    iteration_count = Column(Integer, nullable=False, default=1)
    conclusion = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class TeachBackSession(Base):
    """Studio 2: Reasoning & Teach-Back Lab Socratic session evidence."""
    __tablename__ = "teach_back_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    learner_explanation = Column(Text, nullable=False)
    ai_followup_question = Column(Text, nullable=False)
    learner_followup_response = Column(Text, nullable=True)
    concept_coverage_score = Column(Float, nullable=False)
    completeness_score = Column(Float, nullable=False)
    factual_correctness_score = Column(Float, nullable=False)
    covered_elements_json = Column(Text, nullable=False)
    missing_elements_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class ConceptMapRecord(Base):
    """Studio 3: Knowledge Construction Studio learner & educator reference concept maps."""
    __tablename__ = "concept_maps"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    subject_slug = Column(String(64), nullable=False, default="computer-science")
    is_reference_map = Column(Boolean, nullable=False, default=False)
    nodes_json = Column(Text, nullable=False)
    edges_json = Column(Text, nullable=False)
    coverage_score = Column(Float, nullable=True)
    relationship_correctness_score = Column(Float, nullable=True)
    missing_links_json = Column(Text, nullable=True)
    incorrect_links_json = Column(Text, nullable=True)
    circular_links_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class DebuggingAttempt(Base):
    """Studio 4: Debugging & Error Investigation Lab records."""
    __tablename__ = "debugging_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    case_slug = Column(String(64), nullable=False, index=True)
    identified_error = Column(Text, nullable=False)
    error_category = Column(String(64), nullable=False)
    repair_explanation = Column(Text, nullable=False)
    repaired_solution = Column(Text, nullable=False)
    is_correct_repair = Column(Boolean, nullable=False)
    hints_used = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class ProjectSubmission(Base):
    """Studio 5: Project & Mission Studio interdisciplinary project records."""
    __tablename__ = "project_submissions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    mission_slug = Column(String(64), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True)
    proposal_text = Column(Text, nullable=True)
    research_notes = Column(Text, nullable=True)
    completed_milestones_json = Column(Text, nullable=False, default="[]")
    decisions_justification = Column(Text, nullable=True)
    final_submission = Column(Text, nullable=True)
    educator_feedback = Column(Text, nullable=True)
    rubric_score = Column(Float, nullable=True)
    status = Column(String(32), nullable=False, default="in_progress")  # in_progress | submitted | reviewed
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class ScenarioDecision(Base):
    """Studio 6: Scenario & Decision Arena branching decision records."""
    __tablename__ = "scenario_decisions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    scenario_slug = Column(String(64), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True)
    path_taken_json = Column(Text, nullable=False)
    chosen_option = Column(String(64), nullable=False)
    justification_text = Column(Text, nullable=False)
    reasoning_quality_score = Column(Float, nullable=False)
    outcome_summary = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class CognitiveMission(Base):
    """Studio 7: Adaptive Cognitive Exploration Missions assembled by the Orchestrator."""
    __tablename__ = "cognitive_missions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    mission_title = Column(String(255), nullable=False)
    target_concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True)
    mission_reason = Column(Text, nullable=False)
    steps_json = Column(Text, nullable=False)
    current_step_index = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="active")  # active | completed
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class TutorInteraction(Base):
    """Part E: Context-aware Cognitive Tutor dialogue & verification turns."""
    __tablename__ = "tutor_interactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True)
    turn_type = Column(String(32), nullable=False)  # explain | hint | reasoning_check | practice_verify
    hint_level = Column(Integer, nullable=False, default=0)
    learner_input = Column(Text, nullable=True)
    tutor_response = Column(Text, nullable=False)
    contradiction_detected = Column(Boolean, nullable=False, default=False)
    is_correct = Column(Boolean, nullable=True)
    confidence_before = Column(Integer, nullable=True)
    evaluation_method = Column(String(64), nullable=False, default="deterministic_rubric_v1")
    source_provenance = Column(String(64), nullable=False, default="neurotrace_tutor")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class LearningExperiment(Base):
    """Part C: Reproducible Treatment-vs-Control Learning Experiment Engine."""
    __tablename__ = "learning_experiments"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    research_question = Column(Text, nullable=False)
    hypothesis = Column(Text, nullable=False)
    cohort_scope = Column(String(64), nullable=False, default="synthetic_research")
    treatment_strategy = Column(String(64), nullable=False)
    control_strategy = Column(String(64), nullable=False)
    random_seed = Column(Integer, nullable=False, default=42)
    sample_size_treatment = Column(Integer, nullable=False, default=0)
    sample_size_control = Column(Integer, nullable=False, default=0)
    baseline_json = Column(Text, nullable=False)
    outcomes_json = Column(Text, nullable=False)
    effect_size_cohens_d = Column(Float, nullable=True)
    ci_95_low = Column(Float, nullable=True)
    ci_95_high = Column(Float, nullable=True)
    study_design_label = Column(String(64), nullable=False, default="synthetic_randomized_assignment")
    limitations = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
