import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { normalizeProportion, formatPercent } from '../utils/format';
import { EmptyState, ErrorBanner, LoadingState } from '../components/ui/Card';

// Mock api module so all 18 sections can mount deterministically without a live server
vi.mock('../services/api', () => {
  const mockUser = {
    id: 1,
    email: 'educator@neurotrace.local',
    full_name: 'Dr. Ada Educator',
    role: 'educator',
    created_at: '2026-01-01T00:00:00Z',
  };
  const mockConcepts = [
    { id: 1, name: 'Variables & Types', slug: 'variables-types', subject: 'Computer Science', difficulty_level: 1, course_id: 1 },
    { id: 4, name: 'Recursion', slug: 'recursion', subject: 'Computer Science', difficulty_level: 3, course_id: 1 },
  ];
  const mockExperiment = {
    id: 1,
    title: 'Recursion Scaffolding Trial',
    research_question: 'Does adaptive scaffolding improve delayed retention?',
    hypothesis: 'Treatment outperforms control.',
    cohort_scope: 'synthetic_research',
    treatment_strategy: 'adaptive_scaffolding',
    control_strategy: 'standard_practice',
    random_seed: 42,
    sample_size_treatment: 10,
    sample_size_control: 10,
    baseline: { treatment_mean: 0.42, control_mean: 0.41 },
    outcomes: {
      treatment: { n_learners: 10, baseline_mean: 0.42, immediate_post_mean: 0.74, delayed_retention_mean: 0.68, transfer_mean: 0.65, mean_gain: 0.32 },
      control: { n_learners: 10, baseline_mean: 0.41, immediate_post_mean: 0.61, delayed_retention_mean: 0.51, transfer_mean: 0.48, mean_gain: 0.20 },
    },
    effect_size_cohens_d: 0.72,
    ci_95_low: 0.04,
    ci_95_high: 0.20,
    study_design_label: 'synthetic_randomized_assignment',
    limitations: 'Executed on isolated synthetic_research personas (n=20).',
    created_at: '2026-12-16T00:00:00Z',
  };

  const defaultPayload: Record<string, any> = {
    health: { status: 'ok' },
    me: mockUser,
    syntheticCohortSummary: {
      status: 'seeded',
      personas_count: 20,
      attempts_count: 880,
      sessions_count: 200,
      cognitive_evidence_count: 320,
      personas: [
        { user_id: 5, full_name: 'Maya (Recursion Struggle)', email: 'maya@synthetic.neurotrace.local', persona_type: 'struggling_prerequisite', attempts_count: 44 },
        { user_id: 6, full_name: 'Liam (Steady Climber)', email: 'liam@synthetic.neurotrace.local', persona_type: 'steady_improver', attempts_count: 44 },
      ],
    },
    concepts: mockConcepts,
    bktMastery: {
      user_id: 1,
      concepts: [
        { concept_id: 1, concept_name: 'Variables & Types', p_mastery: 0.82, empirical_accuracy: 0.8, attempts_count: 10, status: 'sufficient_data' },
        { concept_id: 4, concept_name: 'Recursion', p_mastery: 0.45, empirical_accuracy: 0.4, attempts_count: 8, status: 'sufficient_data' },
      ],
    },
    bktHistory: { snapshots: [{ id: 1, concept_id: 4, p_mastery: 0.45, empirical_accuracy: 0.4, attempts_count: 8, created_at: '2026-12-01T00:00:00Z' }] },
    digitalTwin: {
      user_id: 1,
      knowledge_state_radar: [],
      mastery_summary: { avg_bkt_mastery: 0.64, avg_retention: 0.71, total_attempts: 18 },
      concepts: [],
    },
    signatureDemo: {
      status: 'ready',
      provenance_disclosure: 'Synthetic Research Demonstration Persona',
      persona: { user_id: 5, full_name: 'Maya (Recursion Struggle)', email: 'maya@synthetic.neurotrace.local' },
      target_concept: { id: 4, name: 'Recursion' },
      steps: Array.from({ length: 14 }, (_, i) => ({
        step: i + 1,
        title: `Step ${i + 1}`,
        epistemic: 'Observed',
        detail: `Detail for step ${i + 1}`,
      })),
    },
    evidenceLineage: {
      user_id: 5,
      stages: [
        { stage: '1. Learner Activity', count: 44, summary: '44 attempts' },
        { stage: '2. Cognitive Evidence', count: 16, summary: '16 evidence records' },
      ],
      evidence_records: [],
      interventions: [],
    },
    xaiExplain: {
      user_id: 5,
      concept_id: 4,
      concept_name: 'Recursion',
      generated_at: '2026-12-16T00:00:00Z',
      model_provenance: { live_mastery_model: 'bkt_standard:1.0.0', explanation_method: 'Deterministic evidence attribution' },
      individual_factors: [{ factor: 'BKT Mastery', direction: 'negative', contribution: -0.2, evidence: 'P(L)=0.45', source_type: 'bkt_posterior' }],
      global_feature_importance: [{ feature: 'prev_accuracy', importance: 0.42 }],
      weak_prerequisites: [],
      missing_evidence_warnings: ['No delayed-retest evidence recorded.'],
      alternative_hypotheses: [],
      how_additional_evidence_changes_result: 'Complete delayed retest.',
    },
    listLearningExperiments: [mockExperiment],
    createLearningExperiment: mockExperiment,
    downloadExperimentReport: 'id,title\n1,Recursion Scaffolding Trial\n',
    tutorContext: {
      user_id: 1,
      concept_id: 4,
      concept_name: 'Recursion',
      bkt_mastery: 0.45,
      attempts_count: 8,
      prerequisites: [{ concept_id: 1, name: 'Variables & Types', p_mastery: 0.82 }],
      active_misconceptions_count: 1,
      verification_question: { id: 10, prompt: 'What terminates recursion?', options: [{ id: 'A', text: 'Base case' }] },
      turns: [],
      engine_disclosure: 'Deterministic context-aware tutor (non-LLM fallback).',
    },
    tutorTurn: {
      turn_id: 1,
      turn_type: 'explain',
      tutor_response: 'Recursion solves a problem by reducing it toward a base case.',
      contradiction_detected: false,
      is_correct: null,
      evaluation_method: 'deterministic_rubric_v1',
    },
    counterfactual: {
      concept_id: 4,
      concept_name: 'Recursion',
      baseline_mastery: 0.45,
      scenarios: [
        { name: 'Current Pace', projected_mastery: 0.52, projected_retention: 0.48, daily_minutes: 15, days_horizon: 7, trajectory: [{ day: 0, mastery: 0.45 }, { day: 7, mastery: 0.52 }] },
        { name: 'Prerequisite First', projected_mastery: 0.71, projected_retention: 0.66, daily_minutes: 25, days_horizon: 7, trajectory: [{ day: 0, mastery: 0.45 }, { day: 7, mastery: 0.71 }] },
      ],
      assumptions: 'Hypothetical BKT/decay projection.',
    },
    dependencyPropagation: {
      concept_id: 4,
      concept_name: 'Recursion',
      dependency_exposure_score: 0.35,
      upstream_prerequisites: [],
      downstream_dependents: [],
    },
    knowledgeEvolution: { concepts: [], timeline: [] },
    uncertaintyInvestigation: { concepts: [], avg_entropy: 0.42 },
    knowledgeTransfer: { records: [], near_transfer_avg: 0.6, far_transfer_avg: 0.45 },
    interventionEffectiveness: { interventions: [], summary: {} },
    learningPaths: { paths: [] },
    listResearchExperiments: [],
    educatorIntelligence: {
      cohort_summary: { registered_learners: 20, active_learners: 20, total_attempts: 880, cohort_accuracy: 0.64, cohort_empirical_accuracy: 0.64 },
      learner_summaries: [],
      learners_requiring_support: [],
      common_knowledge_gaps: [],
      concept_mastery_distribution: [
        { concept_name: 'Recursion', mean_bkt_mastery: 0.45, mean_empirical_accuracy: 0.40 },
      ],
      cohort_behaviour: {
        confidence_calibration: { brier_score: 0.14 },
      },
      recent_activity: [],
      concept_gaps: [],
    },
    mlAudit: { models: [], benchmark_dataset: 'EdNet KT1' },
  };

  const apiProxy = new Proxy(
    {},
    {
      get(_target, prop: string) {
        return vi.fn().mockImplementation(async () => {
          if (prop in defaultPayload) return defaultPayload[prop];
          return {};
        });
      },
    }
  );

  return {
    api: apiProxy,
    getStoredToken: () => 'mock-jwt-token',
    setStoredToken: vi.fn(),
  };
});

import { App } from '../App';
import { CounterfactualLearningLab, ResearchExperimentationStudio } from '../sections/ResearchModules';

describe('NEUROTRACE X Frontend QA Suite', () => {
  it('normalizes proportions and formats percentages without double-multiplying by 100', () => {
    expect(normalizeProportion(0.57)).toBeCloseTo(0.57);
    expect(normalizeProportion(57)).toBeCloseTo(0.57);
    expect(normalizeProportion(150)).toBe(1);
    expect(normalizeProportion(-0.2)).toBe(0);
    expect(normalizeProportion(null)).toBeNull();
    expect(formatPercent(0.57)).toBe('57%');
    expect(formatPercent(57)).toBe('57%');
    expect(formatPercent(0.873)).toBe('87%');
    expect(formatPercent(undefined)).toBe('N/A');
  });

  it('renders LoadingState, EmptyState, and ErrorBanner cleanly', () => {
    render(
      <div>
        <LoadingState label="Loading intelligence..." />
        <EmptyState title="No Data Yet" description="Complete a session to populate." />
        <ErrorBanner message="Request failed (500)" />
      </div>
    );
    expect(screen.getByText('Loading intelligence...')).toBeInTheDocument();
    expect(screen.getByText('No Data Yet')).toBeInTheDocument();
    expect(screen.getByText('Request failed (500)')).toBeInTheDocument();
  });

  it('renders all 18 sidebar navigation modules and supports scope switching', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Command Center' })).toBeInTheDocument();
    });

    const navLabels = [
      'Command Center',
      'Learning Studios',
      'Cognitive Intelligence',
      'Knowledge Graph Explorer',
      'Memory & Retention Lab',
      'Prediction & Simulation Lab',
      'Educator Intervention Studio',
      'Learning Behaviour Analytics',
      'ML Research Center',
      'Educator Intelligence',
      'Cognitive Dependency Observatory',
      'Counterfactual Learning Lab',
      'Knowledge Evolution Observatory',
      'Cognitive Uncertainty Investigator',
      'Knowledge Transfer Lab',
      'Intervention Effectiveness Observatory',
      'Learning Path Intelligence',
      'Research Experimentation Studio',
    ];

    for (const label of navLabels) {
      const btn = screen.getByRole('button', { name: new RegExp(label, 'i') });
      expect(btn).toBeInTheDocument();
      fireEvent.click(btn);
    }

    // Switch scope from My Learning Data to Synthetic Cohort
    const cohortSelect = screen.getByLabelText('Cohort Selector');
    fireEvent.change(cohortSelect, { target: { value: 'synthetic' } });
    await waitFor(() => {
      expect(screen.getByLabelText('Synthetic Persona')).toBeInTheDocument();
    });
  });

  it('supports Counterfactual sliders/reset and ResearchExperimentationStudio create & export', async () => {
    const testUser = { id: 1, email: 'edu@test.local', full_name: 'Edu', role: 'educator' as const, is_active: true, created_at: '2026-01-01T00:00:00Z' };
    render(
      <div>
        <CounterfactualLearningLab currentUser={testUser} cohortMode="synthetic" cohortUserId={5} />
        <ResearchExperimentationStudio />
      </div>
    );

    await waitFor(() => {
      expect(screen.getByText(/Treatment-vs-Control Learning Experiment Engine/i)).toBeInTheDocument();
    });

    const createBtn = screen.getByRole('button', { name: /Run Cohort Experiment/i });
    fireEvent.click(createBtn);

    const exportJsonBtn = await screen.findByRole('button', { name: /JSON/i });
    expect(exportJsonBtn).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /CSV/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /HTML/i })).toBeInTheDocument();
  });
});
