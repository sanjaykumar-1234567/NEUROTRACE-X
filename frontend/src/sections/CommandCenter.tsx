import { useEffect, useState } from 'react';
import { Activity, AlertTriangle, Camera, CheckCircle2, Clock, Compass, Database, Download, ShieldCheck, Users } from 'lucide-react';
import { api } from '../services/api';
import type { CommandCenterAnalytics, User } from '../types/api';
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel, StatCard, SuccessBanner } from '../components/ui/Card';
import {
  BktProgressionChart,
  ConceptComparisonBarChart,
  HorizontalBarChart,
  KnowledgeStateRadarChart,
} from '../components/ui/Charts';

export function CommandCenter({
  currentUser,
  cohortMode = 'real',
  syntheticUserId,
  onNavigateToLearn,
  onNavigateToSection,
}: {
  currentUser: User;
  cohortMode?: 'real' | 'synthetic';
  syntheticUserId?: number;
  onNavigateToLearn: () => void;
  onNavigateToSection: (section: string) => void;
}) {
  const isEducator = currentUser.role === 'educator';
  const [data, setData] = useState<CommandCenterAnalytics | null>(null);
  const [educatorIntel, setEducatorIntel] = useState<any | null>(null);
  const [twin, setTwin] = useState<any | null>(null);
  const [twinV3, setTwinV3] = useState<any | null>(null);
  const [bktHistory, setBktHistory] = useState<any[]>([]);
  const [revisionPlan, setRevisionPlan] = useState<any | null>(null);
  const [snapshots, setSnapshots] = useState<any[]>([]);
  const [savingSnap, setSavingSnap] = useState(false);
  const [snapMsg, setSnapMsg] = useState<string | null>(null);
  const [orchResult, setOrchResult] = useState<any | null>(null);
  const [orchRunning, setOrchRunning] = useState(false);
  const [agentLogs, setAgentLogs] = useState<any[]>([]);
  const [stabilityData, setStabilityData] = useState<any | null>(null);
  const [synOverview, setSynOverview] = useState<any | null>(null);
  const [synAggregate, setSynAggregate] = useState<any | null>(null);
  const [sigDemo, setSigDemo] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    if (cohortMode === 'synthetic' && !syntheticUserId) {
      Promise.all([api.syntheticCohortAggregate(), api.signatureDemo()])
        .then(([agg, sig]) => {
          if (active) {
            setSynAggregate(agg);
            setSigDemo(sig);
          }
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load synthetic cohort');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else if (cohortMode === 'synthetic' && syntheticUserId) {
      Promise.all([
        api.syntheticPersonaOverview(syntheticUserId),
        api.conceptStability(syntheticUserId),
      ])
        .then(([syn, stab]) => {
          if (active) {
            setSynOverview(syn);
            setStabilityData(stab);
          }
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load synthetic persona');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else if (isEducator) {
      api
        .educatorIntelligence('real')
        .then((intel) => {
          if (active) setEducatorIntel(intel);
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load educator command center');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else {
      Promise.allSettled([
        api.commandCenter(),
        api.digitalTwin(false),
        api.digitalTwinSnapshots(5),
        api.revisionPlan(),
        api.bktHistory(30),
        api.digitalTwinV3(),
        api.agentLogs(12),
        api.conceptStability(),
      ])
        .then((results) => {
          if (!active) return;
          const [ccR, dtR, snapsR, revR, histR, dt3R, logsR, stabR] = results;
          if (ccR.status === 'fulfilled') setData(ccR.value);
          else setError(ccR.reason instanceof Error ? ccR.reason.message : 'Failed to load command center');
          if (dtR.status === 'fulfilled') setTwin(dtR.value);
          if (snapsR.status === 'fulfilled') setSnapshots(snapsR.value);
          if (revR.status === 'fulfilled') setRevisionPlan(revR.value);
          if (histR.status === 'fulfilled') setBktHistory(histR.value);
          if (dt3R.status === 'fulfilled') setTwinV3(dt3R.value);
          if (logsR.status === 'fulfilled') setAgentLogs(logsR.value);
          if (stabR.status === 'fulfilled') setStabilityData(stabR.value);
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }
    return () => {
      active = false;
    };
  }, [isEducator, currentUser.id, cohortMode, syntheticUserId]);

  const handleSaveSnapshot = async () => {
    setSavingSnap(true);
    setSnapMsg(null);
    try {
      await api.digitalTwin(true);
      const snaps = await api.digitalTwinSnapshots(5);
      setSnapshots(snaps);
      setSnapMsg('Learning Digital Twin snapshot saved.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save snapshot');
    } finally {
      setSavingSnap(false);
    }
  };

  const handleRunOrchestrator = async () => {
    setOrchRunning(true);
    setError(null);
    try {
      const [res, logs] = await Promise.all([api.orchestrateCognitive(undefined, true), api.agentLogs(12)]);
      setOrchResult(res);
      setAgentLogs(logs);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cognitive orchestrator failed');
    } finally {
      setOrchRunning(false);
    }
  };

  if (loading) return <LoadingState label={isEducator ? 'Loading Educator Command Center...' : 'Loading Command Center & Learning Digital Twin...'} />;
  if (error) return <ErrorBanner message={error} />;

  if (cohortMode === 'synthetic' && !syntheticUserId && synAggregate) {
    return (
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Synthetic Personas"
            value={synAggregate.personas_count}
            hint="Isolated synthetic_research cohort"
            accent="violet"
            icon={<Users className="h-5 w-5" />}
          />
          <StatCard
            label="Chronological Attempts"
            value={synAggregate.attempts_count}
            hint={`${synAggregate.sessions_count} sessions`}
            accent="blue"
            icon={<Compass className="h-5 w-5" />}
          />
          <StatCard
            label="Cohort Accuracy"
            value={`${Math.round((synAggregate.overall_accuracy || 0) * 100)}%`}
            hint={`Near transfer ${Math.round((synAggregate.transfer_summary?.near_transfer_accuracy || 0) * 100)}% · Far ${Math.round((synAggregate.transfer_summary?.far_transfer_accuracy || 0) * 100)}%`}
            accent="emerald"
            icon={<CheckCircle2 className="h-5 w-5" />}
          />
          <StatCard
            label="Interventions Evaluated"
            value={synAggregate.interventions_count}
            hint={`Mean gain ${synAggregate.mean_intervention_gain ?? 'N/A'}`}
            accent="slate"
            icon={<Activity className="h-5 w-5" />}
          />
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <Panel title="Synthetic Cohort Concept Mastery (BKT)" subtitle="Mean BKT posterior across 20 personas">
            <HorizontalBarChart
              data={(synAggregate.concept_overview || []).map((c: any) => ({
                label: c.concept_name,
                value: c.mean_bkt_mastery,
                countLabel: `${c.attempts_count} attempts · ${Math.round((c.empirical_accuracy || 0) * 100)}% acc`,
              }))}
            />
          </Panel>

          <Panel title="Multi-Source Cognitive Evidence Distribution" subtitle="320+ structured evidence records across 9 types">
            <HorizontalBarChart
              data={(synAggregate.evidence_distribution || []).map((e: any) => ({
                label: e.source.replace(/_/g, ' '),
                value: Math.min(1, e.count / Math.max(1, synAggregate.personas_count * 2)),
                countLabel: `${e.count} records`,
              }))}
            />
          </Panel>
        </div>

        <Panel title="Studio Participation & Confidence Calibration" subtitle="Observed studio records and confidence vs accuracy">
          <div className="grid gap-4 sm:grid-cols-6 text-xs mb-4">
            {Object.entries(synAggregate.studio_counts || {}).map(([k, v]) => (
              <div key={k} className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                <div className="text-[10px] uppercase text-slate-500">{k.replace(/_/g, ' ')}</div>
                <div className="mt-1 text-lg font-semibold text-blue-300">{String(v)}</div>
              </div>
            ))}
          </div>
          <div className="grid gap-2 sm:grid-cols-5 text-xs">
            {(synAggregate.confidence_vs_accuracy || []).map((b: any) => (
              <div key={b.confidence} className="rounded-lg border border-slate-800 bg-[#070c1b] p-2.5">
                <div className="font-semibold text-slate-200">Conf {b.confidence}/5</div>
                <div className="text-[11px] text-slate-400">
                  Exp {b.expected_pct}% · Obs {b.observed_pct}% ({b.count})
                </div>
              </div>
            ))}
          </div>
        </Panel>

        {sigDemo && sigDemo.status === 'ready' && (
          <Panel
            title={`Signature End-to-End Cognitive Demonstration: ${sigDemo.target_concept?.name} Struggle`}
            subtitle={`${sigDemo.persona?.full_name} · ${sigDemo.provenance_disclosure}`}
            action={<Badge tone="violet">14-Step Intelligence Loop</Badge>}
          >
            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-7 text-xs">
              {(sigDemo.steps || []).map((s: any) => (
                <div key={s.step} className="rounded-xl border border-slate-800 bg-[#070c1b] p-2.5">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-semibold text-blue-300">#{s.step}</span>
                    <Badge tone="slate">{s.epistemic}</Badge>
                  </div>
                  <div className="mt-1 font-medium text-slate-100">{s.title}</div>
                  <p className="mt-1 text-[10px] text-slate-400">{s.detail}</p>
                </div>
              ))}
            </div>
          </Panel>
        )}
      </div>
    );
  }

  if (cohortMode === 'synthetic' && synOverview) {
    const bktConcepts = (synOverview.bkt?.concepts || []).filter((c: any) => c.attempts_count > 0);
    return (
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Synthetic Persona"
            value={synOverview.persona?.full_name?.replace(' [Synthetic]', '') || 'Persona'}
            hint="Isolated synthetic_research cohort"
            accent="violet"
            icon={<Users className="h-5 w-5" />}
          />
          <StatCard
            label="Active Concepts"
            value={bktConcepts.length}
            hint="Concepts with >=1 synthetic attempt"
            accent="blue"
            icon={<Compass className="h-5 w-5" />}
          />
          <StatCard
            label="Calibration Brier"
            value={synOverview.calibration?.brier_score ?? 'N/A'}
            hint={synOverview.calibration?.bias_label || 'Confidence vs correctness'}
            accent="emerald"
            icon={<CheckCircle2 className="h-5 w-5" />}
          />
          <StatCard
            label="Learning Friction"
            value={synOverview.friction?.overall_friction_score ?? 'N/A'}
            hint="Composite error, hint, retry, latency"
            accent="slate"
            icon={<Activity className="h-5 w-5" />}
          />
        </div>

        <Panel title="Synthetic Persona Concept Mastery (BKT)" subtitle="Chronological BKT updates across curriculum concepts">
          <HorizontalBarChart
            data={bktConcepts.map((c: any) => ({
              label: c.concept_name,
              value: c.p_mastery,
              countLabel: `${c.attempts_count} attempts`,
            }))}
          />
        </Panel>

        {stabilityData && (
          <Panel title="Knowledge Evolution & Concept Stability Observatory" subtitle={stabilityData.note}>
            <div className="overflow-x-auto text-xs">
              <table className="w-full text-left">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Concept</th>
                    <th className="py-2 pr-3">Initial</th>
                    <th className="py-2 pr-3">Peak</th>
                    <th className="py-2 pr-3">Latest</th>
                    <th className="py-2 pr-3">Retention</th>
                    <th className="py-2 pr-3">Transfer</th>
                    <th className="py-2">Stability</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 text-slate-300">
                  {(stabilityData.concepts || []).filter((r: any) => r.attempts_count > 0).map((r: any) => (
                    <tr key={r.concept_id}>
                      <td className="py-2 pr-3 font-medium text-slate-100">{r.concept_name}</td>
                      <td className="py-2 pr-3">{r.initial_mastery !== null ? `${Math.round(r.initial_mastery * 100)}%` : 'N/A'}</td>
                      <td className="py-2 pr-3">{r.peak_mastery !== null ? `${Math.round(r.peak_mastery * 100)}%` : 'N/A'}</td>
                      <td className="py-2 pr-3">{r.latest_mastery !== null ? `${Math.round(r.latest_mastery * 100)}%` : 'N/A'}</td>
                      <td className="py-2 pr-3">{r.estimated_retention !== null ? `${Math.round(r.estimated_retention * 100)}%` : 'N/A'}</td>
                      <td className="py-2 pr-3">{r.transfer_evidence_count}</td>
                      <td className="py-2">
                        <Badge tone={r.stability_classification === 'stable_verified' ? 'emerald' : r.stability_classification === 'regressing' ? 'rose' : 'amber'}>
                          {r.stability_classification}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        )}
      </div>
    );
  }

  if (isEducator && educatorIntel) {
    const cs = educatorIntel.cohort_summary;
    return (
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Registered Learners"
            value={cs.registered_learners}
            hint={`${cs.active_learners} active learner(s)`}
            accent="blue"
            icon={<Users className="h-5 w-5" />}
          />
          <StatCard
            label="Cohort Attempts"
            value={cs.total_attempts}
            hint={`${cs.total_sessions} learning session(s)`}
            accent="violet"
            icon={<Activity className="h-5 w-5" />}
          />
          <StatCard
            label="Cohort Accuracy"
            value={cs.cohort_empirical_accuracy !== null ? `${Math.round(cs.cohort_empirical_accuracy * 100)}%` : 'No data'}
            hint="Observed empirical correctness"
            accent="emerald"
            icon={<CheckCircle2 className="h-5 w-5" />}
          />
          <StatCard
            label="Learners Needing Support"
            value={educatorIntel.learners_requiring_support.length}
            hint={`${educatorIntel.common_knowledge_gaps.length} concept gap(s) detected`}
            accent="slate"
            icon={<AlertTriangle className="h-5 w-5" />}
          />
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <Panel
            title="Cohort Concept Accuracy"
            subtitle="Aggregated strictly from registered learner attempts"
            className="lg:col-span-2"
            action={
              <div className="flex flex-wrap gap-2">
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
                  onClick={() => onNavigateToSection('research')}
                  className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
                >
                  Research & Drill-Down
                </button>
              </div>
            }
          >
            {cs.total_attempts === 0 ? (
              <EmptyState
                title="No learner cohort attempts recorded yet"
                description="Cohort analytics will populate automatically once learners complete practice questions."
              />
            ) : (
              <ConceptComparisonBarChart
                data={educatorIntel.concept_mastery_distribution.map((c: any) => ({
                  name: c.concept_name,
                  bktPct: c.mean_bkt_mastery !== null ? Math.round(c.mean_bkt_mastery * 100) : null,
                  empiricalPct: c.mean_empirical_accuracy !== null ? Math.round(c.mean_empirical_accuracy * 100) : null,
                }))}
              />
            )}
          </Panel>

          <Panel title="Quick Educator Navigation" subtitle="Jump to cohort intelligence views">
            <div className="space-y-2.5 text-xs">
              <button
                type="button"
                onClick={() => onNavigateToSection('knowledge')}
                className="w-full rounded-lg border border-slate-800 bg-[#070c1b] px-3.5 py-2.5 text-left text-slate-200 hover:border-blue-500/40"
              >
                <div className="font-semibold">Concept Mastery & Knowledge Gaps</div>
                <div className="text-[11px] text-slate-400">{educatorIntel.common_knowledge_gaps.length} concept(s) flagged</div>
              </button>
              <button
                type="button"
                onClick={() => onNavigateToSection('studio')}
                className="w-full rounded-lg border border-slate-800 bg-[#070c1b] px-3.5 py-2.5 text-left text-slate-200 hover:border-violet-500/40"
              >
                <div className="font-semibold">Educator Intervention Studio</div>
                <div className="text-[11px] text-slate-400">{educatorIntel.learners_requiring_support.length} learner(s) needing support</div>
              </button>
              <button
                type="button"
                onClick={() => onNavigateToSection('behaviour')}
                className="w-full rounded-lg border border-slate-800 bg-[#070c1b] px-3.5 py-2.5 text-left text-slate-200 hover:border-emerald-500/40"
              >
                <div className="font-semibold">Cohort Behaviour & Calibration</div>
                <div className="text-[11px] text-slate-400">
                  Brier: {educatorIntel.cohort_behaviour.confidence_calibration.brier_score ?? 'N/A'}
                </div>
              </button>
            </div>
          </Panel>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <Panel title="Learners Requiring Revision Support" subtitle="Flagged from BKT mastery, friction, or low retention">
            {educatorIntel.learners_requiring_support.length === 0 ? (
              <EmptyState title="No learners currently flagged" description="Learners with low mastery, elevated friction, or low retention appear here." />
            ) : (
              <div className="space-y-2.5 text-xs">
                {educatorIntel.learners_requiring_support.map((l: any) => (
                  <div key={l.user_id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                    <div>
                      <p className="font-semibold text-slate-100">{l.full_name}</p>
                      <p className="text-[11px] text-slate-400">
                        {l.attempts_count} attempts · Acc {l.empirical_accuracy !== null ? `${Math.round(l.empirical_accuracy * 100)}%` : 'N/A'} · Friction {l.friction_score ?? 'N/A'}
                      </p>
                    </div>
                    <Badge tone="amber">
                      BKT {l.mean_bkt_mastery !== null ? `${Math.round(l.mean_bkt_mastery * 100)}%` : 'Insufficient'}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          <Panel title="Recent Cohort Learning Activity" subtitle="Latest observed learner attempts (real timestamps)">
            {educatorIntel.recent_activity.length === 0 ? (
              <EmptyState title="No recent activity" description="Recent learner submissions will appear here." />
            ) : (
              <div className="max-h-64 space-y-2 overflow-y-auto pr-1 text-xs">
                {educatorIntel.recent_activity.map((act: any) => (
                  <div key={act.attempt_id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#070c1b] px-3 py-2">
                    <div>
                      <p className="font-medium text-slate-200">{act.learner_name} · {act.concept_name}</p>
                      <p className="text-[11px] text-slate-500">
                        {(act.response_duration_ms / 1000).toFixed(1)}s · {new Date(act.created_at).toLocaleString()}
                      </p>
                    </div>
                    <Badge tone={act.is_correct ? 'emerald' : 'rose'}>
                      {act.is_correct ? 'Correct' : 'Incorrect'}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      </div>
    );
  }

  if (!data) return null;

  return (
    <div className="space-y-6">
      {snapMsg && <SuccessBanner message={snapMsg} />}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Practice Attempts"
          value={data.total_attempts}
          hint={`${data.total_sessions} session(s) recorded`}
          accent="blue"
          icon={<Activity className="h-5 w-5" />}
        />
        <StatCard
          label="Empirical Accuracy"
          value={data.empirical_accuracy !== null ? `${Math.round(data.empirical_accuracy * 100)}%` : 'No data'}
          hint={`${data.correct_attempts} correct answers`}
          accent="emerald"
          icon={<CheckCircle2 className="h-5 w-5" />}
        />
        <StatCard
          label="BKT Active Mastery"
          value={
            twin?.model_estimates?.bkt_mean_active_mastery !== null &&
            twin?.model_estimates?.bkt_mean_active_mastery !== undefined
              ? `${Math.round(twin.model_estimates.bkt_mean_active_mastery * 100)}%`
              : 'Insufficient data'
          }
          hint={`${twin?.model_estimates?.bkt_active_concepts_count ?? 0} concept(s) >= 3 attempts`}
          accent="violet"
          icon={<Clock className="h-5 w-5" />}
        />
        <StatCard
          label="Benchmark Events"
          value={data.benchmark_isolation.benchmark_events_count}
          hint="Strictly isolated from learner DB"
          accent="slate"
          icon={<Database className="h-5 w-5" />}
        />
      </div>

      {/* Learning Digital Twin */}
      {twin && (
        <Panel
          title="Learning Digital Twin"
          subtitle="Unified learner profile separating observed facts, probabilistic estimates, and predictions"
          action={
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => api.downloadReport('learner', 'csv')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <Download className="h-3.5 w-3.5" />
                Export CSV
              </button>
              <button
                type="button"
                onClick={() => api.downloadReport('learner', 'json')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <Download className="h-3.5 w-3.5" />
                JSON
              </button>
              <button
                type="button"
                disabled={orchRunning}
                onClick={handleRunOrchestrator}
                className="inline-flex items-center gap-1.5 rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
              >
                {orchRunning ? 'Running Agents...' : 'Run Cognitive Agents'}
              </button>
              <button
                type="button"
                disabled={savingSnap}
                onClick={handleSaveSnapshot}
                className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/40 bg-blue-500/10 px-3 py-1.5 text-xs font-medium text-blue-200 hover:bg-blue-500/20 disabled:opacity-50"
              >
                <Camera className="h-3.5 w-3.5" />
                {savingSnap ? 'Saving...' : `Save Snapshot (${snapshots.length})`}
              </button>
            </div>
          }
        >
          <div className="grid gap-4 md:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
              <Badge tone="emerald">Observed Facts</Badge>
              <ul className="mt-3 space-y-1.5 text-slate-300">
                <li>Sessions: {twin.observed_facts.total_sessions}</li>
                <li>Attempts: {twin.observed_facts.total_attempts}</li>
                <li>
                  Raw Accuracy:{' '}
                  {twin.observed_facts.raw_accuracy !== null
                    ? `${Math.round(twin.observed_facts.raw_accuracy * 100)}%`
                    : 'No attempts'}
                </li>
                <li>
                  Mean Latency:{' '}
                  {twin.observed_facts.mean_response_ms !== null
                    ? `${(twin.observed_facts.mean_response_ms / 1000).toFixed(1)}s`
                    : 'N/A'}
                </li>
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
              <Badge tone="violet">Model Estimates</Badge>
              <ul className="mt-3 space-y-1.5 text-slate-300">
                <li>
                  BKT Active Mastery:{' '}
                  {twin.model_estimates.bkt_mean_active_mastery !== null
                    ? `${Math.round(twin.model_estimates.bkt_mean_active_mastery * 100)}%`
                    : 'Insufficient data'}
                </li>
                <li>
                  Confidence Bias: {twin.model_estimates.confidence_calibration.bias_label} (Brier:{' '}
                  {twin.model_estimates.confidence_calibration.brier_score ?? 'N/A'})
                </li>
                <li>
                  Learning Friction:{' '}
                  {twin.model_estimates.learning_friction.overall_friction_score !== null
                    ? `${twin.model_estimates.learning_friction.overall_friction_score}/100`
                    : 'No data'}
                </li>
                <li>Behaviour Clustering: {twin.model_estimates.behaviour_clusters.status}</li>
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
              <Badge tone="amber">Predictions & Uncertainty</Badge>
              <p className="mt-3 text-slate-300">DKT Status: {twin.predictions.dkt_status}</p>
              <ul className="mt-2 space-y-1 text-[11px] text-slate-400">
                {twin.uncertainty_indicators.map((u: string) => (
                  <li key={u}>• {u}</li>
                ))}
              </ul>
            </div>
          </div>

          {orchResult && (
            <div className="mt-4 rounded-xl border border-violet-500/30 bg-[#070c1b] p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-violet-200">
                  Autonomous Cognitive Orchestrator ({orchResult.orchestrator_run_id})
                </span>
                <Badge tone="violet">
                  Intervention: {orchResult.recommended_intervention?.intervention_type?.replace(/_/g, ' ')}
                </Badge>
              </div>
              <p className="mt-1.5 text-slate-300">{orchResult.recommended_intervention?.reason}</p>
              <div className="mt-3 grid gap-2 sm:grid-cols-3">
                {(orchResult.agent_trace || []).slice(0, 6).map((a: any) => (
                  <div key={a.agent_name} className="rounded-lg border border-slate-800 bg-[#0a1022] p-2.5">
                    <div className="font-medium text-slate-200">{a.agent_name}</div>
                    <div className="text-[11px] text-slate-400">Conf: {Math.round(a.confidence * 100)}%</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Phase 8: Digital Twin v3 Visual Intelligence (Knowledge State Radar + Cross-Studio Activity) */}
          {twinV3 && (
            <div className="mt-5 grid gap-5 border-t border-slate-800/80 pt-5 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                <div className="mb-2 flex items-center justify-between">
                  <h4 className="text-xs font-semibold text-slate-200">
                    Knowledge State Radar (Mastery Integrity: {twinV3.mastery_integrity?.status})
                  </h4>
                  <Badge tone={twinV3.mastery_integrity?.status === 'verified' ? 'emerald' : 'amber'}>
                    {twinV3.mastery_integrity?.tested_dimensions_count}/7 Dimensions
                  </Badge>
                </div>
                <KnowledgeStateRadarChart dimensions={twinV3.mastery_integrity?.dimensions || []} />
              </div>

              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
                <h4 className="text-xs font-semibold text-slate-200">
                  Cross-Studio Evidence & Cognitive Timeline
                </h4>
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {Object.entries(twinV3.studio_activity_counts || {}).map(([k, v]) => (
                    <div key={k} className="rounded-lg border border-slate-800 bg-[#0a1022] p-2">
                      <div className="text-[10px] uppercase text-slate-500">{k.replace(/_/g, ' ')}</div>
                      <div className="mt-0.5 text-sm font-semibold text-blue-300">{String(v)}</div>
                    </div>
                  ))}
                </div>
                <div className="mt-4 space-y-1.5">
                  <div className="text-[11px] font-medium text-slate-400">Epistemic Separation & ML Provenance:</div>
                  <p className="text-[11px] text-slate-400">• Observed: {twinV3.epistemic_separation?.observed_evidence}</p>
                  <p className="text-[11px] text-slate-400">• Estimated: {twinV3.epistemic_separation?.model_estimates}</p>
                  <p className="text-[11px] text-slate-400">• Simulated: {twinV3.epistemic_separation?.hypothetical_simulations}</p>
                  {twinV3.state_change_explanation && (
                    <p className="text-[11px] text-blue-300">• Latest State Change: {twinV3.state_change_explanation}</p>
                  )}
                  {twinV3.ml_predictions && (
                    <p className="text-[11px] text-amber-300">
                      • ML Shadow Mode: {twinV3.ml_predictions.curriculum_transfer_audit?.transfer_status} (Live BKT preserved)
                    </p>
                  )}
                </div>
                {onNavigateToSection && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => onNavigateToSection('prediction-simulation')}
                      className="rounded-lg border border-blue-500/40 bg-blue-500/10 px-3 py-1 text-[11px] font-medium text-blue-200 hover:bg-blue-500/20"
                    >
                      Open Prediction & Simulation Lab
                    </button>
                    <button
                      type="button"
                      onClick={() => onNavigateToSection('cognitive-intelligence')}
                      className="rounded-lg border border-violet-500/40 bg-violet-500/10 px-3 py-1 text-[11px] font-medium text-violet-200 hover:bg-violet-500/20"
                    >
                      Inspect Cognitive Intelligence
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Phase 9: Agent Execution Trace */}
          <div className="mt-5 border-t border-slate-800/80 pt-4 text-xs">
            <div className="mb-2 flex items-center justify-between">
              <h4 className="font-semibold text-slate-200">Agent Execution Trace (Real Persisted Logs)</h4>
              <Badge tone="slate">{agentLogs.length} recent log(s)</Badge>
            </div>
            {agentLogs.length === 0 ? (
              <p className="text-[11px] text-slate-400">
                No agent execution logs recorded yet. Complete a studio activity or click Run Cognitive Agents.
              </p>
            ) : (
              <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
                {agentLogs.map((log) => (
                  <div key={log.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-[#070c1b] px-3 py-2">
                    <div>
                      <span className="font-semibold text-violet-300">{log.agent_name}</span>
                      <span className="ml-2 text-[11px] text-slate-400">{log.decision_reason}</span>
                    </div>
                    <span className="text-[10px] text-slate-500">
                      Conf {Math.round((log.confidence || 0) * 100)}% · {new Date(log.executed_at).toLocaleString()}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Panel>
      )}

      {/* Adaptive Revision Plan */}
      {revisionPlan && (
        <Panel
          title="Adaptive Revision Intelligence — What to Study Next"
          subtitle={revisionPlan.scoring_formula}
          action={<Badge tone={revisionPlan.status === 'active' ? 'blue' : 'amber'}>{revisionPlan.status}</Badge>}
        >
          {revisionPlan.status !== 'active' || revisionPlan.recommendations.length === 0 ? (
            <EmptyState
              title="No revision plan generated yet"
              description={revisionPlan.notes || 'Complete practice questions to generate an adaptive revision plan.'}
              action={
                <button
                  type="button"
                  onClick={onNavigateToLearn}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
                >
                  Start Practicing
                </button>
              }
            />
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {revisionPlan.recommendations.slice(0, 4).map((rec: any) => (
                <div key={rec.concept_id} className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Compass className="h-4 w-4 text-blue-400" />
                      <h4 className="text-sm font-semibold text-slate-100">{rec.concept_name}</h4>
                    </div>
                    <Badge
                      tone={
                        rec.priority_category === 'critical'
                          ? 'rose'
                          : rec.priority_category === 'high'
                          ? 'amber'
                          : 'blue'
                      }
                    >
                      {rec.priority_category.toUpperCase()} · {rec.priority_score}
                    </Badge>
                  </div>
                  <p className="mt-2 leading-relaxed text-slate-300">{rec.reason}</p>
                  <p className="mt-2 text-[11px] text-blue-300">
                    Suggested: {rec.suggested_activity} (~{rec.estimated_study_minutes} min)
                  </p>
                  <p className="mt-1.5 text-[11px] text-slate-500">
                    Measured: {rec.supporting_evidence.measured.attempts_count} attempt(s), accuracy{' '}
                    {rec.supporting_evidence.measured.empirical_accuracy !== null
                      ? `${Math.round(rec.supporting_evidence.measured.empirical_accuracy * 100)}%`
                      : 'N/A'}{' '}
                    · Estimate: BKT P(L) {Math.round(rec.supporting_evidence.model_estimates.bkt_posterior_mastery * 100)}%
                  </p>
                </div>
              ))}
            </div>
          )}
        </Panel>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Panel
          title="Concept Accuracy Breakdown"
          subtitle="Computed strictly from your recorded NEUROTRACE Learn attempts"
          className="lg:col-span-2"
          action={<Badge tone="blue">Provenance: {data.data_provenance}</Badge>}
        >
          {data.total_attempts === 0 ? (
            <EmptyState
              title="No learner attempts recorded yet"
              description="NEUROTRACE does not fabricate analytics. Complete questions in Adaptive Learning Studio to populate real mastery and behaviour metrics."
              action={
                <button
                  type="button"
                  onClick={onNavigateToLearn}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
                >
                  Open NEUROTRACE Learn
                </button>
              }
            />
          ) : (
            <div className="space-y-6">
              <BktProgressionChart snapshots={bktHistory} />
              <HorizontalBarChart
                data={data.concept_breakdown.map((c) => ({
                  label: c.name,
                  value: c.accuracy,
                  countLabel: `${c.attempts} attempt${c.attempts === 1 ? '' : 's'}`,
                }))}
              />
            </div>
          )}
        </Panel>

        <Panel title="System & Provenance Status" subtitle="Active estimation & isolation guarantees">
          <div className="space-y-4 text-xs">
            <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3.5">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Active Estimation Model</span>
                <Badge tone="violet">{data.active_model.version || 'N/A'}</Badge>
              </div>
              <p className="mt-1.5 font-medium text-slate-200">{data.active_model.name || 'None registered'}</p>
              <p className="mt-1 text-[11px] text-slate-500">
                Type: {data.active_model.model_type || 'bayesian_knowledge_tracing'}
              </p>
            </div>

            <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-3.5">
              <div className="flex items-center gap-2 font-medium text-emerald-300">
                <ShieldCheck className="h-4 w-4" />
                <span>Data Isolation Verified</span>
              </div>
              <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                Public benchmark datasets ({data.benchmark_isolation.ingestion_runs_count} ingestion run(s),{' '}
                {data.benchmark_isolation.benchmark_events_count} events) are stored in separate tables and never mixed
                with your personal learner profile.
              </p>
            </div>
          </div>
        </Panel>
      </div>

      {stabilityData && (
        <Panel title="Knowledge Evolution & Concept Stability Observatory" subtitle={stabilityData.note}>
          <div className="overflow-x-auto text-xs">
            <table className="w-full text-left">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Concept</th>
                  <th className="py-2 pr-3">Attempts</th>
                  <th className="py-2 pr-3">Initial</th>
                  <th className="py-2 pr-3">Peak</th>
                  <th className="py-2 pr-3">Latest</th>
                  <th className="py-2 pr-3">Retention</th>
                  <th className="py-2 pr-3">Transfer</th>
                  <th className="py-2">Stability</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300">
                {(stabilityData.concepts || []).map((r: any) => (
                  <tr key={r.concept_id}>
                    <td className="py-2 pr-3 font-medium text-slate-100">{r.concept_name}</td>
                    <td className="py-2 pr-3">{r.attempts_count}</td>
                    <td className="py-2 pr-3">{r.initial_mastery !== null ? `${Math.round(r.initial_mastery * 100)}%` : 'N/A'}</td>
                    <td className="py-2 pr-3">{r.peak_mastery !== null ? `${Math.round(r.peak_mastery * 100)}%` : 'N/A'}</td>
                    <td className="py-2 pr-3">{r.latest_mastery !== null ? `${Math.round(r.latest_mastery * 100)}%` : 'N/A'}</td>
                    <td className="py-2 pr-3">{r.estimated_retention !== null ? `${Math.round(r.estimated_retention * 100)}%` : 'N/A'}</td>
                    <td className="py-2 pr-3">{r.transfer_evidence_count}</td>
                    <td className="py-2">
                      <Badge tone={r.stability_classification === 'stable_verified' ? 'emerald' : r.stability_classification === 'regressing' ? 'rose' : 'amber'}>
                        {r.stability_classification}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
