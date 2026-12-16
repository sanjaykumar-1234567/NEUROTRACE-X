import { useEffect, useMemo, useState } from 'react';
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
import type { User } from '../types/api';
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel, StatCard } from '../components/ui/Card';
import { BktProgressionChart } from '../components/ui/Charts';
import { PrerequisiteGraph } from '../components/ui/PrerequisiteGraph';

export interface ScopeProps {
  currentUser: User;
  cohortMode?: 'real' | 'synthetic';
  cohortUserId?: number;
}

const CHART_TOOLTIP = { backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '12px' };

function useDefaultConcept(cohortUserId?: number) {
  const [concepts, setConcepts] = useState<any[]>([]);
  const [selectedConceptId, setSelectedConceptId] = useState<number>(2);
  useEffect(() => {
    api.bktMastery(cohortUserId).then((res) => {
      const list = res?.concepts || [];
      setConcepts(list);
      if (list.length > 0) {
        const active = list.find((c: any) => c.attempts_count > 0) || list[0];
        setSelectedConceptId(active.concept_id);
      }
    }).catch(() => {});
  }, [cohortUserId]);
  return { concepts, selectedConceptId, setSelectedConceptId };
}

/* 11. Cognitive Dependency Observatory */
export function CognitiveDependencyObservatory({ cohortMode = 'real', cohortUserId }: ScopeProps) {
  const { concepts, selectedConceptId, setSelectedConceptId } = useDefaultConcept(cohortUserId);
  const [prereqBoost, setPrereqBoost] = useState(0.25);
  const [propData, setPropData] = useState<any | null>(null);
  const [graphData, setGraphData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([
      api.dependencyPropagation(selectedConceptId, cohortUserId, prereqBoost),
      api.knowledge(),
    ])
      .then(([p, g]) => {
        if (!active) return;
        setPropData(p);
        setGraphData(g);
      })
      .catch((e) => active && setError(e instanceof Error ? e.message : 'Failed to load dependency observatory'))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [selectedConceptId, cohortUserId, prereqBoost, cohortMode]);

  if (loading && !propData) return <LoadingState label="Analyzing prerequisite dependencies & propagation..." />;

  const chartRows = (propData?.downstream_dependents || []).map((d: any) => ({
    name: d.concept_name,
    observed: Math.round(d.observed_bkt_mastery * 100),
    simulated: Math.round(d.simulated_mastery_after_prereq_boost * 100),
  }));

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}
      <div className="grid gap-4 sm:grid-cols-4">
        <StatCard label="Target Concept" value={propData?.concept_name || 'N/A'} hint={`Observed BKT ${Math.round((propData?.observed_mastery || 0) * 100)}%`} accent="blue" />
        <StatCard label="Upstream Prereqs" value={(propData?.upstream_prerequisites || []).length} hint="Foundational dependencies" accent="violet" />
        <StatCard label="Dependency Exposure" value={`${Math.round((propData?.dependency_exposure_score || 0) * 100)}%`} hint="Share of weak upstream prerequisites" accent="slate" />
        <StatCard label="Downstream Dependents" value={(propData?.downstream_dependents || []).length} hint={propData?.is_bottleneck ? 'Bottleneck detected' : 'Normal flow'} accent="emerald" />
      </div>

      <Panel
        title="Prerequisite Repair & Downstream Propagation Controls"
        subtitle={propData?.epistemic_note}
        action={
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <select
              value={selectedConceptId}
              onChange={(e) => setSelectedConceptId(Number(e.target.value))}
              className="rounded-lg border border-slate-700 bg-[#060b18] px-2.5 py-1 text-slate-100"
            >
              {concepts.map((c: any) => (
                <option key={c.concept_id} value={c.concept_id}>{c.concept_name}</option>
              ))}
            </select>
            <span className="text-slate-300">Prereq Repair Boost: +{Math.round(prereqBoost * 100)}%</span>
            <input type="range" min={0.05} max={0.6} step={0.05} value={prereqBoost} onChange={(e) => setPrereqBoost(Number(e.target.value))} className="w-28 accent-violet-500" />
            <button type="button" onClick={() => setPrereqBoost(0.25)} className="rounded border border-slate-700 px-2 py-1 text-slate-300 hover:bg-slate-800">Reset</button>
          </div>
        }
      >
        <div className="grid gap-6 lg:grid-cols-2">
          <div>
            <h4 className="mb-2 text-xs font-semibold text-slate-200">Observed vs Simulated Downstream Mastery (%)</h4>
            {chartRows.length === 0 ? (
              <EmptyState title="Leaf concept selected" description="Select a foundational concept (e.g., Programming Fundamentals or Arrays and Strings) to inspect downstream propagation." />
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartRows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
                    <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={CHART_TOOLTIP} />
                    <Legend />
                    <Bar dataKey="observed" name="Observed BKT (%)" fill="#38bdf8" />
                    <Bar dataKey="simulated" name="Simulated After Repair (%)" fill="#a78bfa" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
          <div>
            {graphData && (
              <PrerequisiteGraph
                nodes={graphData.nodes}
                selectedId={selectedConceptId}
                onSelectNode={(id) => setSelectedConceptId(id)}
              />
            )}
          </div>
        </div>
      </Panel>
    </div>
  );
}

/* 12. Counterfactual Learning Lab */
export function CounterfactualLearningLab({ cohortMode = 'real', cohortUserId }: ScopeProps) {
  const { concepts, selectedConceptId, setSelectedConceptId } = useDefaultConcept(cohortUserId);
  const [cfData, setCfData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api.counterfactuals(selectedConceptId, cohortUserId)
      .then((res) => active && setCfData(res))
      .catch((e) => active && setError(e instanceof Error ? e.message : 'Failed to load counterfactuals'))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [selectedConceptId, cohortUserId, cohortMode]);

  const trajData = useMemo(() => {
    const scenarios = cfData?.scenarios || [];
    if (!scenarios.length) return [];
    const steps = scenarios[0].trajectory || [];
    return steps.map((s: any, idx: number) => {
      const row: Record<string, any> = { day: `Day ${s.step}` };
      for (const sc of scenarios) {
        row[sc.strategy_key] = Math.round((sc.trajectory[idx]?.projected_mastery || 0) * 100);
      }
      return row;
    });
  }, [cfData]);

  if (loading && !cfData) return <LoadingState label="Running counterfactual strategy simulations..." />;

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
        {cfData?.disclaimer || 'All counterfactual trajectories are hypothetical simulations anchored on observed BKT state.'}
      </div>

      <Panel
        title="Multi-Strategy Counterfactual Trajectory Comparison"
        subtitle={`Target: ${cfData?.concept_name || 'Concept'} · Baseline Observed BKT: ${Math.round((cfData?.baseline_observed_mastery || 0) * 100)}%`}
        action={
          <select
            value={selectedConceptId}
            onChange={(e) => setSelectedConceptId(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-1.5 text-xs text-slate-100"
          >
            {concepts.map((c: any) => (
              <option key={c.concept_id} value={c.concept_id}>{c.concept_name}</option>
            ))}
          </select>
        }
      >
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={trajData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="day" stroke="#94a3b8" fontSize={11} />
              <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
              <Tooltip contentStyle={CHART_TOOLTIP} />
              <Legend />
              <Line type="monotone" dataKey="direct_practice" name="Direct MCQ (Hypothetical)" stroke="#64748b" strokeWidth={2} />
              <Line type="monotone" dataKey="prereq_first" name="Prerequisite-First (Hypothetical)" stroke="#38bdf8" strokeWidth={2.5} />
              <Line type="monotone" dataKey="spaced_revision" name="Spaced Revision (Hypothetical)" stroke="#34d399" strokeWidth={2} />
              <Line type="monotone" dataKey="experiment_teachback" name="Experiment + Teach-Back (Hypothetical)" stroke="#a78bfa" strokeWidth={2.5} />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          {(cfData?.scenarios || []).map((sc: any) => (
            <div key={sc.strategy_key} className="rounded-xl border border-slate-800 bg-[#070c1b] p-3.5">
              <div className="flex items-center justify-between gap-1">
                <span className="font-semibold text-slate-100">{sc.label}</span>
                <Badge tone="amber">Simulated</Badge>
              </div>
              <p className="mt-2 text-slate-300">
                Day 7: <strong>{Math.round(sc.projected_day7_mastery * 100)}%</strong> ({sc.projected_gain >= 0 ? '+' : ''}{Math.round(sc.projected_gain * 100)}%)
              </p>
              <p className="mt-1 text-[11px] text-slate-400">{sc.description}</p>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}

/* 13. Knowledge Evolution Observatory */
export function KnowledgeEvolutionObservatory({ cohortMode = 'real', cohortUserId }: ScopeProps) {
  const [stability, setStability] = useState<any | null>(null);
  const [bktHist, setBktHist] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([api.conceptStability(cohortUserId), api.bktHistory(60, cohortUserId)])
      .then(([s, h]) => {
        if (!active) return;
        setStability(s);
        setBktHist(h || []);
      })
      .catch((e) => active && setError(e instanceof Error ? e.message : 'Failed to load evolution observatory'))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [cohortUserId, cohortMode]);

  if (loading && !stability) return <LoadingState label="Loading Knowledge Evolution Observatory..." />;

  const activeConcepts = (stability?.concepts || []).filter((c: any) => c.attempts_count > 0);
  const evoChart = activeConcepts.map((c: any) => ({
    name: c.concept_name,
    initial: Math.round((c.initial_mastery || 0) * 100),
    peak: Math.round((c.peak_mastery || 0) * 100),
    latest: Math.round((c.latest_mastery || 0) * 100),
    retention: Math.round((c.estimated_retention || 0) * 100),
  }));

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Initial vs Peak vs Latest Mastery & Retention (%)" subtitle={stability?.note}>
          {evoChart.length === 0 ? (
            <EmptyState title="No practiced concepts yet" description="Select a synthetic persona or complete practice attempts to observe mastery evolution." />
          ) : (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={evoChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
                  <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={CHART_TOOLTIP} />
                  <Legend />
                  <Bar dataKey="initial" name="Initial (%)" fill="#64748b" />
                  <Bar dataKey="peak" name="Peak (%)" fill="#a78bfa" />
                  <Bar dataKey="latest" name="Latest (%)" fill="#38bdf8" />
                  <Bar dataKey="retention" name="Retention (%)" fill="#34d399" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
        <Panel title="Chronological BKT Posterior Progression" subtitle="Observed mastery trajectory across attempts">
          <BktProgressionChart snapshots={bktHist} />
        </Panel>
      </div>
    </div>
  );
}

/* 14. Cognitive Uncertainty Investigator */
export function CognitiveUncertaintyInvestigator({ cohortMode = 'real', cohortUserId }: ScopeProps) {
  const [debuggerData, setDebuggerData] = useState<any | null>(null);
  const [evidence, setEvidence] = useState<any[]>([]);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setSelectedIdx(0);
    const cohortParam = cohortMode === 'synthetic' && !cohortUserId ? 'synthetic' : undefined;
    Promise.all([api.activeDebugger(cohortUserId), api.cognitiveEvidenceList(cohortUserId, cohortParam, 100)])
      .then(([dbg, ev]) => {
        if (!active) return;
        setDebuggerData(dbg);
        setEvidence(ev || []);
      })
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [cohortMode, cohortUserId]);

  if (loading && !debuggerData) return <LoadingState label="Computing diagnostic uncertainty & information gain..." />;

  const hyps = debuggerData?.hypotheses || [];
  const selected = hyps[selectedIdx] || null;
  const igData = hyps.map((h: any, i: number) => ({
    name: h.misconception_code || h.label || `H${i + 1}`,
    probability: Math.round((h.probability || 0) * 100),
    infoGain: Number(((h.expected_information_gain || 0.15) * 100).toFixed(1)),
  }));

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Shannon Entropy" value={`${Number(debuggerData?.shannon_entropy ?? debuggerData?.shannon_entropy_bits ?? 0).toFixed(2)} bits`} hint="Diagnostic uncertainty" accent="violet" />
        <StatCard label="Competing Hypotheses" value={hyps.length} hint="Never confirmed from 1 wrong MCQ" accent="blue" />
        <StatCard label="Evidence Items Inspected" value={evidence.length} hint="Cross-studio provenance" accent="emerald" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Hypothesis Probability vs Expected Information Gain" subtitle="Select a hypothesis below to inspect supporting evidence">
          {igData.length === 0 ? (
            <EmptyState title="No competing misconception hypotheses" description="Current learner scope shows low ambiguity." />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={igData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={CHART_TOOLTIP} />
                  <Legend />
                  <Bar dataKey="probability" name="Posterior Prob (%)" fill="#38bdf8" />
                  <Bar dataKey="infoGain" name="Expected Info Gain (x100)" fill="#a78bfa" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
        <Panel title="Competing Hypothesis Inspector" subtitle="Supporting vs contradicting evidence & recommended probe">
          <div className="space-y-2 text-xs">
            {hyps.map((h: any, idx: number) => (
              <button
                key={idx}
                type="button"
                onClick={() => setSelectedIdx(idx)}
                className={`w-full rounded-lg border p-2.5 text-left ${selectedIdx === idx ? 'border-blue-500 bg-blue-500/10' : 'border-slate-800 bg-[#070c1b]'}`}
              >
                <div className="flex justify-between font-semibold text-slate-100">
                  <span>{h.label || h.misconception_code}</span>
                  <Badge tone={h.status === 'confirmed' ? 'rose' : 'amber'}>{h.status} · {Math.round((h.probability || 0) * 100)}%</Badge>
                </div>
              </button>
            ))}
            {selected && (
              <div className="mt-3 space-y-2.5 rounded-lg border border-slate-800 bg-[#060b18] p-3 text-slate-300">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2">
                  <span className="font-semibold text-slate-100">{selected.label || selected.misconception_code}</span>
                  <span className="text-[11px] text-slate-400">
                    {selected.concept_name || 'Concept'} · Evidence: {selected.evidence_count ?? 0} · Info Gain: {((selected.expected_information_gain || 0) * 100).toFixed(1)}%
                  </span>
                </div>
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-blue-300">Recommended Diagnostic Probe</div>
                  <p className="mt-1 text-slate-200">
                    {selected.recommended_diagnostic || selected.reason || selected.evidence_summary || 'Awaiting targeted diagnostic probe.'}
                  </p>
                </div>
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-violet-300">
                    Matched Concept Evidence ({evidence.filter((e) => !selected.concept_id || e.concept_id === selected.concept_id).length})
                  </div>
                  <div className="mt-1 space-y-1.5">
                    {evidence
                      .filter((e) => !selected.concept_id || e.concept_id === selected.concept_id)
                      .slice(0, 3)
                      .map((ev: any) => (
                        <div key={ev.id} className="flex items-start justify-between gap-2 rounded border border-slate-800/80 bg-[#080f22] px-2.5 py-1.5 text-[11px]">
                          <span className="text-slate-300">
                            <span className="font-medium text-slate-100">{ev.evidence_type}</span>
                            {ev.explanation_text ? `: ${ev.explanation_text}` : ev.written_answer ? `: ${ev.written_answer}` : ''}
                          </span>
                          <Badge tone={ev.is_correct === true ? 'emerald' : ev.is_correct === false ? 'rose' : 'slate'}>
                            {ev.is_correct === true ? 'Supporting (Correct)' : ev.is_correct === false ? 'Contradicting / Error' : 'Observed'}
                          </Badge>
                        </div>
                      ))}
                    {evidence.filter((e) => !selected.concept_id || e.concept_id === selected.concept_id).length === 0 && (
                      <p className="text-[11px] text-slate-500">No concept-specific cognitive evidence recorded yet.</p>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        </Panel>
      </div>
    </div>
  );
}

/* 15. Knowledge Transfer Lab */
export function KnowledgeTransferLab({ cohortMode = 'real' }: ScopeProps) {
  const [challenges, setChallenges] = useState<any[]>([]);
  const [slug, setSlug] = useState('');
  const [opt, setOpt] = useState('A');
  const [exp, setExp] = useState('');
  const [res, setRes] = useState<any | null>(null);
  const [synAgg, setSynAgg] = useState<any | null>(null);

  useEffect(() => {
    Promise.all([api.transferChallenges(), api.syntheticCohortAggregate()])
      .then(([chs, agg]) => {
        setChallenges(chs || []);
        if (chs?.length) setSlug(chs[0].slug);
        setSynAgg(agg);
      })
      .catch(() => {});
  }, [cohortMode]);

  const transferChart = [
    { type: 'Near Transfer (Cohort)', accuracy: Math.round((synAgg?.transfer_summary?.near_transfer_accuracy || 0) * 100) },
    { type: 'Far Transfer (Cohort)', accuracy: Math.round((synAgg?.transfer_summary?.far_transfer_accuracy || 0) * 100) },
    { type: 'Familiar Practice (Cohort)', accuracy: Math.round((synAgg?.overall_accuracy || 0) * 100) },
  ];

  const active = challenges.find((c) => c.slug === slug) || challenges[0];

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Familiar vs Near Transfer vs Far Transfer Accuracy (%)" subtitle="Synthetic cohort baseline separating familiar recall from independent transfer">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={transferChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="type" stroke="#94a3b8" fontSize={10} />
                <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={CHART_TOOLTIP} />
                <Bar dataKey="accuracy" name="Accuracy (%)" fill="#a78bfa" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel title="Interactive Transfer Challenge" subtitle="Apply concepts in unfamiliar contexts">
          {!active ? <LoadingState label="Loading transfer tasks..." /> : (
            <div className="space-y-3 text-xs">
              <select value={active.slug} onChange={(e) => { setSlug(e.target.value); setRes(null); }} className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100">
                {challenges.map((c) => <option key={c.slug} value={c.slug}>[{c.transfer_type}] {c.title}</option>)}
              </select>
              <p className="rounded-lg border border-slate-800 bg-[#070c1b] p-3 text-slate-200">{active.prompt}</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {(active.options || []).map((o: any) => (
                  <button key={o.id} type="button" onClick={() => setOpt(o.id)} className={`rounded-lg border p-2 text-left ${opt === o.id ? 'border-blue-500 bg-blue-500/15' : 'border-slate-800 bg-[#070c1b]'}`}>
                    <strong>{o.id}.</strong> {o.text}
                  </button>
                ))}
              </div>
              <input type="text" placeholder="Explain transfer reasoning..." value={exp} onChange={(e) => setExp(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100" />
              <button type="button" onClick={async () => setRes(await api.submitTransferChallenge({ challenge_slug: active.slug, chosen_option: opt, explanation_text: exp }))} className="rounded-lg bg-violet-600 px-4 py-2 font-semibold text-white hover:bg-violet-500">
                Submit Transfer Evidence
              </button>
              {res && (
                <div className="rounded-lg border border-slate-700 bg-[#070c1b] p-2.5">
                  <Badge tone={res.is_correct ? 'emerald' : 'rose'}>{res.is_correct ? 'Transfer Verified' : 'Needs Review'}</Badge>
                  <p className="mt-1 text-slate-300">{res.explanation}</p>
                </div>
              )}
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}

/* 16. Intervention Effectiveness Observatory */
export function InterventionEffectivenessObservatory({ cohortMode = 'real', cohortUserId }: ScopeProps) {
  const [obs, setObs] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api.interventionObservatory(cohortMode === 'synthetic' ? 'synthetic' : 'real', cohortUserId)
      .then(setObs)
      .finally(() => setLoading(false));
  }, [cohortMode, cohortUserId]);

  if (loading && !obs) return <LoadingState label="Loading Intervention Effectiveness Observatory..." />;

  const chartData = (obs?.items || []).slice(0, 15).map((it: any) => ({
    label: `#${it.id} ${it.intervention_type.slice(0, 12)}`,
    pre: Math.round((it.pre_mastery || 0) * 100),
    post: Math.round((it.post_mastery || 0) * 100),
    delayed: Math.round((it.delayed_retention_score || 0) * 100),
    transfer: Math.round((it.transfer_score || 0) * 100),
  }));

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Tracked Interventions" value={obs?.total_interventions ?? 0} hint={`Scope: ${cohortMode}`} accent="blue" />
        <StatCard label="Mean Observed Gain" value={obs?.mean_observed_gain !== null && obs?.mean_observed_gain !== undefined ? `${Math.round(obs.mean_observed_gain * 100)}%` : 'N/A'} hint="Pre to post BKT delta" accent="emerald" />
        <StatCard label="Study Design" value="Observational" hint="Not a randomized trial" accent="violet" />
      </div>
      <Panel title="Pre vs Post vs Delayed Retention vs Independent Transfer (%)" subtitle={obs?.epistemic_note}>
        {chartData.length === 0 ? (
          <EmptyState title="No interventions in this scope" description="Switch to Synthetic Research Cohort or complete an intervention in Adaptive Learning Center." />
        ) : (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="label" stroke="#94a3b8" fontSize={10} />
                <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={CHART_TOOLTIP} />
                <Legend />
                <Bar dataKey="pre" name="Pre (%)" fill="#64748b" />
                <Bar dataKey="post" name="Post (%)" fill="#38bdf8" />
                <Bar dataKey="delayed" name="Delayed (%)" fill="#a78bfa" />
                <Bar dataKey="transfer" name="Transfer (%)" fill="#34d399" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Panel>
    </div>
  );
}

/* 17. Learning Path Intelligence */
export function LearningPathIntelligence({ cohortMode = 'real', cohortUserId }: ScopeProps) {
  const [paths, setPaths] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api.learningPaths(cohortUserId, cohortMode === 'synthetic' ? 'synthetic' : 'real')
      .then(setPaths)
      .finally(() => setLoading(false));
  }, [cohortMode, cohortUserId]);

  if (loading && !paths) return <LoadingState label="Computing prerequisite-aware learning paths..." />;

  const chartData = (paths?.recommended_path || []).map((s: any) => ({
    name: s.concept_name,
    mastery: Math.round((s.current_mastery || 0) * 100),
    effortMin: s.estimated_study_minutes,
  }));

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Curriculum Steps" value={(paths?.recommended_path || []).length} hint="Topological DAG sequence" accent="blue" />
        <StatCard label="Estimated Total Effort" value={`${paths?.total_estimated_minutes ?? 0} min`} hint="Gap-weighted study estimate" accent="violet" />
        <StatCard label="Prerequisite Bottlenecks" value={paths?.bottleneck_count ?? 0} hint="Low mastery with >=2 dependents" accent="slate" />
      </div>
      <Panel title="Recommended Sequencing: Mastery (%) & Estimated Study Effort (min)" subtitle="Ordered by prerequisite dependencies and current mastery gaps">
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
              <YAxis stroke="#94a3b8" fontSize={11} />
              <Tooltip contentStyle={CHART_TOOLTIP} />
              <Legend />
              <Bar dataKey="mastery" name="Current Mastery (%)" fill="#38bdf8" />
              <Bar dataKey="effortMin" name="Est. Study (min)" fill="#a78bfa" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Panel>
    </div>
  );
}

/* 18. Research Experimentation Studio */
export function ResearchExperimentationStudio() {
  const [experiments, setExperiments] = useState<any[]>([]);
  const [learningExps, setLearningExps] = useState<any[]>([]);
  const [name, setName] = useState('BKT vs DKT Benchmark Comparison');
  const [scope, setScope] = useState('ednet_kt1_benchmark_subset');
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);

  const [leTitle, setLeTitle] = useState('Prerequisite-First vs Conventional Practice');
  const [leQuestion, setLeQuestion] = useState('Does prerequisite-first reinforcement improve delayed retention and transfer?');
  const [leHypothesis, setLeHypothesis] = useState('Synthetic personas assigned prerequisite reinforcement show higher mean gain.');
  const [leTreat, setLeTreat] = useState('prerequisite_reinforcement');
  const [leCtrl, setLeCtrl] = useState('conventional_practice');
  const [leSeed, setLeSeed] = useState(42);
  const [leSaving, setLeSaving] = useState(false);

  const load = () => {
    api.listResearchExperiments().then(setExperiments).catch(() => {});
    api.listLearningExperiments().then(setLearningExps).catch(() => {});
  };
  useEffect(() => { load(); }, []);

  const latestLe = learningExps[0];
  const leChartData = latestLe
    ? [
        { metric: 'Baseline', treatment: Math.round(latestLe.outcomes.treatment.baseline_mean * 100), control: Math.round(latestLe.outcomes.control.baseline_mean * 100) },
        { metric: 'Immediate Post', treatment: Math.round(latestLe.outcomes.treatment.immediate_post_mean * 100), control: Math.round(latestLe.outcomes.control.immediate_post_mean * 100) },
        { metric: 'Delayed Retention', treatment: Math.round(latestLe.outcomes.treatment.delayed_retention_mean * 100), control: Math.round(latestLe.outcomes.control.delayed_retention_mean * 100) },
        { metric: 'Transfer', treatment: Math.round(latestLe.outcomes.treatment.transfer_mean * 100), control: Math.round(latestLe.outcomes.control.transfer_mean * 100) },
      ]
    : [];

  return (
    <div className="space-y-6">
      <Panel title="Part C & F: Treatment-vs-Control Learning Experiment Engine" subtitle="Deterministic assignment on synthetic_research cohort with Cohen's d, 95% CI, and exportable reports">
        <div className="grid gap-3 sm:grid-cols-3 text-xs mb-4">
          <input type="text" value={leTitle} onChange={(e) => setLeTitle(e.target.value)} className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100" placeholder="Experiment title" />
          <input type="text" value={leQuestion} onChange={(e) => setLeQuestion(e.target.value)} className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100" placeholder="Research question" />
          <input type="text" value={leHypothesis} onChange={(e) => setLeHypothesis(e.target.value)} className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100" placeholder="Hypothesis" />
          <select value={leTreat} onChange={(e) => setLeTreat(e.target.value)} className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100">
            <option value="prerequisite_reinforcement">Treatment: Prerequisite Reinforcement</option>
            <option value="spaced_retrieval">Treatment: Spaced Retrieval</option>
            <option value="teach_back">Treatment: Teach-Back</option>
          </select>
          <select value={leCtrl} onChange={(e) => setLeCtrl(e.target.value)} className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100">
            <option value="conventional_practice">Control: Conventional Practice</option>
            <option value="mixed_practice">Control: Mixed Practice</option>
          </select>
          <div className="flex gap-2">
            <input type="number" value={leSeed} onChange={(e) => setLeSeed(Number(e.target.value))} className="w-24 rounded-lg border border-slate-700 bg-[#060b18] px-2.5 py-2 text-slate-100" />
            <button
              type="button"
              disabled={leSaving}
              onClick={async () => {
                setLeSaving(true);
                try {
                  await api.createLearningExperiment({
                    title: leTitle,
                    research_question: leQuestion,
                    hypothesis: leHypothesis,
                    treatment_strategy: leTreat,
                    control_strategy: leCtrl,
                    random_seed: leSeed,
                  });
                  await load();
                } finally {
                  setLeSaving(false);
                }
              }}
              className="flex-1 rounded-lg bg-violet-600 px-3 py-2 font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
            >
              {leSaving ? 'Assigning...' : 'Run Cohort Experiment'}
            </button>
          </div>
        </div>

        {latestLe && (
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={leChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="metric" stroke="#94a3b8" fontSize={10} />
                  <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={CHART_TOOLTIP} />
                  <Legend />
                  <Bar dataKey="treatment" name={`Treatment (n=${latestLe.sample_size_treatment})`} fill="#a78bfa" />
                  <Bar dataKey="control" name={`Control (n=${latestLe.sample_size_control})`} fill="#38bdf8" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="space-y-2 text-xs rounded-xl border border-slate-800 bg-[#070c1b] p-4">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-100">{latestLe.title}</span>
                <Badge tone="violet">{latestLe.study_design_label}</Badge>
              </div>
              <p className="text-slate-300">Cohen&apos;s d: <strong>{latestLe.effect_size_cohens_d}</strong> · 95% CI: [{latestLe.ci_95_low}, {latestLe.ci_95_high}]</p>
              <p className="text-[11px] text-slate-400">{latestLe.limitations}</p>
              <div className="flex flex-wrap gap-2 pt-2">
                <button type="button" onClick={() => api.downloadExperimentReport(latestLe.id, 'html')} className="rounded border border-blue-500/40 bg-blue-500/10 px-2.5 py-1 text-blue-200 hover:bg-blue-500/20">Export HTML/Print Report</button>
                <button type="button" onClick={() => api.downloadExperimentReport(latestLe.id, 'csv')} className="rounded border border-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-800">Export CSV</button>
                <button type="button" onClick={() => api.downloadExperimentReport(latestLe.id, 'json')} className="rounded border border-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-800">Export JSON</button>
              </div>
            </div>
          </div>
        )}
      </Panel>

      <Panel title="Create Benchmark Model Comparison Record" subtitle="Strictly separates EdNet KT1 benchmark experiments from synthetic cohort observations">
        <div className="grid gap-3 sm:grid-cols-4 text-xs">
          <input type="text" value={name} onChange={(e) => setName(e.target.value)} className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100" placeholder="Experiment name" />
          <select value={scope} onChange={(e) => setScope(e.target.value)} className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100">
            <option value="ednet_kt1_benchmark_subset">EdNet KT1 Benchmark (100k interactions)</option>
            <option value="synthetic_research_cohort">Synthetic Research Cohort (20 personas)</option>
          </select>
          <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)} className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100" placeholder="Protocol notes..." />
          <button
            type="button"
            disabled={saving}
            onClick={async () => {
              setSaving(true);
              try {
                await api.createResearchExperiment({ experiment_name: name, dataset_scope: scope, strategy_a: 'bkt_standard', strategy_b: 'dkt_lstm_ednet', notes });
                await load();
              } finally {
                setSaving(false);
              }
            }}
            className="rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
          >
            {saving ? 'Running...' : 'Run & Persist Experiment'}
          </button>
        </div>
      </Panel>

      <Panel title="Persisted Experiment History" subtitle="Reproducible configurations, sample sizes, and measured metrics">
        <div className="overflow-x-auto text-xs">
          <table className="w-full text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Experiment</th>
                <th className="py-2 pr-3">Dataset</th>
                <th className="py-2 pr-3">Samples</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Metrics</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {experiments.map((e) => (
                <tr key={e.id}>
                  <td className="py-2 pr-3 font-medium text-slate-100">{e.model_name}</td>
                  <td className="py-2 pr-3">{e.dataset_name}</td>
                  <td className="py-2 pr-3">{e.sample_size}</td>
                  <td className="py-2 pr-3"><Badge tone={e.status === 'trained' || e.status === 'evaluated' ? 'emerald' : 'amber'}>{e.status}</Badge></td>
                  <td className="py-2 text-[11px] text-slate-400">{JSON.stringify(e.metrics)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
