export type UserRole = 'learner' | 'educator';

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface PrerequisiteRef {
  prerequisite_concept_id: number;
  slug: string;
  name: string;
  relationship_source: string;
}

export interface Concept {
  id: number;
  course_id: number;
  slug: string;
  name: string;
  description?: string | null;
  difficulty_level: number;
  question_count: number;
  prerequisites: PrerequisiteRef[];
}

export interface QuestionOption {
  id: string;
  text: string;
}

export interface Question {
  id: number;
  course_id: number;
  concept_id: number;
  concept_name: string;
  concept_slug: string;
  prompt: string;
  options: QuestionOption[];
  difficulty: string;
  has_hint: boolean;
  source_provenance: string;
}

export interface LearningSession {
  id: number;
  user_id: number;
  course_id?: number | null;
  concept_id?: number | null;
  mode: string;
  status: string;
  started_at: string;
  ended_at?: string | null;
  attempt_count: number;
  correct_count: number;
}

export interface AttemptResult {
  id: number;
  user_id: number;
  session_id: number;
  question_id: number;
  concept_id: number;
  concept_name: string;
  attempt_number: number;
  submitted_answer: string;
  is_correct: boolean;
  correct_answer: string;
  explanation: string;
  response_duration_ms: number;
  confidence_before?: number | null;
  hint_used_count: number;
  retry_count: number;
  answer_changed: boolean;
  source_provenance: string;
  created_at: string;
}

export interface AttemptHistoryItem {
  id: number;
  session_id: number;
  question_id: number;
  question_prompt: string;
  concept_id: number;
  concept_name: string;
  attempt_number: number;
  submitted_answer: string;
  correct_answer: string;
  is_correct: boolean;
  response_duration_ms: number;
  confidence_before?: number | null;
  hint_used_count: number;
  retry_count: number;
  answer_changed: boolean;
  source_provenance: string;
  created_at: string;
}

export interface CommandCenterAnalytics {
  user_role: string;
  data_provenance: string;
  total_sessions: number;
  total_attempts: number;
  correct_attempts: number;
  empirical_accuracy: number | null;
  avg_response_ms: number | null;
  total_interaction_events: number;
  concept_breakdown: Array<{
    concept_id: number;
    slug: string;
    name: string;
    attempts: number;
    correct: number;
    accuracy: number | null;
  }>;
  benchmark_isolation: {
    benchmark_events_count: number;
    ingestion_runs_count: number;
    mixed_with_learner_data: boolean;
  };
  active_model: {
    name: string | null;
    version: string | null;
    model_type: string | null;
  };
}

export interface KnowledgeAnalytics {
  estimation_method: string;
  note: string;
  nodes: Array<{
    id: number;
    slug: string;
    name: string;
    difficulty_level: number;
    attempts_count: number;
    correct_count: number;
    empirical_mastery: number | null;
    prerequisite_ids: number[];
  }>;
  edges: Array<{
    from_concept_id: number;
    to_concept_id: number;
    relationship_source: string;
  }>;
}

export interface MemoryAnalytics {
  retention_model_status: string;
  note: string;
  concept_recency: Array<{
    concept_id: number;
    concept_name: string;
    attempts_count: number;
    correct_count: number;
    accuracy_rate: number;
    last_practiced_at: string;
    first_practiced_at: string;
  }>;
  revision_queue: Array<{
    concept_id: number;
    concept_name: string;
    reason: string;
    priority_score: number;
  }>;
}

export interface BehaviourAnalytics {
  total_attempts: number;
  total_events: number;
  hint_events_count: number;
  retry_events_count: number;
  confidence_calibration: Array<{
    confidence_level: number;
    count: number;
    actual_accuracy: number;
  }>;
  attempt_timeline: Array<{
    attempt_id: number;
    concept_name: string;
    is_correct: boolean;
    response_duration_ms: number;
    confidence_before: number | null;
    hint_used_count: number;
    retry_count: number;
    created_at: string;
  }>;
}

export interface DatasetIngestionRun {
  id: number;
  dataset_name: string;
  source_url: string;
  file_path: string | null;
  records_processed: number;
  records_inserted: number;
  status: string;
  verified_fields: string[];
  missing_fields: string[];
  notes: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface DatasetStatusResponse {
  total_benchmark_events: number;
  isolated_from_neurotrace_users: boolean;
  datasets: {
    ednet_kt1: {
      official_source: string;
      contents_metadata_present: boolean;
      raw_subset_files_detected: number;
      verified_fields: string[];
      missing_fields: string[];
    };
    oulad: {
      official_source: string;
      status: string;
      notes: string;
    };
  };
  ingestion_runs: DatasetIngestionRun[];
}

export interface BenchmarkEvent {
  id: number;
  ingestion_run_id: number;
  source_provenance: string;
  external_user_id: string;
  external_question_id: string;
  external_concept_id: string | null;
  timestamp: string;
  submitted_answer: string | null;
  correctness: boolean | null;
  response_duration_ms: number | null;
  confidence_rating: number | null;
  hint_usage: number | null;
  retry_count: number | null;
  attempt_number: number | null;
  session_id: string | null;
  source_record_id: string | null;
}
