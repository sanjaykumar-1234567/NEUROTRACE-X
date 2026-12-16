import { useEffect, useState } from 'react';
import { Database, Download, Play, ShieldAlert, Users } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import type { BenchmarkEvent, DatasetStatusResponse, User } from '../types/api';
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel, SuccessBanner } from '../components/ui/Card';
import { ConfusionMatrixCard, RocCurveChart } from '../components/ui/Charts';

export function ResearchEducatorLab({
  currentUser,
  mode = 'all',
}: {
  currentUser: User;
  mode?: 'research' | 'educator' | 'all';
}) {
  const showResearch = mode !== 'educator';
  const showEducator = mode !== 'research';
  const [statusData, setStatusData] = useState<DatasetStatusResponse | null>(null);
  const [comparison, setComparison] = useState<any | null>(null);
  const [audit, setAudit] = useState<any | null>(null);
  const [interventionsSummary, setInterventionsSummary] = useState<any | null>(null);
  const [benchmarkData, setBenchmarkData] = useState<any | null>(null);
  const [runningBenchmark, setRunningBenchmark] = useState(false);
  const [projectsList, setProjectsList] = useState<any[]>([]);
  const [reviewFeedback, setReviewFeedback] = useState<Record<number, string>>({});
  const [reviewScore, setReviewScore] = useState<Record<number, number>>({});
  const [educatorIntel, setEducatorIntel] = useState<any | null>(null);
  const [educatorCohort, setEducatorCohort] = useState<'real' | 'synthetic' | 'all'>('real');
  const [synSummary, setSynSummary] = useState<any | null>(null);
  const [synBusy, setSynBusy] = useState(false);
  const [drillUserId, setDrillUserId] = useState<number | null>(null);
  const [drillBkt, setDrillBkt] = useState<any | null>(null);
  const [drillRetention, setDrillRetention] = useState<any | null>(null);
  const [events, setEvents] = useState<BenchmarkEvent[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [ingesting, setIngesting] = useState(false);
  const [runningDkt, setRunningDkt] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isEducator = currentUser.role === 'educator';

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [ds, cmp, aud, intv, bench] = await Promise.all([
        api.datasetStatus(),
        api.modelComparison(),
        api.mlAudit(),
        api.listInterventions(),
        api.benchmarkReport(),
      ]);
      setStatusData(ds);
      setComparison(cmp);
      setAudit(aud);
      setInterventionsSummary(intv?.summary || null);
      setBenchmarkData(bench);
      if (isEducator) {
        const [ev, usr, intel, projs, syn] = await Promise.all([
          api.listBenchmarkEvents(25),
          api.listUsers(),
          api.educatorIntelligence(educatorCohort),
          api.listProjects(),
          api.syntheticCohortSummary(),
        ]);
        setEvents(ev);
        setUsers(usr);
        setEducatorIntel(intel);
        setProjectsList(projs);
        setSynSummary(syn);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dataset status');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [isEducator, educatorCohort]);

  const handleIngestEdnet = async () => {
    setIngesting(true);
    setError(null);
    setMessage(null);
    try {
      const run = await api.triggerIngest({ dataset_name: 'ednet_kt1', max_records: 500 });
      setMessage(
        `Ingestion run #${run.id} (${run.status}): processed ${run.records_processed}, inserted ${run.records_inserted}. ${
          run.notes || ''
        }`
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ingestion failed');
    } finally {
      setIngesting(false);
    }
  };

  const handleRunDkt = async () => {
    setRunningDkt(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.runDkt(10);
      setMessage(`DKT experiment (${res.status}): ${res.notes || 'Completed.'}`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'DKT run failed');
    } finally {
      setRunningDkt(false);
    }
  };

  const handleDrillDown = async (uid: number) => {
    setDrillUserId(uid);
    setError(null);
    try {
      const [b, r] = await Promise.all([api.bktMastery(uid), api.retentionProfile(uid)]);
      setDrillBkt(b);
      setDrillRetention(r);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load learner drill-down');
    }
  };

  if (loading) return <LoadingState label="Loading dataset provenance & research lab..." />;
  if (!statusData) return error ? <ErrorBanner message={error} /> : null;

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}
      {message && <SuccessBanner message={message} />}

      {/* Educator Intelligence Dashboard (Educator-only) */}
      {showEducator && isEducator && educatorIntel && (
        <Panel
          title="Educator Intelligence Dashboard"
          subtitle={educatorIntel.privacy_notice}
          action={
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Educator Cohort Filter"
                value={educatorCohort}
                onChange={(e) => setEducatorCohort(e.target.value as 'real' | 'synthetic' | 'all')}
                className="rounded-lg border border-slate-700 bg-[#060b18] px-2.5 py-1.5 text-xs text-slate-200"
              >
                <option value="real">Real Learners Only</option>
                <option value="synthetic">Synthetic Research Cohort ({synSummary?.personas_count ?? 0})</option>
                <option value="all">Combined (Real + Synthetic)</option>
              </select>
              <button
                type="button"
                disabled={synBusy}
                onClick={async () => {
                  setSynBusy(true);
                  try {
                    await api.seedSyntheticCohort();
                    setMessage('Synthetic Research Cohort seeded (20 personas).');
                    await loadData();
                  } finally {
                    setSynBusy(false);
                  }
                }}
                className="rounded-lg border border-violet-500/40 bg-violet-500/10 px-2.5 py-1.5 text-xs font-medium text-violet-200 hover:bg-violet-500/20 disabled:opacity-50"
              >
                Seed Synthetic
              </button>
              <button
                type="button"
                disabled={synBusy}
                onClick={async () => {
                  setSynBusy(true);
                  try {
                    await api.resetSyntheticCohort();
                    setMessage('Synthetic Research Cohort reset; real learners untouched.');
                    await loadData();
                  } finally {
                    setSynBusy(false);
                  }
                }}
                className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-2.5 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-500/20 disabled:opacity-50"
              >
                Reset Synthetic
              </button>
              <button
                type="button"
                onClick={() => api.downloadReport('educator', 'csv')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <Download className="h-3.5 w-3.5" />
                Export Cohort CSV
              </button>
              <button
                type="button"
                onClick={() => api.downloadReport('educator', 'json')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <Download className="h-3.5 w-3.5" />
                JSON
              </button>
            </div>
          }
        >
          <div className="grid gap-4 sm:grid-cols-4 text-xs mb-5">
            <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
              <span className="text-slate-400">Registered Learners</span>
              <p className="mt-1 text-lg font-semibold text-slate-100">
                {educatorIntel.cohort_summary.registered_learners}
              </p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
              <span className="text-slate-400">Active Learners</span>
              <p className="mt-1 text-lg font-semibold text-blue-300">
                {educatorIntel.cohort_summary.active_learners}
              </p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
              <span className="text-slate-400">Cohort Attempts</span>
              <p className="mt-1 text-lg font-semibold text-slate-100">
                {educatorIntel.cohort_summary.total_attempts}
              </p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
              <span className="text-slate-400">Cohort Accuracy</span>
              <p className="mt-1 text-lg font-semibold text-emerald-300">
                {educatorIntel.cohort_summary.cohort_empirical_accuracy !== null
                  ? `${Math.round(educatorIntel.cohort_summary.cohort_empirical_accuracy * 100)}%`
                  : 'No data'}
              </p>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Learner</th>
                  <th className="py-2 pr-4">Attempts</th>
                  <th className="py-2 pr-4">Empirical Acc</th>
                  <th className="py-2 pr-4">Mean BKT P(L)</th>
                  <th className="py-2 pr-4">Friction</th>
                  <th className="py-2 pr-4">Low Retention</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-200">
                {educatorIntel.learner_summaries.map((l: any) => (
                  <tr key={l.user_id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4 font-medium">{l.full_name}</td>
                    <td className="py-2.5 pr-4">{l.attempts_count}</td>
                    <td className="py-2.5 pr-4">
                      {l.empirical_accuracy !== null ? `${Math.round(l.empirical_accuracy * 100)}%` : 'N/A'}
                    </td>
                    <td className="py-2.5 pr-4">
                      {l.mean_bkt_mastery !== null ? `${Math.round(l.mean_bkt_mastery * 100)}%` : 'N/A'}
                    </td>
                    <td className="py-2.5 pr-4">{l.friction_score ?? 'N/A'}</td>
                    <td className="py-2.5 pr-4">{l.low_retention_concepts} concept(s)</td>
                    <td className="py-2.5">
                      <button
                        type="button"
                        onClick={() => handleDrillDown(l.user_id)}
                        className="rounded border border-blue-500/40 bg-blue-500/10 px-2.5 py-1 text-[11px] text-blue-200 hover:bg-blue-500/20"
                      >
                        {drillUserId === l.user_id ? 'Inspecting' : 'Drill-Down'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {drillBkt && (
            <div className="mt-5 rounded-xl border border-blue-500/30 bg-[#070c1b] p-4 text-xs">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-semibold text-blue-200">
                  Authorized Learner Drill-Down (User #{drillBkt.user_id})
                </h4>
                <Badge tone="blue">{drillRetention?.estimates?.length ?? 0} practiced concept(s)</Badge>
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {drillBkt.concepts.map((c: any) => (
                  <div key={c.concept_id} className="rounded-lg border border-slate-800 bg-[#0a1022] p-2.5">
                    <div className="flex justify-between font-medium text-slate-200">
                      <span>{c.name}</span>
                      <span>P(L) {Math.round(c.p_mastery * 100)}%</span>
                    </div>
                    <div className="mt-1 text-[11px] text-slate-400">
                      {c.attempts_count} attempts · Acc:{' '}
                      {c.raw_accuracy !== null ? `${Math.round(c.raw_accuracy * 100)}%` : 'N/A'} · {c.estimation_status}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Panel>
      )}

      {/* Phase 10: Benchmark ML Research & Model Reliability Center */}
      {showResearch && (
      <Panel
        title="Phase 10: Reproducible Benchmark ML Research & Artifacts"
        subtitle="Isolated EdNet KT1 benchmark experiments (separate from live NEUROTRACE CS learner records)"
        action={
          isEducator ? (
            <button
              type="button"
              disabled={runningBenchmark}
              onClick={async () => {
                setRunningBenchmark(true);
                setError(null);
                try {
                  const res = await api.runBenchmarkPipeline(800, 100000, 12);
                  setMessage(`Phase 10 benchmark pipeline completed (${res.experiment_id}).`);
                  await loadData();
                } catch (err) {
                  setError(err instanceof Error ? err.message : 'Benchmark pipeline failed');
                } finally {
                  setRunningBenchmark(false);
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {runningBenchmark ? 'Training...' : 'Run Benchmark Pipeline'}
            </button>
          ) : null
        }
      >
        {!benchmarkData || benchmarkData.status !== 'available' || !benchmarkData.report ? (
          <EmptyState
            title="No Phase 10 benchmark experiments run yet"
            description="Acquire EdNet KT1 and run backend/ml/run_pipeline.py (or click Run Benchmark Pipeline as educator) to train BKT, DKT LSTM, Logistic Regression, XGBoost, and K-Means."
          />
        ) : (
          <div className="space-y-6 text-xs">
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 text-amber-200">
              {benchmarkData.report.epistemic_note}
            </div>

            {/* Dataset & Split Provenance */}
            <div className="grid gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-3">
                <p className="text-[11px] text-slate-400">EdNet KT1 Learners</p>
                <p className="mt-1 text-lg font-semibold text-slate-100">
                  {benchmarkData.report.dataset?.learners_count ?? 0}
                </p>
                <p className="text-[10px] text-slate-500">
                  Train {benchmarkData.report.split_summary?.train_learners} / Val{' '}
                  {benchmarkData.report.split_summary?.val_learners} / Test{' '}
                  {benchmarkData.report.split_summary?.test_learners}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-3">
                <p className="text-[11px] text-slate-400">Real Interactions</p>
                <p className="mt-1 text-lg font-semibold text-slate-100">
                  {benchmarkData.report.dataset?.interactions_count?.toLocaleString() ?? 0}
                </p>
                <p className="text-[10px] text-slate-500">
                  {benchmarkData.report.dataset?.unique_questions} questions ·{' '}
                  {benchmarkData.report.dataset?.unique_primary_skills} skills
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-3">
                <p className="text-[11px] text-slate-400">DKT vs BKT ROC-AUC</p>
                <p className="mt-1 text-lg font-semibold text-indigo-300">
                  {benchmarkData.report.knowledge_tracing?.dkt?.metrics?.roc_auc ?? 'N/A'} vs{' '}
                  {benchmarkData.report.knowledge_tracing?.bkt?.metrics?.roc_auc ?? 'N/A'}
                </p>
                <p className="text-[10px] text-slate-500">Held-out learners (no leakage)</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-3">
                <p className="text-[11px] text-slate-400">XGBoost vs LogReg AUC</p>
                <p className="mt-1 text-lg font-semibold text-emerald-300">
                  {benchmarkData.report.response_prediction?.xgboost?.metrics?.roc_auc ?? 'N/A'} vs{' '}
                  {benchmarkData.report.response_prediction?.logistic_regression?.metrics?.roc_auc ?? 'N/A'}
                </p>
                <p className="text-[10px] text-slate-500">Causal response prediction</p>
              </div>
            </div>

            {/* BKT vs DKT + Loss Curve */}
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                <h4 className="mb-3 font-semibold text-slate-100">DKT Training & Validation Loss Curve</h4>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={benchmarkData.report.knowledge_tracing?.dkt?.training_history || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="epoch" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                      <Legend />
                      <Line type="monotone" dataKey="train_loss" name="Train Loss" stroke="#38bdf8" strokeWidth={2} />
                      <Line type="monotone" dataKey="val_loss" name="Val Loss" stroke="#a78bfa" strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                <h4 className="mb-3 font-semibold text-slate-100">XGBoost Causal Feature Importance</h4>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={benchmarkData.report.response_prediction?.xgboost?.feature_importance || []}
                      layout="vertical"
                      margin={{ left: 40 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                      <YAxis dataKey="feature" type="category" stroke="#94a3b8" fontSize={10} width={150} />
                      <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                      <Bar dataKey="importance" name="Importance" fill="#34d399" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* K-Means Clusters & Artifact Inventory */}
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                <div className="mb-2 flex items-center justify-between">
                  <h4 className="font-semibold text-slate-100">K-Means Behaviour Pattern Groups</h4>
                  <Badge tone="blue">
                    k={benchmarkData.report.behaviour_clustering?.selected_k} · Sil={' '}
                    {benchmarkData.report.behaviour_clustering?.train_silhouette_score}
                  </Badge>
                </div>
                <div className="space-y-2">
                  {(benchmarkData.report.behaviour_clustering?.clusters || []).map((c: any) => (
                    <div key={c.cluster_id} className="rounded-lg border border-slate-800/80 bg-[#060b18] p-2.5">
                      <div className="flex justify-between font-medium text-slate-200">
                        <span>{c.label}</span>
                        <span>
                          {c.learner_count} learners ({c.share_pct}%)
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-400">{c.description}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                <h4 className="mb-2 font-semibold text-slate-100">Saved Model Artifacts</h4>
                <div className="space-y-1.5">
                  {Object.entries(benchmarkData.report.artifacts_inventory || {}).map(([key, info]: [string, any]) => (
                    <div key={key} className="flex items-center justify-between border-b border-slate-800/60 py-1">
                      <span className="text-slate-300">{key}</span>
                      <div className="flex items-center gap-2">
                        <span className="text-[11px] text-slate-500">
                          {(info.bytes / 1024).toFixed(1)} KB
                        </span>
                        <Badge tone={info.exists ? 'emerald' : 'rose'}>
                          {info.exists ? 'Verified' : 'Missing'}
                        </Badge>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </Panel>
      )}

      {/* Phase 9: Educator Project Review */}
      {showEducator && isEducator && (
        <Panel
          title="Educator Project & Mission Review"
          subtitle="Review learner-submitted interdisciplinary projects, assign rubric scores, or request revisions."
        >
          {projectsList.length === 0 ? (
            <EmptyState title="No project submissions yet" description="Learner project submissions from Studio 5 appear here for rubric grading." />
          ) : (
            <div className="space-y-3 text-xs">
              {projectsList.map((proj) => (
                <div key={proj.id} className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">
                      {proj.learner_name} · {proj.mission_slug}
                    </span>
                    <Badge tone={proj.status === 'reviewed' ? 'emerald' : proj.status === 'revision_requested' ? 'rose' : 'amber'}>
                      {proj.status}
                    </Badge>
                  </div>
                  <p className="mt-1.5 text-slate-300">Submission: {proj.final_submission || proj.proposal_text || 'Draft in progress'}</p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    Milestones: {(proj.completed_milestones || []).join(', ') || 'None'}
                  </p>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      placeholder="Educator feedback..."
                      value={reviewFeedback[proj.id] ?? proj.educator_feedback ?? ''}
                      onChange={(e) => setReviewFeedback((prev) => ({ ...prev, [proj.id]: e.target.value }))}
                      className="flex-1 rounded-lg border border-slate-700 bg-[#060b18] px-3 py-1.5 text-slate-100"
                    />
                    <input
                      type="number"
                      min={0}
                      max={1}
                      step={0.1}
                      value={reviewScore[proj.id] ?? proj.rubric_score ?? 0.8}
                      onChange={(e) => setReviewScore((prev) => ({ ...prev, [proj.id]: Number(e.target.value) }))}
                      className="w-20 rounded-lg border border-slate-700 bg-[#060b18] px-2 py-1.5 text-slate-100"
                    />
                    <button
                      type="button"
                      onClick={async () => {
                        const upd = await api.reviewProject(proj.id, {
                          educator_feedback: reviewFeedback[proj.id] || 'Reviewed.',
                          rubric_score: reviewScore[proj.id] ?? 0.8,
                          status: 'reviewed',
                        });
                        setProjectsList((prev) =>
                          prev.map((p) => (p.id === proj.id ? { ...p, ...upd } : p))
                        );
                        setMessage(`Project #${proj.id} marked as reviewed.`);
                      }}
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-500"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        const upd = await api.reviewProject(proj.id, {
                          educator_feedback: reviewFeedback[proj.id] || 'Please revise and resubmit.',
                          rubric_score: reviewScore[proj.id] ?? 0.5,
                          status: 'revision_requested',
                        });
                        setProjectsList((prev) =>
                          prev.map((p) => (p.id === proj.id ? { ...p, ...upd } : p))
                        );
                        setMessage(`Revision requested for Project #${proj.id}.`);
                      }}
                      className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 font-semibold text-amber-200 hover:bg-amber-500/20"
                    >
                      Request Revision
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>
      )}

      {/* Unified Model Reliability Center */}
      {showResearch && audit && (
        <Panel
          title="Unified Model Reliability Center (Scientific Audit)"
          subtitle={`NEUROTRACE attempts: ${audit.total_neurotrace_attempts} · EdNet benchmark events: ${audit.total_ednet_benchmark_events} · Retention validation: ${audit.retention_validation.status}`}
          action={<Badge tone="violet">11 Components Audited</Badge>}
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Component</th>
                  <th className="py-2 pr-3">Training</th>
                  <th className="py-2 pr-3">Validation</th>
                  <th className="py-2 pr-3">Output Type</th>
                  <th className="py-2 pr-3">Samples</th>
                  <th className="py-2">Limitations</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-200">
                {audit.components.map((comp: any) => {
                  const valTone =
                    comp.validation_status === 'Evaluated' || comp.validation_status === 'Validated for benchmark use'
                      ? 'emerald'
                      : comp.validation_status === 'Blocked'
                      ? 'rose'
                      : 'amber';
                  return (
                    <tr key={comp.component}>
                      <td className="py-2.5 pr-3 font-medium text-slate-100">{comp.component}</td>
                      <td className="py-2.5 pr-3 text-slate-300">{comp.training_status}</td>
                      <td className="py-2.5 pr-3">
                        <Badge tone={valTone}>{comp.validation_status}</Badge>
                      </td>
                      <td className="py-2.5 pr-3 text-[11px] text-slate-300">{comp.output_type}</td>
                      <td className="py-2.5 pr-3">{comp.sample_size}</td>
                      <td className="py-2.5 text-[11px] text-slate-400 max-w-xs">{comp.limitations}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-[11px] text-slate-400">
            Retention Delayed-Retest Audit: {audit.retention_validation.notes}
          </p>
          {interventionsSummary && (
            <p className="mt-1.5 text-[11px] text-slate-400">
              Intervention Outcome Tracking: {interventionsSummary.total_interventions} total ·{' '}
              {interventionsSummary.evaluated_count} evaluated · Mean gain:{' '}
              {interventionsSummary.mean_learning_gain ?? 'N/A'} — {interventionsSummary.note}
            </p>
          )}
        </Panel>
      )}

      {/* Model Intelligence: BKT vs DKT Comparison */}
      {comparison && (
        <Panel
          title="Model Intelligence: BKT vs LSTM DKT Comparison"
          subtitle={comparison.comparison_summary}
          action={
            isEducator ? (
              <button
                type="button"
                disabled={runningDkt}
                onClick={handleRunDkt}
                className="inline-flex items-center gap-1.5 rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                {runningDkt ? 'Running DKT...' : 'Run DKT Experiment'}
              </button>
            ) : undefined
          }
        >
          <div className="grid gap-4 md:grid-cols-2">
            {comparison.models.map((m: any) => (
              <div key={m.model_name} className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <h4 className="text-sm font-semibold text-slate-100">{m.model_name}</h4>
                  <Badge
                    tone={
                      m.status === 'evaluated' || m.status === 'trained'
                        ? 'emerald'
                        : m.status?.startsWith('blocked')
                        ? 'rose'
                        : 'amber'
                    }
                  >
                    {m.status}
                  </Badge>
                </div>
                <p className="mt-1 text-[11px] text-slate-400">
                  Dataset: {m.dataset_name} · Samples: {m.sample_size ?? 0} · Split: {m.split_strategy || 'N/A'}
                </p>

                {m.metrics ? (
                  <div className="mt-3 space-y-3">
                    <div className="grid grid-cols-2 gap-2 rounded-lg border border-slate-800/80 bg-[#0a1022] p-3 text-slate-200">
                      <div>ROC-AUC: {m.metrics.roc_auc ?? 'N/A'}</div>
                      <div>Log Loss: {m.metrics.log_loss}</div>
                      <div>Brier Score: {m.metrics.brier_score}</div>
                      <div>F1 Score: {m.metrics.f1_score ?? 'N/A'}</div>
                      <div>Precision: {Math.round(m.metrics.precision * 100)}%</div>
                      <div>Recall: {Math.round(m.metrics.recall * 100)}%</div>
                    </div>
                    {m.metrics.roc_curve && m.metrics.roc_curve.length > 0 && (
                      <RocCurveChart points={m.metrics.roc_curve} />
                    )}
                    {m.metrics.confusion_matrix && (
                      <ConfusionMatrixCard cm={m.metrics.confusion_matrix} />
                    )}
                  </div>
                ) : (
                  <p className="mt-3 rounded-lg border border-dashed border-slate-800 p-3 text-[11px] text-slate-400">
                    {m.notes || 'Evaluation metrics unavailable until sufficient data/runtime is available.'}
                  </p>
                )}
              </div>
            ))}
          </div>
        </Panel>
      )}

      <Panel
        title="Public Benchmark Dataset Pipeline & Provenance"
        subtitle="Benchmark datasets are stored in isolated tables and never mixed with real NEUROTRACE user accounts."
        action={
          <div className="flex items-center gap-2">
            <Badge tone="emerald">Isolated: {String(statusData.isolated_from_neurotrace_users)}</Badge>
            <Badge tone="blue">{statusData.total_benchmark_events} benchmark events</Badge>
          </div>
        }
      >
        <div className="grid gap-6 lg:grid-cols-2">
          {/* EdNet KT1 */}
          <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-100">Primary: EdNet KT1</h3>
              <Badge tone={statusData.datasets.ednet_kt1.contents_metadata_present ? 'emerald' : 'amber'}>
                {statusData.datasets.ednet_kt1.contents_metadata_present
                  ? 'questions.csv verified'
                  : 'Metadata missing'}
              </Badge>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Source: {statusData.datasets.ednet_kt1.official_source} · Subset files in raw dir:{' '}
              {statusData.datasets.ednet_kt1.raw_subset_files_detected}
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-emerald-400">
                  Verified Fields
                </p>
                <ul className="mt-1.5 space-y-1 text-[11px] text-slate-300">
                  {statusData.datasets.ednet_kt1.verified_fields.map((f) => (
                    <li key={f}>• {f}</li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-400">
                  Missing (Kept NULL)
                </p>
                <ul className="mt-1.5 space-y-1 text-[11px] text-slate-400">
                  {statusData.datasets.ednet_kt1.missing_fields.map((f) => (
                    <li key={f}>• {f}</li>
                  ))}
                </ul>
              </div>
            </div>

            {isEducator && (
              <div className="mt-4 border-t border-slate-800 pt-3">
                <button
                  type="button"
                  disabled={ingesting}
                  onClick={handleIngestEdnet}
                  className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  {ingesting ? 'Streaming Subset...' : 'Run EdNet KT1 Subset Ingestion'}
                </button>
              </div>
            )}
          </div>

          {/* OULAD */}
          <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-100">Secondary: OULAD</h3>
              <Badge tone="slate">{statusData.datasets.oulad.status}</Badge>
            </div>
            <p className="mt-1 text-xs text-slate-400">Source: {statusData.datasets.oulad.official_source}</p>
            <p className="mt-3 text-xs leading-relaxed text-slate-300">{statusData.datasets.oulad.notes}</p>
          </div>
        </div>
      </Panel>

      {!isEducator ? (
        <Panel title="Educator & Researcher Access" subtitle="Role-based access control">
          <div className="flex items-start gap-3 text-xs text-slate-300">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <p>
              You are signed in as a <strong>learner</strong>. Cohort user lists and raw benchmark event inspection are
              restricted to <strong>educator</strong> accounts to protect learner privacy.
            </p>
          </div>
        </Panel>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Panel
            title="Registered NEUROTRACE Accounts"
            subtitle="Educator-only user directory"
            action={<Users className="h-4 w-4 text-slate-400" />}
          >
            <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
              {users.map((u) => (
                <div
                  key={u.id}
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#070c1b] px-3 py-2 text-xs"
                >
                  <div>
                    <p className="font-medium text-slate-200">{u.full_name}</p>
                    <p className="text-[11px] text-slate-500">{u.email}</p>
                  </div>
                  <Badge tone={u.role === 'educator' ? 'violet' : 'blue'}>{u.role}</Badge>
                </div>
              ))}
            </div>
          </Panel>

          <Panel
            title="Ingested Benchmark Events (Common Schema)"
            subtitle="Showing up to 25 temporally ordered events"
            action={<Database className="h-4 w-4 text-slate-400" />}
          >
            {events.length === 0 ? (
              <EmptyState
                title="No benchmark events ingested yet"
                description="Place EdNet KT1 {user_id}.csv files in data/raw/ednet_kt1/ and run ingestion above."
              />
            ) : (
              <div className="max-h-64 overflow-x-auto">
                <table className="w-full text-left text-[11px]">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Ext User</th>
                      <th className="py-2 pr-3">Question</th>
                      <th className="py-2 pr-3">Correct</th>
                      <th className="py-2 pr-3">Conf</th>
                      <th className="py-2">Provenance</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 text-slate-300">
                    {events.map((ev) => (
                      <tr key={ev.id}>
                        <td className="py-2 pr-3">{ev.external_user_id}</td>
                        <td className="py-2 pr-3">{ev.external_question_id}</td>
                        <td className="py-2 pr-3">
                          {ev.correctness === null ? 'NULL' : ev.correctness ? 'True' : 'False'}
                        </td>
                        <td className="py-2 pr-3">{ev.confidence_rating ?? 'NULL'}</td>
                        <td className="py-2">{ev.source_provenance}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
}
