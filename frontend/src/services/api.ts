import type {
  AttemptHistoryItem,
  AttemptResult,
  BehaviourAnalytics,
  BenchmarkEvent,
  CommandCenterAnalytics,
  Concept,
  DatasetIngestionRun,
  DatasetStatusResponse,
  KnowledgeAnalytics,
  LearningSession,
  MemoryAnalytics,
  Question,
  TokenResponse,
  User,
  UserRole,
} from '../types/api';

const TOKEN_KEY = 'neurotrace_token';
const GET_CACHE = new Map<string, { ts: number; data: unknown }>();
const IN_FLIGHT = new Map<string, Promise<unknown>>();
const CACHE_TTL_MS = 20_000;

export function invalidateApiCache(): void {
  GET_CACHE.clear();
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  invalidateApiCache();
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const token = getStoredToken();
  const cacheKey = `${token || 'anon'}:${path}`;

  if (method === 'GET') {
    const cached = GET_CACHE.get(cacheKey);
    if (cached && Date.now() - cached.ts < CACHE_TTL_MS) {
      return cached.data as T;
    }
    const inflight = IN_FLIGHT.get(cacheKey);
    if (inflight) {
      return inflight as Promise<T>;
    }
  } else {
    invalidateApiCache();
  }

  const headers = new Headers(options.headers || {});
  if (!headers.has('Content-Type') && options.body) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const exec = async (): Promise<T> => {
    const res = await fetch(path, { ...options, headers });
    if (!res.ok) {
      let detail = `Request failed (${res.status})`;
      try {
        const errBody = await res.json();
        if (errBody?.detail) {
          detail = typeof errBody.detail === 'string' ? errBody.detail : JSON.stringify(errBody.detail);
        }
      } catch {
        // ignore JSON parse error
      }
      throw new Error(detail);
    }
    const data = (await res.json()) as T;
    if (method === 'GET') {
      GET_CACHE.set(cacheKey, { ts: Date.now(), data });
    }
    return data;
  };

  if (method === 'GET') {
    const p = exec().finally(() => IN_FLIGHT.delete(cacheKey));
    IN_FLIGHT.set(cacheKey, p);
    return p;
  }
  return exec();
}

export const api = {
  health: () => request<{ status: string; service: string; database: string }>('/api/health'),

  register: (payload: { email: string; full_name: string; password: string; role: UserRole }) =>
    request<TokenResponse>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    request<TokenResponse>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  me: () => request<User>('/api/auth/me'),

  listUsers: () => request<User[]>('/api/users'),

  listConcepts: () => request<Concept[]>('/api/concepts'),

  listQuestions: (params?: { concept_slug?: string; difficulty?: string }) => {
    const search = new URLSearchParams();
    if (params?.concept_slug) search.set('concept_slug', params.concept_slug);
    if (params?.difficulty) search.set('difficulty', params.difficulty);
    const qs = search.toString();
    return request<Question[]>(`/api/questions${qs ? `?${qs}` : ''}`);
  },

  createSession: (payload: { concept_id?: number; mode?: string }) =>
    request<LearningSession>('/api/sessions', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listSessions: () => request<LearningSession[]>('/api/sessions'),

  endSession: (sessionId: number) =>
    request<LearningSession>(`/api/sessions/${sessionId}/end`, { method: 'POST' }),

  recordConfidence: (payload: {
    session_id?: number;
    question_id: number;
    confidence_rating: number;
    recorded_before_answer?: boolean;
  }) =>
    request('/api/confidence', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  requestHint: (payload: { session_id: number; question_id: number; attempt_number: number }) =>
    request<{ question_id: number; hint_text: string; event_id: number; timestamp: string }>('/api/events/hint', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  recordRetryOrChange: (payload: {
    session_id: number;
    question_id: number;
    previous_answer?: string | null;
    new_answer?: string | null;
    event_type: 'retry_initiated' | 'answer_changed';
    retry_count: number;
    attempt_number: number;
  }) =>
    request('/api/events/retry', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  submitAttempt: (payload: {
    session_id: number;
    question_id: number;
    submitted_answer: string;
    response_duration_ms: number;
    confidence_before?: number | null;
    hint_used_count: number;
    retry_count: number;
    answer_changed: boolean;
  }) =>
    request<AttemptResult>('/api/attempts', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  attemptHistory: (limit = 30) => request<AttemptHistoryItem[]>(`/api/attempts/history?limit=${limit}`),

  commandCenter: () => request<CommandCenterAnalytics>('/api/analytics/command-center'),
  knowledge: () => request<KnowledgeAnalytics>('/api/analytics/knowledge'),
  memory: () => request<MemoryAnalytics>('/api/analytics/memory'),
  behaviour: () => request<BehaviourAnalytics>('/api/analytics/behaviour'),

  datasetStatus: () => request<DatasetStatusResponse>('/api/datasets/status'),
  triggerIngest: (payload: { dataset_name: 'ednet_kt1' | 'oulad'; max_records: number }) =>
    request<DatasetIngestionRun>('/api/datasets/ingest', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listBenchmarkEvents: (limit = 50) => request<BenchmarkEvent[]>(`/api/datasets/events?limit=${limit}`),

  // Phase 2 ML & Learning Intelligence
  bktMastery: (userId?: number) =>
    request<any>(userId ? `/api/ml/bkt/mastery?user_id=${userId}` : '/api/ml/bkt/mastery'),
  bktHistory: (limit = 30, userId?: number) =>
    request<any[]>(`/api/ml/bkt/history?limit=${limit}${userId ? `&user_id=${userId}` : ''}`),
  dktStatus: () => request<any>('/api/ml/dkt/status'),
  runDkt: (epochs = 10) => request<any>(`/api/ml/dkt/run?epochs=${epochs}`, { method: 'POST' }),
  modelComparison: () => request<any>('/api/ml/comparison'),
  retentionProfile: (userId?: number) =>
    request<any>(userId ? `/api/ml/retention?user_id=${userId}` : '/api/ml/retention'),
  difficultyPrediction: () => request<any>('/api/ml/difficulty'),
  behaviourClusters: (scope: 'self' | 'cohort' = 'self', cohort?: string, userId?: number) => {
    const p = new URLSearchParams({ scope });
    if (cohort) p.set('cohort', cohort);
    if (userId) p.set('user_id', String(userId));
    return request<any>(`/api/ml/behaviour/clusters?${p.toString()}`);
  },
  confidenceCalibration: (userId?: number) =>
    request<any>(userId ? `/api/ml/calibration?user_id=${userId}` : '/api/ml/calibration'),
  learningFriction: (userId?: number) =>
    request<any>(userId ? `/api/ml/friction?user_id=${userId}` : '/api/ml/friction'),
  digitalTwin: (saveSnapshot = false) =>
    request<any>(`/api/ml/digital-twin?save_snapshot=${saveSnapshot}`),
  digitalTwinSnapshots: (limit = 5) => request<any[]>(`/api/ml/digital-twin/snapshots?limit=${limit}`),
  mlAudit: () => request<any>('/api/ml/audit'),
  bktEvaluate: () => request<any>('/api/ml/bkt/evaluate'),
  retentionValidate: () => request<any>('/api/ml/retention/validate'),

  // Phase 3 Adaptive Intelligence, Simulator, Educator & Reports
  revisionPlan: () => request<any>('/api/adaptive/revision-plan'),
  practiceRecommendations: (mode: string, limit = 10) =>
    request<any>(`/api/adaptive/practice-recommendations?mode=${mode}&limit=${limit}`),
  simulateWhatIf: (payload: {
    concept_id: number;
    user_id?: number;
    daily_practice_minutes: number;
    days_horizon: number;
    assumed_accuracy: number;
    revise_after_days: number;
    strengthen_prerequisite_first: boolean;
  }) =>
    request<any>('/api/adaptive/what-if', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  educatorIntelligence: (cohort: 'real' | 'synthetic' | 'all' = 'real') =>
    request<any>(`/api/educator/intelligence?cohort=${cohort}`),
  downloadReport: async (scope: 'learner' | 'educator', format: 'csv' | 'json') => {
    const token = getStoredToken();
    const res = await fetch(`/api/reports/${scope}/export?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `neurotrace_${scope}_report.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  // Phase 6: NEUROTRACE X Cognitive Intelligence & Autonomous Agents
  orchestrateCognitive: (userId?: number, persist = true) =>
    request<any>(
      `/api/cognitive/orchestrate?persist=${persist}${userId ? `&user_id=${userId}` : ''}`,
      { method: 'POST' }
    ),
  cognitiveMisconceptions: (userId?: number) =>
    request<any>(userId ? `/api/cognitive/misconceptions?user_id=${userId}` : '/api/cognitive/misconceptions'),
  cognitiveGraphReasoning: (userId?: number) =>
    request<any>(userId ? `/api/cognitive/graph-reasoning?user_id=${userId}` : '/api/cognitive/graph-reasoning'),
  cognitiveForecast: (userId?: number) =>
    request<any>(userId ? `/api/cognitive/forecast?user_id=${userId}` : '/api/cognitive/forecast'),
  submitCognitiveEvidence: (payload: {
    concept_id: number;
    session_id?: number;
    question_id?: number;
    evidence_type: string;
    written_answer?: string;
    explanation_text?: string;
    is_correct?: boolean;
    intervention_id?: number;
  }) =>
    request<any>('/api/cognitive/evidence', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listInterventions: (userId?: number) =>
    request<any>(userId ? `/api/cognitive/interventions?user_id=${userId}` : '/api/cognitive/interventions'),
  deliverIntervention: (id: number) =>
    request<any>(`/api/cognitive/interventions/${id}/deliver`, { method: 'POST' }),
  evaluateIntervention: (
    id: number,
    payload: { followup_score?: number; delayed_retention_score?: number; transfer_score?: number }
  ) =>
    request<any>(`/api/cognitive/interventions/${id}/evaluate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listChallenges: (conceptId?: number) =>
    request<any[]>(conceptId ? `/api/cognitive/challenges?concept_id=${conceptId}` : '/api/cognitive/challenges'),
  generateChallenge: (payload: { concept_id: number; challenge_type: string }) =>
    request<any>('/api/cognitive/challenges/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reviewChallenge: (id: number, validation_status: 'approved' | 'pending_review' | 'template_verified') =>
    request<any>(`/api/cognitive/challenges/${id}/review`, {
      method: 'PATCH',
      body: JSON.stringify({ validation_status }),
    }),

  // Phase 7: NEUROTRACE X 2.0 Active Exploration Studios & Multi-Subject
  listSubjects: () => request<any[]>('/api/subjects'),
  experimentTemplates: () => request<any[]>('/api/studios/experiments/templates'),
  previewExperiment: (template_slug: string, parameters: Record<string, number>) =>
    request<any>('/api/studios/experiments/preview', {
      method: 'POST',
      body: JSON.stringify({ template_slug, parameters }),
    }),
  submitExperiment: (payload: {
    concept_id: number;
    template_slug: string;
    hypothesis: string;
    parameters: Record<string, number>;
    predicted_value: number;
    explanation_text: string;
    conclusion: string;
  }) =>
    request<any>('/api/studios/experiments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listExperiments: () => request<any[]>('/api/studios/experiments'),

  submitTeachBack: (payload: {
    concept_id: number;
    learner_explanation: string;
    learner_followup_response?: string;
  }) =>
    request<any>('/api/studios/teach-back', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listTeachBacks: () => request<any[]>('/api/studios/teach-back'),

  submitConceptMap: (payload: {
    title: string;
    subject_slug: string;
    nodes: Array<{ id: string; label: string; x?: number; y?: number }>;
    edges: Array<{ from: string; to: string; label: string }>;
    is_reference_map?: boolean;
  }) =>
    request<any>('/api/studios/concept-maps', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateConceptMap: (
    mapId: number,
    payload: {
      title: string;
      subject_slug: string;
      nodes: Array<{ id: string; label: string; x?: number; y?: number }>;
      edges: Array<{ from: string; to: string; label: string }>;
      is_reference_map?: boolean;
    }
  ) =>
    request<any>(`/api/studios/concept-maps/${mapId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  listConceptMaps: (subjectSlug?: string) =>
    request<any[]>(subjectSlug ? `/api/studios/concept-maps?subject_slug=${subjectSlug}` : '/api/studios/concept-maps'),

  debuggingCases: () => request<any[]>('/api/studios/debugging/cases'),
  submitDebugging: (payload: {
    case_slug: string;
    identified_error: string;
    repair_explanation: string;
    repaired_solution: string;
    hints_used: number;
  }) =>
    request<any>('/api/studios/debugging', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listDebugging: () => request<any[]>('/api/studios/debugging'),

  projectTemplates: () => request<any[]>('/api/studios/projects/templates'),
  submitProject: (payload: {
    mission_slug: string;
    proposal_text?: string;
    research_notes?: string;
    completed_milestones: string[];
    decisions_justification?: string;
    final_submission?: string;
    status: string;
  }) =>
    request<any>('/api/studios/projects', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listProjects: () => request<any[]>('/api/studios/projects'),
  reviewProject: (projectId: number, payload: { educator_feedback: string; rubric_score: number; status: string }) =>
    request<any>(`/api/studios/projects/${projectId}/review`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  scenarioTemplates: () => request<any[]>('/api/studios/scenarios/templates'),
  submitScenario: (payload: { scenario_slug: string; chosen_option: string; justification_text: string }) =>
    request<any>('/api/studios/scenarios', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listScenarios: () => request<any[]>('/api/studios/scenarios'),

  activeDebugger: (userId?: number) =>
    request<any>(userId ? `/api/studios/cognitive/debugger?user_id=${userId}` : '/api/studios/cognitive/debugger'),
  masteryIntegrity: (userId?: number) =>
    request<any>(userId ? `/api/studios/cognitive/mastery-integrity?user_id=${userId}` : '/api/studios/cognitive/mastery-integrity'),
  cognitiveEvidenceList: (userId?: number, cohort?: string, limit = 100) => {
    const p = new URLSearchParams({ limit: String(limit) });
    if (userId) p.set('user_id', String(userId));
    if (cohort) p.set('cohort', cohort);
    return request<any[]>(`/api/cognitive/evidence?${p.toString()}`);
  },
  assembleMission: () => request<any>('/api/studios/cognitive/missions/assemble', { method: 'POST' }),
  listMissions: () => request<any[]>('/api/studios/cognitive/missions'),
  advanceMission: (missionId: number) =>
    request<any>(`/api/studios/cognitive/missions/${missionId}/advance`, { method: 'POST' }),
  agentLogs: (limit = 15, userId?: number) =>
    request<any[]>(`/api/cognitive/agent-logs?limit=${limit}${userId ? `&user_id=${userId}` : ''}`),
  benchmarkReport: () => request<any>('/api/ml/research/benchmark-report'),
  shadowPredictions: (userId?: number) =>
    request<any>(userId ? `/api/ml/predictions/shadow?user_id=${userId}` : '/api/ml/predictions/shadow'),
  syntheticCohortSummary: () => request<any>('/api/research/synthetic-cohort/summary'),
  syntheticCohortAggregate: () => request<any>('/api/research/synthetic-cohort/aggregate'),
  seedSyntheticCohort: () => request<any>('/api/research/synthetic-cohort/seed', { method: 'POST' }),
  resetSyntheticCohort: () => request<any>('/api/research/synthetic-cohort/reset', { method: 'DELETE' }),
  syntheticPersonaOverview: (personaUserId: number) =>
    request<any>(`/api/research/synthetic-cohort/persona/${personaUserId}/overview`),
  dependencyPropagation: (conceptId: number, userId?: number, simulatedGain = 0.25) =>
    request<any>(
      `/api/research/dependency-propagation?concept_id=${conceptId}&simulated_gain=${simulatedGain}${
        userId ? `&user_id=${userId}` : ''
      }`
    ),
  counterfactuals: (conceptId: number, userId?: number) =>
    request<any>(`/api/research/counterfactuals?concept_id=${conceptId}${userId ? `&user_id=${userId}` : ''}`),
  conceptStability: (userId?: number) =>
    request<any>(userId ? `/api/research/concept-stability?user_id=${userId}` : '/api/research/concept-stability'),
  learningPaths: (userId?: number, cohort?: string) => {
    const p = new URLSearchParams();
    if (userId) p.set('user_id', String(userId));
    if (cohort) p.set('cohort', cohort);
    const qs = p.toString();
    return request<any>(qs ? `/api/research/learning-paths?${qs}` : '/api/research/learning-paths');
  },
  listResearchExperiments: () => request<any[]>('/api/research/experiments'),
  createResearchExperiment: (payload: {
    experiment_name: string;
    dataset_scope: string;
    strategy_a: string;
    strategy_b: string;
    notes?: string;
  }) =>
    request<any>('/api/research/experiments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  evidenceLineage: (userId?: number, conceptId?: number) => {
    const p = new URLSearchParams();
    if (userId) p.set('user_id', String(userId));
    if (conceptId) p.set('concept_id', String(conceptId));
    const qs = p.toString();
    return request<any>(qs ? `/api/research/evidence-lineage?${qs}` : '/api/research/evidence-lineage');
  },
  xaiExplain: (userId?: number, conceptId?: number) => {
    const p = new URLSearchParams();
    if (userId) p.set('user_id', String(userId));
    if (conceptId) p.set('concept_id', String(conceptId));
    const qs = p.toString();
    return request<any>(qs ? `/api/research/explain?${qs}` : '/api/research/explain');
  },
  listLearningExperiments: () => request<any[]>('/api/research/learning-experiments'),
  createLearningExperiment: (payload: {
    title: string;
    research_question: string;
    hypothesis: string;
    treatment_strategy: string;
    control_strategy: string;
    cohort_scope?: string;
    random_seed?: number;
  }) =>
    request<any>('/api/research/learning-experiments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  downloadExperimentReport: async (expId: number, format: 'json' | 'csv' | 'html') => {
    const token = getStoredToken();
    const res = await fetch(`/api/research/learning-experiments/${expId}/report?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `neurotrace_experiment_${expId}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
  signatureDemo: () => request<any>('/api/research/signature-demo'),
  tutorContext: (conceptId?: number, userId?: number) => {
    const p = new URLSearchParams();
    if (conceptId) p.set('concept_id', String(conceptId));
    if (userId) p.set('user_id', String(userId));
    const qs = p.toString();
    return request<any>(qs ? `/api/studios/tutor/context?${qs}` : '/api/studios/tutor/context');
  },
  tutorTurn: (payload: {
    concept_id: number;
    turn_type: 'explain' | 'hint' | 'reasoning_check' | 'practice_verify';
    learner_input?: string;
    hint_level?: number;
    question_id?: number;
    confidence_before?: number;
  }) =>
    request<any>('/api/studios/tutor/turn', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  transferChallenges: () => request<any[]>('/api/research/transfer-challenges'),
  submitTransferChallenge: (payload: { challenge_slug: string; chosen_option: string; explanation_text: string }) =>
    request<any>('/api/research/transfer-challenges/submit', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  interventionObservatory: (cohort: 'real' | 'synthetic' | 'all' = 'real', userId?: number) =>
    request<any>(
      `/api/research/intervention-observatory?cohort=${cohort}${userId ? `&user_id=${userId}` : ''}`
    ),
  runBenchmarkPipeline: (maxLearners = 800, maxInteractions = 100000, epochs = 12) =>
    request<any>(
      `/api/ml/research/run-benchmark?max_learners=${maxLearners}&max_interactions=${maxInteractions}&epochs=${epochs}`,
      { method: 'POST' }
    ),
  digitalTwinV3: (userId?: number) =>
    request<any>(userId ? `/api/studios/digital-twin/v3?user_id=${userId}` : '/api/studios/digital-twin/v3'),
};
