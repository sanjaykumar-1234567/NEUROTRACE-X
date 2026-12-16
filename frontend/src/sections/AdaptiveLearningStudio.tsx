import { useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  HelpCircle,
  History,
  Play,
  RotateCcw,
  Sliders,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { api } from '../services/api';
import type {
  AttemptHistoryItem,
  AttemptResult,
  Concept,
  LearningSession,
  Question,
  User,
} from '../types/api';
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel, SuccessBanner } from '../components/ui/Card';
import { WhatIfTrajectoryChart } from '../components/ui/Charts';

const CONFIDENCE_LABELS = [
  { value: 1, label: '1 · Guessing' },
  { value: 2, label: '2 · Unsure' },
  { value: 3, label: '3 · Moderate' },
  { value: 4, label: '4 · Confident' },
  { value: 5, label: '5 · Certain' },
];

export function AdaptiveLearningStudio({ currentUser }: { currentUser: User }) {
  const isEducator = currentUser.role === 'educator';
  const [educatorIntel, setEducatorIntel] = useState<any | null>(null);
  const [simUserId, setSimUserId] = useState<number | null>(null);
  const [concepts, setConcepts] = useState<Concept[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string>('');
  const [questions, setQuestions] = useState<Question[]>([]);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [session, setSession] = useState<LearningSession | null>(null);
  const [sessions, setSessions] = useState<LearningSession[]>([]);
  const [history, setHistory] = useState<AttemptHistoryItem[]>([]);
  const [bktByConcept, setBktByConcept] = useState<Record<number, any>>({});

  // Phase 3: Adaptive Practice Mode & What-If Simulator
  const [practiceMode, setPracticeMode] = useState<string>('mixed_practice');
  const [selectionReason, setSelectionReason] = useState<string | null>(null);
  const [simConceptId, setSimConceptId] = useState<number | null>(null);
  const [simMinutes, setSimMinutes] = useState(20);
  const [simDays, setSimDays] = useState(7);
  const [simAccuracy, setSimAccuracy] = useState(0.75);
  const [simPrereq, setSimPrereq] = useState(false);
  const [simResult, setSimResult] = useState<any | null>(null);
  const [simComparison, setSimComparison] = useState<any | null>(null);
  const [simLoading, setSimLoading] = useState(false);

  // Phase 6: Written Evidence & Challenge Generator
  const [writtenExplanation, setWrittenExplanation] = useState('');
  const [evidenceSaved, setEvidenceSaved] = useState(false);
  const [generatedChallenges, setGeneratedChallenges] = useState<any[]>([]);
  const [genLoading, setGenLoading] = useState(false);
  const [transferChallenges, setTransferChallenges] = useState<any[]>([]);
  const [transferSlug, setTransferSlug] = useState<string>('');
  const [transferOption, setTransferOption] = useState<string>('A');
  const [transferExplanation, setTransferExplanation] = useState<string>('');
  const [transferResult, setTransferResult] = useState<any | null>(null);

  // Practice workflow state
  const [confidence, setConfidence] = useState<number | null>(null);
  const [confidenceLocked, setConfidenceLocked] = useState(false);
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [previousOption, setPreviousOption] = useState<string | null>(null);
  const [answerChanged, setAnswerChanged] = useState(false);
  const [hintText, setHintText] = useState<string | null>(null);
  const [hintCount, setHintCount] = useState(0);
  const [retryCount, setRetryCount] = useState(0);
  const [attemptResult, setAttemptResult] = useState<AttemptResult | null>(null);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const questionStartRef = useRef<number>(Date.now());

  const loadInitial = async () => {
    setLoading(true);
    setError(null);
    try {
      if (isEducator) {
        const [cList, intel, chList] = await Promise.all([
          api.listConcepts(),
          api.educatorIntelligence(),
          api.listChallenges(),
        ]);
        setConcepts(cList);
        setEducatorIntel(intel);
        setGeneratedChallenges(chList);
        if (cList.length > 0 && simConceptId === null) setSimConceptId(cList[0].id);
        const firstActive = intel.learner_summaries.find((l: any) => l.attempts_count > 0) || intel.learner_summaries[0];
        if (firstActive && simUserId === null) setSimUserId(firstActive.user_id);
      } else {
        const [cList, qList, sList, hList, bktRes, tList] = await Promise.all([
          api.listConcepts(),
          api.listQuestions(),
          api.listSessions(),
          api.attemptHistory(20),
          api.bktMastery(),
          api.transferChallenges(),
        ]);
        setTransferChallenges(tList || []);
        if (tList?.length && !transferSlug) setTransferSlug(tList[0].slug);
        setConcepts(cList);
        if (cList.length > 0 && simConceptId === null) {
          setSimConceptId(cList[0].id);
        }
        setQuestions(qList);
        setSessions(sList);
        setHistory(hList);
        const bktMap: Record<number, any> = {};
        for (const c of bktRes?.concepts || []) {
          bktMap[c.concept_id] = c;
        }
        setBktByConcept(bktMap);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load learning studio');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadInitial();
  }, [isEducator, currentUser.id]);

  const resetQuestionState = () => {
    setConfidence(null);
    setConfidenceLocked(false);
    setSelectedOption(null);
    setPreviousOption(null);
    setAnswerChanged(false);
    setHintText(null);
    setHintCount(0);
    setRetryCount(0);
    setAttemptResult(null);
    questionStartRef.current = Date.now();
  };

  const handleFilterConcept = async (slug: string) => {
    setSelectedSlug(slug);
    setError(null);
    try {
      const qList = await api.listQuestions(slug ? { concept_slug: slug } : undefined);
      setQuestions(qList);
      setCurrentIdx(0);
      resetQuestionState();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to filter questions');
    }
  };

  const handleStartSession = async () => {
    setError(null);
    try {
      const matchedConcept = concepts.find((c) => c.slug === selectedSlug);
      const created = await api.createSession({
        concept_id: matchedConcept?.id,
        mode: 'practice',
      });
      setSession(created);
      setSessions((prev) => [created, ...prev]);
      resetQuestionState();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not start session');
    }
  };

  const handleEndSession = async () => {
    if (!session) return;
    try {
      const ended = await api.endSession(session.id);
      setSession(null);
      setSessions((prev) => prev.map((s) => (s.id === ended.id ? ended : s)));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not end session');
    }
  };

  const currentQuestion = questions[currentIdx] ?? null;

  const handleRecordConfidence = async (level: number) => {
    if (!session || !currentQuestion) return;
    setError(null);
    try {
      await api.recordConfidence({
        session_id: session.id,
        question_id: currentQuestion.id,
        confidence_rating: level,
        recorded_before_answer: true,
      });
      setConfidence(level);
      setConfidenceLocked(true);
      questionStartRef.current = Date.now();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to record confidence');
    }
  };

  const handleSelectOption = async (optId: string) => {
    if (!session || !currentQuestion || attemptResult) return;
    if (selectedOption && selectedOption !== optId) {
      setAnswerChanged(true);
      setPreviousOption(selectedOption);
      try {
        await api.recordRetryOrChange({
          session_id: session.id,
          question_id: currentQuestion.id,
          previous_answer: selectedOption,
          new_answer: optId,
          event_type: 'answer_changed',
          retry_count: retryCount,
          attempt_number: retryCount + 1,
        });
      } catch {
        // non-blocking telemetry
      }
    }
    setSelectedOption(optId);
  };

  const handleRequestHint = async () => {
    if (!session || !currentQuestion) return;
    setError(null);
    try {
      const res = await api.requestHint({
        session_id: session.id,
        question_id: currentQuestion.id,
        attempt_number: retryCount + 1,
      });
      setHintText(res.hint_text);
      setHintCount((c) => c + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch hint');
    }
  };

  const handleSubmitAnswer = async () => {
    if (!session || !currentQuestion || !selectedOption) return;
    setSubmitting(true);
    setError(null);
    const elapsedMs = Math.max(100, Date.now() - questionStartRef.current);
    try {
      const result = await api.submitAttempt({
        session_id: session.id,
        question_id: currentQuestion.id,
        submitted_answer: selectedOption,
        response_duration_ms: elapsedMs,
        confidence_before: confidence,
        hint_used_count: hintCount,
        retry_count: retryCount,
        answer_changed: answerChanged,
      });
      setAttemptResult(result);
      const [sList, hList, bktRes] = await Promise.all([
        api.listSessions(),
        api.attemptHistory(20),
        api.bktMastery(),
      ]);
      setSessions(sList);
      setHistory(hList);
      const bktMap: Record<number, any> = {};
      for (const c of bktRes?.concepts || []) {
        bktMap[c.concept_id] = c;
      }
      setBktByConcept(bktMap);
      const updated = sList.find((s) => s.id === session.id);
      if (updated) setSession(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit attempt');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRetryQuestion = async () => {
    if (!session || !currentQuestion) return;
    const nextRetry = retryCount + 1;
    try {
      await api.recordRetryOrChange({
        session_id: session.id,
        question_id: currentQuestion.id,
        previous_answer: selectedOption,
        new_answer: null,
        event_type: 'retry_initiated',
        retry_count: nextRetry,
        attempt_number: nextRetry + 1,
      });
    } catch {
      // non-blocking
    }
    setRetryCount(nextRetry);
    setSelectedOption(null);
    setAttemptResult(null);
    setConfidenceLocked(false);
    setConfidence(null);
    questionStartRef.current = Date.now();
  };

  const handleNextQuestion = () => {
    if (questions.length === 0) return;
    setCurrentIdx((idx) => (idx + 1) % questions.length);
    resetQuestionState();
  };

  const handleApplyAdaptiveMode = async (mode: string) => {
    setPracticeMode(mode);
    setError(null);
    try {
      const rec = await api.practiceRecommendations(mode, 10);
      const recQuestions = rec.recommendations.map((r: any) => r.question);
      if (recQuestions.length > 0) {
        setQuestions(recQuestions);
        setCurrentIdx(0);
        setSelectionReason(rec.recommendations[0].selection_reason);
        resetQuestionState();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load adaptive recommendations');
    }
  };

  const handleRunSimulation = async (withComparison = false) => {
    if (!simConceptId) return;
    setSimLoading(true);
    setError(null);
    try {
      const baseReq = {
        concept_id: simConceptId,
        user_id: isEducator && simUserId ? simUserId : undefined,
        daily_practice_minutes: simMinutes,
        days_horizon: simDays,
        assumed_accuracy: simAccuracy,
        revise_after_days: 2,
        strengthen_prerequisite_first: simPrereq,
      };
      if (withComparison) {
        const [resA, resB] = await Promise.all([
          api.simulateWhatIf(baseReq),
          api.simulateWhatIf({
            ...baseReq,
            daily_practice_minutes: Math.min(60, simMinutes + 15),
            strengthen_prerequisite_first: true,
          }),
        ]);
        setSimResult(resA);
        setSimComparison(resB);
      } else {
        const res = await api.simulateWhatIf(baseReq);
        setSimResult(res);
        setSimComparison(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Simulation failed');
    } finally {
      setSimLoading(false);
    }
  };

  if (loading) return <LoadingState label={isEducator ? 'Loading Educator Intervention Studio...' : 'Loading NEUROTRACE Learn environment...'} />;

  if (isEducator && educatorIntel) {
    return (
      <div className="space-y-6">
        {error && <ErrorBanner message={error} />}

        <Panel
          title="Educator Learning Intervention Studio — Teaching Priorities"
          subtitle="Concepts ranked for group instruction based on cohort error rates, BKT mastery gaps, and estimated retention."
          action={<Badge tone="violet">Educator Intervention View</Badge>}
        >
          {educatorIntel.cohort_interventions.length === 0 ? (
            <EmptyState
              title="No cohort intervention priorities yet"
              description="Teaching priorities appear once learners complete practice attempts."
            />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {educatorIntel.cohort_interventions.map((item: any) => (
                <div key={item.concept_id} className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="text-sm font-semibold text-slate-100">{item.concept_name}</h4>
                    <Badge tone={item.priority_score >= 50 ? 'rose' : item.priority_score >= 30 ? 'amber' : 'blue'}>
                      Priority {item.priority_score}
                    </Badge>
                  </div>
                  <p className="mt-2 leading-relaxed text-slate-300">{item.reason}</p>
                  <p className="mt-2 text-[11px] text-blue-300">{item.suggested_action}</p>
                  <p className="mt-1 text-[11px] text-slate-500">
                    Sample: {item.sample_learners} learner(s) · {item.total_attempts} attempt(s)
                  </p>
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel
          title="Targeted Learner What-If Intervention Simulator"
          subtitle="Simulate hypothetical practice interventions for a selected learner without modifying real attempts or mastery."
          action={<Badge tone="amber">Hypothetical Projection Only</Badge>}
        >
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block text-slate-400">Target Learner</label>
                <select
                  value={simUserId ?? ''}
                  onChange={(e) => setSimUserId(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                >
                  {educatorIntel.learner_summaries.map((l: any) => (
                    <option key={l.user_id} value={l.user_id}>
                      {l.full_name} ({l.attempts_count} attempts)
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-slate-400">Concept</label>
                <select
                  value={simConceptId ?? ''}
                  onChange={(e) => setSimConceptId(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                >
                  {concepts.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-slate-400">Daily Practice: {simMinutes} min/day</label>
                <input
                  type="range"
                  min={0}
                  max={60}
                  step={5}
                  value={simMinutes}
                  onChange={(e) => setSimMinutes(Number(e.target.value))}
                  className="w-full"
                />
              </div>
              <div>
                <label className="mb-1 block text-slate-400">Assumed Accuracy: {Math.round(simAccuracy * 100)}%</label>
                <input
                  type="range"
                  min={0.3}
                  max={0.95}
                  step={0.05}
                  value={simAccuracy}
                  onChange={(e) => setSimAccuracy(Number(e.target.value))}
                  className="w-full"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={simLoading || !simConceptId || !simUserId}
                  onClick={() => handleRunSimulation(false)}
                  className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-violet-600 px-3 py-2 font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
                >
                  <Sliders className="h-3.5 w-3.5" />
                  {simLoading ? 'Simulating...' : 'Simulate'}
                </button>
                <button
                  type="button"
                  disabled={simLoading || !simConceptId || !simUserId}
                  onClick={() => handleRunSimulation(true)}
                  className="inline-flex items-center justify-center rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 font-semibold text-emerald-200 hover:bg-emerald-500/20 disabled:opacity-50"
                >
                  Compare +15m
                </button>
              </div>
            </div>

            <div className="lg:col-span-2">
              {!simResult ? (
                <EmptyState
                  title="Select a learner and concept to simulate"
                  description="Projections use the learner's real BKT & retention state as a starting point without writing any records."
                />
              ) : simResult.status === 'insufficient_data' ? (
                <EmptyState title="Insufficient learner baseline" description={simResult.notes} />
              ) : (
                <div className="space-y-3 text-xs">
                  <p className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-3 text-[11px] text-amber-200">
                    {simResult.limitations}
                  </p>
                  <WhatIfTrajectoryChart
                    primary={simResult.trajectory}
                    comparison={simComparison?.trajectory}
                  />
                </div>
              )}
            </div>
          </div>
        </Panel>

        {/* Phase 6: Educator Challenge Generator & Review */}
        <Panel
          title="Intelligent Challenge Generator & Educator Review"
          subtitle="Curriculum-grounded diagnostic, explanation, and transfer challenges with validation status."
          action={
            <button
              type="button"
              disabled={genLoading || !simConceptId}
              onClick={async () => {
                if (!simConceptId) return;
                setGenLoading(true);
                try {
                  const created = await api.generateChallenge({
                    concept_id: simConceptId,
                    challenge_type: 'misconception_diagnostic',
                  });
                  setGeneratedChallenges((prev) => [created, ...prev]);
                } finally {
                  setGenLoading(false);
                }
              }}
              className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {genLoading ? 'Generating...' : 'Generate Diagnostic Challenge'}
            </button>
          }
        >
          {generatedChallenges.length === 0 ? (
            <EmptyState
              title="No generated challenges yet"
              description="Click Generate Diagnostic Challenge to create a curriculum-grounded item for educator review."
            />
          ) : (
            <div className="space-y-2.5 text-xs">
              {generatedChallenges.slice(0, 5).map((ch) => (
                <div key={ch.id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">{ch.challenge_type}</span>
                    <div className="flex items-center gap-2">
                      <Badge tone={ch.validation_status === 'approved' ? 'emerald' : 'amber'}>
                        {ch.validation_status}
                      </Badge>
                      {ch.validation_status !== 'approved' && (
                        <button
                          type="button"
                          onClick={async () => {
                            const upd = await api.reviewChallenge(ch.id, 'approved');
                            setGeneratedChallenges((prev) =>
                              prev.map((x) => (x.id === ch.id ? { ...x, validation_status: upd.validation_status } : x))
                            );
                          }}
                          className="rounded border border-emerald-500/40 px-2 py-0.5 text-[11px] text-emerald-200 hover:bg-emerald-500/10"
                        >
                          Approve
                        </button>
                      )}
                    </div>
                  </div>
                  <p className="mt-1.5 text-slate-300">{ch.prompt}</p>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}

      {/* Controls Bar */}
      <Panel
        title="NEUROTRACE Learn — Interactive CS Practice"
        subtitle="Captures pre-answer confidence, response latency, hints, retries, and answer changes with full provenance."
        action={<Badge tone="blue">Provenance: neurotrace_learn</Badge>}
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={practiceMode}
              onChange={(e) => handleApplyAdaptiveMode(e.target.value)}
              className="rounded-lg border border-violet-500/40 bg-[#060b18] px-3 py-2 text-xs text-violet-200 focus:border-violet-400 focus:outline-none"
            >
              <option value="mixed_practice">Mode: Mixed Practice</option>
              <option value="weak_concept_reinforcement">Mode: Weak Concept Reinforcement</option>
              <option value="prerequisite_strengthening">Mode: Prerequisite Strengthening</option>
              <option value="revision_practice">Mode: Revision Practice</option>
              <option value="challenge_practice">Mode: Challenge Practice</option>
            </select>

            <select
              value={selectedSlug}
              onChange={(e) => handleFilterConcept(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="">All 7 CS Concept Areas ({questions.length} questions)</option>
              {concepts.map((c) => (
                <option key={c.id} value={c.slug}>
                  {c.name} ({c.question_count})
                </option>
              ))}
            </select>

            {!session ? (
              <button
                type="button"
                onClick={handleStartSession}
                className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-2 text-xs font-semibold text-white shadow-md shadow-blue-600/20 hover:from-blue-500 hover:to-violet-500"
              >
                <Play className="h-3.5 w-3.5" />
                Start Practice Session
              </button>
            ) : (
              <div className="flex items-center gap-3">
                <Badge tone="emerald">
                  Active Session #{session.id} · {session.attempt_count} attempt(s)
                </Badge>
                <button
                  type="button"
                  onClick={handleEndSession}
                  className="rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
                >
                  End Session
                </button>
              </div>
            )}
          </div>

          {currentQuestion && (
            <span className="text-xs text-slate-400">
              Question {currentIdx + 1} of {questions.length}
            </span>
          )}
        </div>
      </Panel>

      {/* Active Question Workspace */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          {!session ? (
            <EmptyState
              title="Start a practice session to begin"
              description="Click 'Start Practice Session' above to record your confidence ratings, response times, hints, and attempts in SQLite."
              action={
                <button
                  type="button"
                  onClick={handleStartSession}
                  className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
                >
                  <Play className="h-3.5 w-3.5" />
                  Start Practice Session
                </button>
              }
            />
          ) : !currentQuestion ? (
            <EmptyState
              title="No questions in this filter"
              description="Select another concept area to continue practicing."
            />
          ) : (
            <Panel
              title={currentQuestion.concept_name}
              subtitle={`Difficulty: ${currentQuestion.difficulty.toUpperCase()} · Source: ${currentQuestion.source_provenance}`}
              action={
                <div className="flex items-center gap-2">
                  {bktByConcept[currentQuestion.concept_id] && (
                    <Badge tone="violet">
                      BKT P(L): {Math.round(bktByConcept[currentQuestion.concept_id].p_mastery * 100)}%
                    </Badge>
                  )}
                  {retryCount > 0 && <Badge tone="amber">Retry #{retryCount}</Badge>}
                  <Badge tone="slate">Q#{currentQuestion.id}</Badge>
                </div>
              }
            >
              {/* Prompt */}
              {selectionReason && (
                <p className="mb-3 rounded-lg border border-blue-500/20 bg-blue-500/5 px-3 py-2 text-[11px] text-blue-200">
                  Selection reason ({practiceMode.replace(/_/g, ' ')}): {selectionReason}
                </p>
              )}
              <p className="text-sm leading-relaxed text-slate-100">{currentQuestion.prompt}</p>

              {/* Step 2: Pre-answer confidence */}
              <div className="mt-5 rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-200">
                    1. Rate your confidence before answering
                  </span>
                  {confidenceLocked && <Badge tone="emerald">Recorded: {confidence}/5</Badge>}
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
                  {CONFIDENCE_LABELS.map((item) => (
                    <button
                      key={item.value}
                      type="button"
                      disabled={confidenceLocked || Boolean(attemptResult)}
                      onClick={() => handleRecordConfidence(item.value)}
                      className={`rounded-lg border px-2.5 py-2 text-xs font-medium transition ${
                        confidence === item.value
                          ? 'border-blue-500 bg-blue-500/20 text-blue-200'
                          : 'border-slate-800 bg-[#0a1022] text-slate-300 hover:border-slate-700 disabled:opacity-50'
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Step 3: Options */}
              <div className="mt-5 space-y-2.5">
                <span className="block text-xs font-semibold text-slate-200">
                  2. Select your answer {previousOption && answerChanged && '(answer changed)'}
                </span>
                {currentQuestion.options.map((opt) => {
                  const isSelected = selectedOption === opt.id;
                  const isCorrectOpt = attemptResult?.correct_answer === opt.id;
                  const isWrongSelected = attemptResult && isSelected && !attemptResult.is_correct;

                  let borderStyle = 'border-slate-800 bg-[#070c1b] hover:border-slate-700';
                  if (attemptResult) {
                    if (isCorrectOpt) borderStyle = 'border-emerald-500/60 bg-emerald-500/10';
                    else if (isWrongSelected) borderStyle = 'border-rose-500/60 bg-rose-500/10';
                  } else if (isSelected) {
                    borderStyle = 'border-blue-500 bg-blue-500/15';
                  }

                  return (
                    <button
                      key={opt.id}
                      type="button"
                      disabled={!confidenceLocked || Boolean(attemptResult)}
                      onClick={() => handleSelectOption(opt.id)}
                      className={`flex w-full items-start gap-3 rounded-xl border p-3.5 text-left text-xs transition disabled:cursor-not-allowed ${borderStyle}`}
                    >
                      <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border border-slate-700 bg-[#0a1022] font-semibold text-slate-200">
                        {opt.id}
                      </span>
                      <span className="leading-relaxed text-slate-200">{opt.text}</span>
                    </button>
                  );
                })}
                {!confidenceLocked && (
                  <p className="text-[11px] text-amber-400">
                    Please record your pre-answer confidence rating above to unlock answer options.
                  </p>
                )}
              </div>

              {/* Hint box */}
              {hintText && (
                <div className="mt-4 rounded-lg border border-violet-500/30 bg-violet-500/10 p-3.5 text-xs text-violet-100">
                  <div className="flex items-center gap-1.5 font-semibold text-violet-300">
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>Hint</span>
                  </div>
                  <p className="mt-1 leading-relaxed">{hintText}</p>
                </div>
              )}

              {/* Action Buttons */}
              {!attemptResult ? (
                <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
                  <button
                    type="button"
                    onClick={handleRequestHint}
                    disabled={!currentQuestion.has_hint}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/70 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
                  >
                    <HelpCircle className="h-3.5 w-3.5 text-violet-400" />
                    Request Hint ({hintCount})
                  </button>

                  <button
                    type="button"
                    disabled={!confidenceLocked || !selectedOption || submitting}
                    onClick={handleSubmitAnswer}
                    className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-40"
                  >
                    {submitting ? 'Submitting...' : 'Submit Answer'}
                  </button>
                </div>
              ) : (
                /* Step 7: Feedback & Explanation */
                <div className="mt-5 space-y-4">
                  {attemptResult.is_correct ? (
                    <SuccessBanner
                      message={`Correct! Recorded in ${(attemptResult.response_duration_ms / 1000).toFixed(
                        2
                      )}s (Attempt #${attemptResult.attempt_number}).`}
                    />
                  ) : (
                    <div className="flex items-start gap-2.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
                      <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                      <span>
                        Incorrect (submitted {attemptResult.submitted_answer}, correct answer is{' '}
                        <strong>{attemptResult.correct_answer}</strong>). Recorded in{' '}
                        {(attemptResult.response_duration_ms / 1000).toFixed(2)}s.
                      </span>
                    </div>
                  )}

                  <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
                    <p className="font-semibold text-slate-200">Explanation</p>
                    <p className="mt-1.5 leading-relaxed text-slate-300">{attemptResult.explanation}</p>
                  </div>

                  {/* Phase 6: Written Reasoning Evidence Capture */}
                  <div className="rounded-xl border border-violet-500/20 bg-violet-500/5 p-3.5 text-xs">
                    <p className="font-semibold text-violet-200">
                      Optional: Record Your Written Reasoning (Cognitive Evidence)
                    </p>
                    <textarea
                      rows={2}
                      value={writtenExplanation}
                      onChange={(e) => {
                        setWrittenExplanation(e.target.value);
                        setEvidenceSaved(false);
                      }}
                      placeholder="Explain why you chose this answer or what tripped you up..."
                      className="mt-2 w-full rounded-lg border border-slate-800 bg-[#060b18] p-2 text-xs text-slate-100 placeholder-slate-500"
                    />
                    <div className="mt-2 flex items-center justify-between">
                      {evidenceSaved ? (
                        <span className="text-[11px] text-emerald-300">Cognitive evidence saved & misconception state updated.</span>
                      ) : (
                        <span className="text-[11px] text-slate-400">Stored with provenance neurotrace_x</span>
                      )}
                      <button
                        type="button"
                        disabled={!writtenExplanation.trim()}
                        onClick={async () => {
                          await api.submitCognitiveEvidence({
                            concept_id: currentQuestion.concept_id,
                            session_id: session?.id,
                            question_id: currentQuestion.id,
                            evidence_type: 'written_explanation',
                            explanation_text: writtenExplanation,
                            is_correct: attemptResult.is_correct,
                          });
                          setEvidenceSaved(true);
                        }}
                        className="rounded-lg bg-violet-600 px-3 py-1 text-[11px] font-semibold text-white hover:bg-violet-500 disabled:opacity-40"
                      >
                        Save Reasoning
                      </button>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <button
                      type="button"
                      onClick={handleRetryQuestion}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-4 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Retry Question
                    </button>

                    <button
                      type="button"
                      onClick={handleNextQuestion}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-blue-600 to-violet-600 px-5 py-2 text-xs font-semibold text-white hover:from-blue-500 hover:to-violet-500"
                    >
                      Next Question
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              )}
            </Panel>
          )}
        </div>

        {/* Session & Attempt History Sidebar */}
        <div className="space-y-6">
          <Panel title="Session History" subtitle="Your persisted practice sessions">
            {sessions.length === 0 ? (
              <p className="text-xs text-slate-400">No sessions recorded yet.</p>
            ) : (
              <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                {sessions.slice(0, 8).map((s) => (
                  <div
                    key={s.id}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#070c1b] px-3 py-2 text-xs"
                  >
                    <div>
                      <p className="font-medium text-slate-200">Session #{s.id}</p>
                      <p className="text-[11px] text-slate-500">
                        {s.correct_count}/{s.attempt_count} correct · {s.status}
                      </p>
                    </div>
                    <Badge tone={s.status === 'active' ? 'emerald' : 'slate'}>{s.status}</Badge>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          <Panel title="Recent Attempt Log" subtitle="Strictly learner-created (neurotrace_learn)">
            {history.length === 0 ? (
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <History className="h-4 w-4 text-slate-500" />
                <span>No attempts submitted yet.</span>
              </div>
            ) : (
              <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                {history.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-lg border border-slate-800 bg-[#070c1b] p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-slate-200">{item.concept_name}</span>
                      {item.is_correct ? (
                        <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                      ) : (
                        <XCircle className="h-4 w-4 text-rose-400" />
                      )}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {(item.response_duration_ms / 1000).toFixed(1)}s
                      </span>
                      <span>· Conf: {item.confidence_before ?? 'N/A'}/5</span>
                      <span>· Hints: {item.hint_used_count}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      </div>

      {/* What-If Learning Simulator */}
      <Panel
        title="What-If Learning Simulator (Hypothetical Projections)"
        subtitle="Explore projected BKT mastery & retention trajectories starting from your actual learner state. Projections are never stored as observed activity."
        action={<Badge tone="amber">Simulation Only · Not Observed Data</Badge>}
      >
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3 text-xs">
            <div>
              <label className="mb-1 block text-slate-400">Concept</label>
              <select
                value={simConceptId ?? ''}
                onChange={(e) => setSimConceptId(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
              >
                {concepts.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-slate-400">Daily Practice: {simMinutes} min/day</label>
              <input
                type="range"
                min={0}
                max={60}
                step={5}
                value={simMinutes}
                onChange={(e) => setSimMinutes(Number(e.target.value))}
                className="w-full"
              />
            </div>
            <div>
              <label className="mb-1 block text-slate-400">Horizon: {simDays} days</label>
              <input
                type="range"
                min={1}
                max={14}
                value={simDays}
                onChange={(e) => setSimDays(Number(e.target.value))}
                className="w-full"
              />
            </div>
            <div>
              <label className="mb-1 block text-slate-400">
                Assumed Accuracy: {Math.round(simAccuracy * 100)}%
              </label>
              <input
                type="range"
                min={0.3}
                max={0.95}
                step={0.05}
                value={simAccuracy}
                onChange={(e) => setSimAccuracy(Number(e.target.value))}
                className="w-full"
              />
            </div>
            <label className="flex items-center gap-2 text-slate-300">
              <input
                type="checkbox"
                checked={simPrereq}
                onChange={(e) => setSimPrereq(e.target.checked)}
              />
              <span>Strengthen prerequisite first (+8% assumed accuracy)</span>
            </label>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={simLoading || !simConceptId}
                onClick={() => handleRunSimulation(false)}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-violet-600 px-3 py-2 font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
              >
                <Sliders className="h-3.5 w-3.5" />
                {simLoading ? 'Simulating...' : 'Run Projection'}
              </button>
              <button
                type="button"
                disabled={simLoading || !simConceptId}
                onClick={() => handleRunSimulation(true)}
                className="inline-flex items-center justify-center rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 font-semibold text-emerald-200 hover:bg-emerald-500/20 disabled:opacity-50"
              >
                Compare +15m
              </button>
            </div>
          </div>

          <div className="lg:col-span-2">
            {!simResult ? (
              <EmptyState
                title="Configure a hypothetical scenario"
                description="Select a concept and daily practice assumptions, then click Run Projection or Compare +15m."
              />
            ) : simResult.status === 'insufficient_data' ? (
              <EmptyState title="Insufficient baseline data" description={simResult.notes} />
            ) : (
              <div className="space-y-3 text-xs">
                <p className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-3 text-[11px] text-amber-200">
                  {simResult.limitations}
                </p>
                <WhatIfTrajectoryChart
                  primary={simResult.trajectory}
                  comparison={simComparison?.trajectory}
                />
              </div>
            )}
          </div>
        </div>
      </Panel>

      {/* Part D5: Independent Knowledge Transfer Challenges */}
      {!isEducator && transferChallenges.length > 0 && (
        <Panel
          title="Independent Knowledge Transfer Challenge (Near vs Far Transfer)"
          subtitle="Apply concepts in unfamiliar contexts; tracked separately from familiar MCQ accuracy."
        >
          {(() => {
            const activeCh = transferChallenges.find((c) => c.slug === transferSlug) || transferChallenges[0];
            return (
              <div className="space-y-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <select
                    value={activeCh.slug}
                    onChange={(e) => {
                      setTransferSlug(e.target.value);
                      setTransferResult(null);
                    }}
                    className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                  >
                    {transferChallenges.map((ch) => (
                      <option key={ch.slug} value={ch.slug}>
                        [{ch.transfer_type}] {ch.title}
                      </option>
                    ))}
                  </select>
                  <Badge tone={activeCh.transfer_type === 'far_transfer' ? 'violet' : 'blue'}>
                    {activeCh.transfer_type.replace('_', ' ')}
                  </Badge>
                </div>
                <p className="rounded-lg border border-slate-800 bg-[#070c1b] p-3 text-slate-200">{activeCh.prompt}</p>
                <div className="grid gap-2 sm:grid-cols-2">
                  {(activeCh.options || []).map((opt: any) => (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setTransferOption(opt.id)}
                      className={`rounded-lg border p-2.5 text-left transition ${
                        transferOption === opt.id
                          ? 'border-blue-500 bg-blue-500/15 text-blue-100'
                          : 'border-slate-800 bg-[#070c1b] text-slate-300'
                      }`}
                    >
                      <strong>{opt.id}.</strong> {opt.text}
                    </button>
                  ))}
                </div>
                <input
                  type="text"
                  placeholder="Briefly justify why this principle transfers to the new context..."
                  value={transferExplanation}
                  onChange={(e) => setTransferExplanation(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                />
                <button
                  type="button"
                  onClick={async () => {
                    const res = await api.submitTransferChallenge({
                      challenge_slug: activeCh.slug,
                      chosen_option: transferOption,
                      explanation_text: transferExplanation,
                    });
                    setTransferResult(res);
                  }}
                  className="rounded-lg bg-violet-600 px-4 py-2 font-semibold text-white hover:bg-violet-500"
                >
                  Submit Transfer Evidence
                </button>
                {transferResult && (
                  <div className="rounded-lg border border-slate-700 bg-[#070c1b] p-3">
                    <Badge tone={transferResult.is_correct ? 'emerald' : 'rose'}>
                      {transferResult.is_correct ? 'Transfer Verified' : 'Needs Review'} ({transferResult.transfer_type})
                    </Badge>
                    <p className="mt-1.5 text-slate-300">{transferResult.explanation}</p>
                  </div>
                )}
              </div>
            );
          })()}
        </Panel>
      )}
    </div>
  );
}
