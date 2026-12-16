import { useEffect, useMemo, useState } from 'react';
import { Sliders, Sparkles, TrendingUp, AlertTriangle, GitCompare } from 'lucide-react';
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
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel } from '../components/ui/Card';

type SimTab = 'trajectory' | 'retention' | 'intervention' | 'predictions' | 'scenarios';

export function PredictionSimulationLab({
  currentUser,
  cohortUserId,
}: {
  currentUser: User;
  cohortUserId?: number;
}) {
  const [activeTab, setActiveTab] = useState<SimTab>('trajectory');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [bktProfile, setBktProfile] = useState<any | null>(null);
  const [retentionData, setRetentionData] = useState<any | null>(null);
  const [interventionsData, setInterventionsData] = useState<any | null>(null);
  const [shadowData, setShadowData] = useState<any | null>(null);
  const [counterfactualData, setCounterfactualData] = useState<any | null>(null);
  const [propagationData, setPropagationData] = useState<any | null>(null);
  const [prereqBoost, setPrereqBoost] = useState<number>(0.25);

  // Trajectory & Scenario simulator controls
  const [selectedConceptId, setSelectedConceptId] = useState<number>(2);
  const [dailyMinutes, setDailyMinutes] = useState<number>(20);
  const [assumedAccuracy, setAssumedAccuracy] = useState<number>(0.75);
  const [horizonDays, setHorizonDays] = useState<number>(14);
  const [reinforcePrereqs, setReinforcePrereqs] = useState<boolean>(false);
  const [simResult, setSimResult] = useState<any | null>(null);
  const [altSimResult, setAltSimResult] = useState<any | null>(null);

  // Retention simulator controls
  const [revIntervalDays, setRevIntervalDays] = useState<number>(3);
  const [simDecayLambda, setSimDecayLambda] = useState<number>(0.025);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    Promise.all([
      api.bktMastery(cohortUserId),
      api.retentionProfile(cohortUserId),
      api.interventionObservatory(cohortUserId ? 'synthetic' : 'real', cohortUserId),
      api.shadowPredictions(cohortUserId),
    ])
      .then(([bkt, ret, intv, shad]) => {
        if (cancelled) return;
        setBktProfile(bkt);
        setRetentionData(ret);
        setInterventionsData(intv);
        setShadowData(shad);
        if (bkt?.concepts?.length) {
          const active = bkt.concepts.find((c: any) => c.attempts_count > 0) || bkt.concepts[0];
          setSelectedConceptId(active.concept_id);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load simulation lab');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [currentUser.id, cohortUserId]);

  // Run real backend What-If simulation whenever parameters change
  useEffect(() => {
    if (!selectedConceptId) return;
    let cancelled = false;
    Promise.allSettled([
      api.simulateWhatIf({
        concept_id: selectedConceptId,
        user_id: cohortUserId,
        daily_practice_minutes: dailyMinutes,
        assumed_accuracy: assumedAccuracy,
        days_horizon: horizonDays,
        revise_after_days: revIntervalDays,
        strengthen_prerequisite_first: reinforcePrereqs,
      }),
      api.simulateWhatIf({
        concept_id: selectedConceptId,
        user_id: cohortUserId,
        daily_practice_minutes: Math.max(10, dailyMinutes + 15),
        assumed_accuracy: Math.min(0.95, assumedAccuracy + 0.1),
        days_horizon: horizonDays,
        revise_after_days: 2,
        strengthen_prerequisite_first: true,
      }),
      api.counterfactuals(selectedConceptId, cohortUserId),
      api.dependencyPropagation(selectedConceptId, cohortUserId, prereqBoost),
    ]).then(([baseSettled, altSettled, cfSettled, propSettled]) => {
      if (cancelled) return;
      if (baseSettled.status === 'fulfilled') setSimResult(baseSettled.value);
      if (altSettled.status === 'fulfilled') setAltSimResult(altSettled.value);
      if (cfSettled.status === 'fulfilled') setCounterfactualData(cfSettled.value);
      if (propSettled.status === 'fulfilled') setPropagationData(propSettled.value);
    });
    return () => {
      cancelled = true;
    };
  }, [selectedConceptId, cohortUserId, dailyMinutes, assumedAccuracy, horizonDays, reinforcePrereqs, prereqBoost]);

  const retentionCurveData = useMemo(() => {
    const selectedRet = (retentionData?.estimates || []).find(
      (r: any) => r.concept_id === selectedConceptId
    );
    const m0 = selectedRet?.m0_mastery ?? 0.65;
    const pts = [];
    for (let day = 0; day <= 14; day += 1) {
      const tHours = day * 24;
      const noRev = m0 * Math.exp(-simDecayLambda * tHours);
      const hoursSinceRev = (day % revIntervalDays) * 24;
      const withRev = Math.min(0.98, m0 + 0.08 * Math.floor(day / revIntervalDays)) * Math.exp(-simDecayLambda * hoursSinceRev);
      pts.push({
        day: `Day ${day}`,
        baseline_no_revision: Number(noRev.toFixed(3)),
        spaced_revision_schedule: Number(withRev.toFixed(3)),
      });
    }
    return pts;
  }, [retentionData, selectedConceptId, revIntervalDays, simDecayLambda]);

  const trajectoryChartData = useMemo(() => {
    const basePts = simResult?.trajectory || [];
    const altPts = altSimResult?.trajectory || [];
    const day0Mastery = basePts[0]?.projected_bkt_mastery ?? basePts[0]?.projected_mastery ?? null;
    return basePts.map((pt: any, idx: number) => ({
      day: `Day ${pt.day}`,
      baseline_mastery: pt.baseline_mastery ?? day0Mastery,
      hypothetical_selected: pt.projected_bkt_mastery ?? pt.projected_mastery ?? null,
      hypothetical_intensive_prereq: altPts[idx]?.projected_bkt_mastery ?? altPts[idx]?.projected_mastery ?? null,
    }));
  }, [simResult, altSimResult]);

  if (loading) return <LoadingState label="Initializing Prediction & Simulation Lab..." />;

  const concepts = bktProfile?.concepts || [];
  const selectedConcept = concepts.find((c: any) => c.concept_id === selectedConceptId);

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}

      {/* Epistemic Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
          <span>
            <strong>Hypothetical & Shadow Simulation Environment:</strong> Sliders project counterfactual trajectories
            without modifying your real BKT mastery or creating synthetic attempts.
          </span>
        </div>
        <Badge tone="amber">Non-Persistent Sandbox</Badge>
      </div>

      {/* Lab Navigation Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'trajectory', label: 'Knowledge Trajectory Simulator', icon: TrendingUp },
          { id: 'retention', label: 'Retention & Forgetting Simulator', icon: Sparkles },
          { id: 'predictions', label: 'BKT vs ML Shadow Predictions', icon: GitCompare },
          { id: 'intervention', label: 'Intervention Comparison', icon: Sliders },
          { id: 'scenarios', label: 'Adaptive Sequence Scenarios', icon: TrendingUp },
        ].map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id as SimTab)}
              className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-medium transition ${
                active
                  ? 'border-blue-500/50 bg-blue-500/20 text-blue-200'
                  : 'border-slate-800 bg-[#080e1f] text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Shared Concept Selector */}
      <Panel title="Target Concept & Baseline State" subtitle="Anchored on your real persisted BKT posterior">
        <div className="flex flex-wrap items-center justify-between gap-4 text-xs">
          <div className="flex items-center gap-3">
            <label htmlFor="sim-concept" className="text-slate-400">
              Concept:
            </label>
            <select
              id="sim-concept"
              value={selectedConceptId}
              onChange={(e) => setSelectedConceptId(Number(e.target.value))}
              className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-1.5 text-slate-100"
            >
              {concepts.map((c: any) => (
                <option key={c.concept_id} value={c.concept_id}>
                  {c.concept_name} (BKT {Math.round(c.p_mastery * 100)}% · {c.attempts_count} attempts)
                </option>
              ))}
            </select>
          </div>
          {selectedConcept && (
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="blue">Observed BKT: {(selectedConcept.p_mastery * 100).toFixed(1)}%</Badge>
              <Badge tone="slate">Attempts: {selectedConcept.attempts_count}</Badge>
              <Badge tone={selectedConcept.estimation_status === 'active' ? 'emerald' : 'amber'}>
                {selectedConcept.estimation_status}
              </Badge>
            </div>
          )}
        </div>
      </Panel>

      {/* A. Knowledge Trajectory Simulator */}
      {activeTab === 'trajectory' && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Panel title="Counterfactual Parameters" subtitle="Adjust daily effort and accuracy">
            <div className="space-y-4 text-xs">
              <div>
                <div className="mb-1 flex justify-between text-slate-300">
                  <span>Daily Practice Minutes</span>
                  <span className="font-semibold text-blue-300">{dailyMinutes} min/day</span>
                </div>
                <input
                  type="range"
                  min={5}
                  max={60}
                  step={5}
                  value={dailyMinutes}
                  onChange={(e) => setDailyMinutes(Number(e.target.value))}
                  className="w-full accent-blue-500"
                />
              </div>
              <div>
                <div className="mb-1 flex justify-between text-slate-300">
                  <span>Assumed Practice Accuracy</span>
                  <span className="font-semibold text-emerald-300">{Math.round(assumedAccuracy * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0.3}
                  max={0.95}
                  step={0.05}
                  value={assumedAccuracy}
                  onChange={(e) => setAssumedAccuracy(Number(e.target.value))}
                  className="w-full accent-emerald-500"
                />
              </div>
              <div>
                <div className="mb-1 flex justify-between text-slate-300">
                  <span>Simulation Horizon</span>
                  <span className="font-semibold text-violet-300">{horizonDays} days</span>
                </div>
                <input
                  type="range"
                  min={7}
                  max={30}
                  step={1}
                  value={horizonDays}
                  onChange={(e) => setHorizonDays(Number(e.target.value))}
                  className="w-full accent-violet-500"
                />
              </div>
              <label className="flex items-center gap-2 text-slate-300">
                <input
                  type="checkbox"
                  checked={reinforcePrereqs}
                  onChange={(e) => setReinforcePrereqs(e.target.checked)}
                  className="rounded border-slate-700"
                />
                Reinforce prerequisites first
              </label>
              {simResult?.assumptions && (
                <p className="rounded-lg border border-slate-800 bg-[#060b18] p-2.5 text-[11px] text-slate-400">
                  {simResult.disclaimer || 'Hypothetical BKT forward projection; not a causal guarantee.'}
                </p>
              )}
            </div>
          </Panel>

          <div className="lg:col-span-2">
            <Panel
              title="Projected Mastery Trajectory (Hypothetical)"
              subtitle="Baseline vs Selected Schedule vs Intensive + Prerequisite Schedule"
            >
              {trajectoryChartData.length === 0 ? (
                <EmptyState
                  title="Simulation requires at least 1 observed attempt"
                  description={simResult?.notes || 'Select a concept with observed attempts or switch to a Synthetic Research Persona to project a grounded BKT trajectory.'}
                />
              ) : (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trajectoryChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="day" stroke="#94a3b8" fontSize={11} />
                      <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                      <Legend />
                      <Line
                        type="monotone"
                        dataKey="baseline_mastery"
                        name="Baseline (No Practice)"
                        stroke="#64748b"
                        strokeDasharray="4 4"
                        strokeWidth={2}
                      />
                      <Line
                        type="monotone"
                        dataKey="hypothetical_selected"
                        name="Hypothetical (Selected)"
                        stroke="#38bdf8"
                        strokeWidth={2.5}
                      />
                      <Line
                        type="monotone"
                        dataKey="hypothetical_intensive_prereq"
                        name="Hypothetical (+15m + Prereqs)"
                        stroke="#a78bfa"
                        strokeWidth={2}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Panel>
          </div>
        </div>
      )}

      {/* B. Retention & Forgetting Simulator */}
      {activeTab === 'retention' && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Panel title="Revision Schedule Controls" subtitle="Heuristic exponential decay R(t) = M0 * exp(-lambda * t)">
            <div className="space-y-4 text-xs">
              <div>
                <div className="mb-1 flex justify-between text-slate-300">
                  <span>Spaced Revision Interval</span>
                  <span className="font-semibold text-blue-300">Every {revIntervalDays} day(s)</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={10}
                  step={1}
                  value={revIntervalDays}
                  onChange={(e) => setRevIntervalDays(Number(e.target.value))}
                  className="w-full accent-blue-500"
                />
              </div>
              <div>
                <div className="mb-1 flex justify-between text-slate-300">
                  <span>Decay Rate (lambda / hr)</span>
                  <span className="font-semibold text-amber-300">{simDecayLambda.toFixed(3)}</span>
                </div>
                <input
                  type="range"
                  min={0.005}
                  max={0.06}
                  step={0.005}
                  value={simDecayLambda}
                  onChange={(e) => setSimDecayLambda(Number(e.target.value))}
                  className="w-full accent-amber-500"
                />
              </div>
              <p className="rounded-lg border border-slate-800 bg-[#060b18] p-2.5 text-[11px] text-slate-400">
                Note: Exponential decay parameters are heuristic priors, not empirically fitted to longitudinal delayed retests yet.
              </p>
            </div>
          </Panel>

          <div className="lg:col-span-2">
            <Panel title="Forgetting vs Spaced Revision Projection (Hypothetical)" subtitle="14-day retention curve comparison">
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={retentionCurveData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="day" stroke="#94a3b8" fontSize={11} />
                    <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="baseline_no_revision"
                      name="No Revision (Decay)"
                      stroke="#f43f5e"
                      strokeWidth={2}
                    />
                    <Line
                      type="monotone"
                      dataKey="spaced_revision_schedule"
                      name={`Revise Every ${revIntervalDays}d`}
                      stroke="#34d399"
                      strokeWidth={2.5}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Panel>
          </div>
        </div>
      )}

      {/* D. Prediction Comparison Explorer */}
      {activeTab === 'predictions' && (
        <Panel
          title="Live BKT vs Benchmark Shadow ML Predictions"
          subtitle="Curriculum-transfer audit, model provenance, and disagreement analysis"
        >
          {!shadowData ? (
            <EmptyState title="No prediction data" description="Complete at least one practice attempt to inspect shadow predictions." />
          ) : (
            <div className="space-y-5 text-xs">
              <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 text-amber-200">
                <strong>Transfer Audit ({shadowData.curriculum_transfer_audit?.transfer_status}):</strong>{' '}
                {shadowData.curriculum_transfer_audit?.reason}
              </div>
              {shadowData.concept_predictions?.length > 0 ? (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={shadowData.concept_predictions}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="concept_name" stroke="#94a3b8" fontSize={10} />
                      <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                      <Legend />
                      <Bar dataKey="bkt_next_correct_prob" name="Live BKT P(Correct)" fill="#38bdf8" />
                      <Bar dataKey="dkt_shadow_prob" name="DKT Shadow (EdNet)" fill="#a78bfa" />
                      <Bar dataKey="logreg_shadow_prob" name="LogReg Shadow (EdNet)" fill="#34d399" />
                      <Bar dataKey="xgb_shadow_prob" name="XGBoost Shadow (EdNet)" fill="#fbbf24" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="Insufficient learner history for shadow predictions"
                  description="Complete at least 1 practice attempt to compare live BKT with EdNet shadow models."
                />
              )}
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                {(shadowData.models || []).map((m: any) => (
                  <div key={m.model_name} className="rounded-xl border border-slate-800 bg-[#070c1b] p-3">
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-semibold text-slate-100">{m.model_name}</span>
                      <Badge tone={m.status === 'active' ? 'emerald' : m.status === 'shadow_ready' ? 'amber' : 'slate'}>
                        {m.status}
                      </Badge>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-400">{m.applicability}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Panel>
      )}

      {/* C. Intervention Effectiveness Observatory */}
      {activeTab === 'intervention' && (
        <Panel
          title="Intervention Effectiveness Observatory (Observed vs Hypothetical)"
          subtitle={interventionsData?.epistemic_note || 'Pre/post, delayed retention, and independent transfer outcomes'}
        >
          {(interventionsData?.items || []).length === 0 ? (
            <EmptyState
              title="No delivered interventions recorded yet"
              description="Start and evaluate an intervention in Adaptive Learning Center to compare observed pre/post gains."
            />
          ) : (
            <div className="space-y-3 text-xs">
              {(interventionsData?.items || []).map((rec: any) => (
                <div key={rec.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#070c1b] p-3">
                  <div>
                    <p className="font-semibold text-slate-100">
                      #{rec.id} · {rec.concept_name} · {rec.intervention_type} ({rec.status})
                    </p>
                    <p className="text-[11px] text-slate-400">{rec.learner_name}</p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="slate">Pre: {rec.pre_mastery ?? 'N/A'}</Badge>
                    <Badge tone="blue">Post: {rec.post_mastery ?? 'Pending'}</Badge>
                    <Badge tone="violet">Delayed: {rec.delayed_retention_score ?? 'N/A'}</Badge>
                    <Badge tone="emerald">Transfer: {rec.transfer_score ?? 'N/A'}</Badge>
                    <Badge tone={rec.learning_gain > 0 ? 'emerald' : 'amber'}>
                      Gain: {rec.learning_gain !== null ? rec.learning_gain : 'N/A'}
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>
      )}

      {/* E. Counterfactual Learning Lab & Dependency Propagation */}
      {activeTab === 'scenarios' && (
        <div className="space-y-6">
          <Panel
            title="Counterfactual Learning Strategy Laboratory (Hypothetical)"
            subtitle={counterfactualData?.disclaimer || 'Compare 4 alternative learning strategies anchored on real BKT state'}
          >
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 text-xs">
              {(counterfactualData?.scenarios || []).map((sc: any) => (
                <div key={sc.strategy_key} className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-semibold text-slate-100">{sc.label}</span>
                    <Badge tone="amber">Simulated</Badge>
                  </div>
                  <p className="mt-2 text-slate-300">
                    Day 7 Mastery: <strong>{Math.round(sc.projected_day7_mastery * 100)}%</strong> (
                    {sc.projected_gain >= 0 ? '+' : ''}
                    {Math.round(sc.projected_gain * 100)}%)
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">{sc.description}</p>
                </div>
              ))}
            </div>
          </Panel>

          {propagationData && (
            <Panel
              title="Cognitive Dependency & Failure Propagation Simulator"
              subtitle={propagationData.epistemic_note}
              action={
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-slate-400">Prereq Boost: +{Math.round(prereqBoost * 100)}%</span>
                  <input
                    type="range"
                    min={0.05}
                    max={0.6}
                    step={0.05}
                    value={prereqBoost}
                    onChange={(e) => setPrereqBoost(Number(e.target.value))}
                    className="w-28 accent-violet-500"
                  />
                </div>
              }
            >
              <div className="grid gap-4 lg:grid-cols-2 text-xs">
                <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-100">Upstream Prerequisites</span>
                    <Badge tone={propagationData.is_bottleneck ? 'rose' : 'blue'}>
                      Exposure: {Math.round((propagationData.dependency_exposure_score || 0) * 100)}%
                    </Badge>
                  </div>
                  {(propagationData.upstream_prerequisites || []).length === 0 ? (
                    <p className="mt-2 text-slate-400">Foundational root concept (no upstream prerequisites).</p>
                  ) : (
                    <div className="mt-2 space-y-1.5">
                      {propagationData.upstream_prerequisites.map((u: any) => (
                        <div key={u.concept_id} className="flex justify-between rounded border border-slate-800/80 px-2.5 py-1.5">
                          <span className="text-slate-200">{u.concept_name}</span>
                          <Badge tone={u.is_weak ? 'rose' : 'emerald'}>
                            BKT {Math.round(u.observed_bkt_mastery * 100)}%
                          </Badge>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                  <span className="font-semibold text-slate-100">Simulated Downstream Propagation</span>
                  {(propagationData.downstream_dependents || []).length === 0 ? (
                    <p className="mt-2 text-slate-400">No downstream dependent concepts.</p>
                  ) : (
                    <div className="mt-2 space-y-1.5">
                      {propagationData.downstream_dependents.map((d: any) => (
                        <div key={d.concept_id} className="flex justify-between rounded border border-slate-800/80 px-2.5 py-1.5">
                          <span className="text-slate-200">{d.concept_name}</span>
                          <span className="text-slate-300">
                            {Math.round(d.observed_bkt_mastery * 100)}% →{' '}
                            <strong className="text-violet-300">
                              {Math.round(d.simulated_mastery_after_prereq_boost * 100)}%
                            </strong>{' '}
                            (Simulated)
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </Panel>
          )}
        </div>
      )}
    </div>
  );
}
