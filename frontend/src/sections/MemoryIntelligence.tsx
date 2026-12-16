import { useEffect, useState } from 'react';
import { CalendarClock, Sparkles } from 'lucide-react';
import { api } from '../services/api';
import type { MemoryAnalytics, User } from '../types/api';
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel, StatCard } from '../components/ui/Card';
import { ForgettingCurvesChart } from '../components/ui/Charts';

export function MemoryIntelligence({
  currentUser,
  cohortMode = 'real',
  cohortUserId,
}: {
  currentUser: User;
  cohortMode?: 'real' | 'synthetic';
  cohortUserId?: number;
}) {
  const isEducator = currentUser.role === 'educator';
  const [data, setData] = useState<MemoryAnalytics | null>(null);
  const [retention, setRetention] = useState<any | null>(null);
  const [retValidation, setRetValidation] = useState<any | null>(null);
  const [educatorIntel, setEducatorIntel] = useState<any | null>(null);
  const [maxHours, setMaxHours] = useState<number>(168);
  const [selectedConcepts, setSelectedConcepts] = useState<number[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    if (cohortMode === 'synthetic' && cohortUserId) {
      Promise.all([api.retentionProfile(cohortUserId), api.retentionValidate()])
        .then(([ret, val]) => {
          if (!active) return;
          setRetention(ret);
          setRetValidation(val);
          setSelectedConcepts((ret?.estimates || []).map((e: any) => e.concept_id));
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load synthetic memory lab');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else if (isEducator) {
      Promise.all([api.educatorIntelligence(cohortMode === 'synthetic' ? 'synthetic' : 'real'), api.retentionValidate()])
        .then(([intel, val]) => {
          if (active) {
            setEducatorIntel(intel);
            setRetValidation(val);
          }
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load cohort memory analytics');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else {
      Promise.all([api.memory(), api.retentionProfile(), api.retentionValidate()])
        .then(([mem, ret, val]) => {
          if (active) {
            setData(mem);
            setRetention(ret);
            setRetValidation(val);
            setSelectedConcepts((ret?.estimates || []).map((e: any) => e.concept_id));
          }
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load memory intelligence');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }
    return () => {
      active = false;
    };
  }, [isEducator, currentUser.id, cohortMode, cohortUserId]);

  const toggleConcept = (cid: number) => {
    setSelectedConcepts((prev) =>
      prev.includes(cid) ? prev.filter((id) => id !== cid) : [...prev, cid]
    );
  };

  if (loading) return <LoadingState label="Loading retention estimates and forgetting curves..." />;
  if (error) return <ErrorBanner message={error} />;

  if (isEducator && educatorIntel) {
    const cm = educatorIntel.cohort_memory;
    const dist = cm.revision_urgency_distribution;
    return (
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-4">
          <StatCard label="High Urgency Pairs" value={dist.high} hint="Estimated R(t) < 55%" accent="blue" />
          <StatCard label="Moderate Urgency" value={dist.moderate} hint="Estimated R(t) 55%–70%" accent="violet" />
          <StatCard label="Low Urgency" value={dist.low} hint="Estimated R(t) >= 70%" accent="emerald" />
          <StatCard
            label="Recorded Revisions"
            value={cm.recorded_revision_activities_count}
            hint="Persisted RevisionActivity rows"
            accent="slate"
          />
        </div>

        <Panel
          title="Cohort Concept-Wise Retention Estimates"
          subtitle={cm.disclaimer}
          action={<Badge tone="amber">Heuristic Prior · Unvalidated</Badge>}
        >
          {cm.concept_retention_summary.length === 0 ? (
            <EmptyState
              title="No cohort retention estimates yet"
              description="Retention estimates appear once learners practice concepts."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2.5 pr-4">Concept</th>
                    <th className="py-2.5 pr-4">Learners</th>
                    <th className="py-2.5 pr-4">Mean Est. R(t)</th>
                    <th className="py-2.5 pr-4">Mean Elapsed</th>
                    <th className="py-2.5 pr-4">Weak (&lt;70%)</th>
                    <th className="py-2.5">Urgency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 text-slate-200">
                  {cm.concept_retention_summary.map((row: any) => (
                    <tr key={row.concept_id}>
                      <td className="py-3 pr-4 font-medium">{row.concept_name}</td>
                      <td className="py-3 pr-4">{row.learners_count}</td>
                      <td className="py-3 pr-4">{Math.round(row.mean_estimated_retention * 100)}%</td>
                      <td className="py-3 pr-4">{row.mean_elapsed_hours}h</td>
                      <td className="py-3 pr-4">{row.weak_retention_learners} learner(s)</td>
                      <td className="py-3">
                        <Badge tone={row.revision_urgency === 'high' ? 'rose' : row.revision_urgency === 'moderate' ? 'amber' : 'emerald'}>
                          {row.revision_urgency}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        {retValidation && (
          <Panel
            title="Delayed-Retest Retention Validation"
            subtitle={retValidation.notes}
            action={<Badge tone="amber">{retValidation.status}</Badge>}
          >
            <div className="grid gap-4 sm:grid-cols-3 text-xs">
              <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                <span className="text-slate-400">Delayed Pairs (&gt;=1h)</span>
                <p className="mt-1 text-lg font-semibold text-slate-100">{retValidation.sample_size}</p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                <span className="text-slate-400">MAE (Heuristic Prior)</span>
                <p className="mt-1 text-lg font-semibold text-slate-100">{retValidation.mae ?? 'N/A'}</p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                <span className="text-slate-400">Parameters Fitted</span>
                <p className="mt-1 text-lg font-semibold text-amber-300">{String(retValidation.parameters_fitted)}</p>
              </div>
            </div>
          </Panel>
        )}
      </div>
    );
  }

  if (!data) return null;

  const visibleEstimates = (retention?.estimates || []).filter((e: any) =>
    selectedConcepts.includes(e.concept_id)
  );

  return (
    <div className="space-y-6">
      <Panel
        title="Interactive Forgetting Curves & Retention Trajectories"
        subtitle={retention?.disclaimer || data.note}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={maxHours}
              onChange={(e) => setMaxHours(Number(e.target.value))}
              className="rounded-lg border border-slate-700 bg-[#060b18] px-2.5 py-1 text-xs text-slate-200"
            >
              <option value={24}>Horizon: 24h</option>
              <option value={48}>Horizon: 48h</option>
              <option value={72}>Horizon: 72h</option>
              <option value={168}>Horizon: 7 days (168h)</option>
            </select>
            <Badge tone="amber">{retention?.formula || 'R(t) = M0 * exp(-λt)'} · Unvalidated</Badge>
          </div>
        }
      >
        {!retention || retention.estimates.length === 0 ? (
          <EmptyState
            title="No retention estimates available yet"
            description="Complete at least one practice attempt in Adaptive Learning Studio to initialize concept retention curves."
          />
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap gap-2">
              {retention.estimates.map((est: any) => {
                const active = selectedConcepts.includes(est.concept_id);
                return (
                  <button
                    key={est.concept_id}
                    type="button"
                    onClick={() => toggleConcept(est.concept_id)}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                      active
                        ? 'border-blue-500/50 bg-blue-500/15 text-blue-200'
                        : 'border-slate-800 bg-[#070c1b] text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {est.concept_name} ({Math.round(est.estimated_retention * 100)}%)
                  </button>
                );
              })}
            </div>

            <ForgettingCurvesChart estimates={visibleEstimates} maxHours={maxHours} />

            <div className="grid gap-3 md:grid-cols-2">
              {visibleEstimates.map((est: any) => (
                <div key={est.concept_id} className="rounded-xl border border-slate-800 bg-[#070c1b] p-3.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="font-semibold text-slate-100">{est.concept_name}</h4>
                    <Badge tone={est.revision_urgency === 'high' ? 'rose' : est.revision_urgency === 'moderate' ? 'amber' : 'emerald'}>
                      Urgency: {est.revision_urgency}
                    </Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">
                    M0: {Math.round(est.m0 * 100)}% · λ={est.decay_lambda}/hr · Elapsed: {est.elapsed_hours}h · Next
                    revision:{' '}
                    {est.hours_until_threshold === 0
                      ? 'Immediate'
                      : new Date(est.suggested_next_revision_at).toLocaleDateString()}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}
      </Panel>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Explainable Revision Queue" subtitle="Concepts with empirical accuracy below 80%">
          {data.revision_queue.length === 0 ? (
            <EmptyState
              title="No revision triggers currently flagged"
              description="Concepts with empirical accuracy below 80% appear here once practiced."
            />
          ) : (
            <div className="space-y-3">
              {data.revision_queue.map((item) => (
                <div
                  key={item.concept_id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-[#070c1b] p-3.5"
                >
                  <div className="flex items-start gap-2.5">
                    <Sparkles className="mt-0.5 h-4 w-4 text-violet-400" />
                    <div>
                      <h4 className="text-xs font-semibold text-slate-100">{item.concept_name}</h4>
                      <p className="mt-0.5 text-[11px] text-slate-400">{item.reason}</p>
                    </div>
                  </div>
                  <Badge tone="violet">Priority {Math.round(item.priority_score * 100)}</Badge>
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel title="Observed Practice Recency" subtitle="Actual timestamps of your most recent concept attempts">
          {data.concept_recency.length === 0 ? (
            <EmptyState
              title="No practice recency recorded"
              description="Start practicing in Adaptive Learning Studio to record real timestamps per concept."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Concept</th>
                    <th className="py-2 pr-3 font-medium">Attempts</th>
                    <th className="py-2 pr-3 font-medium">Acc</th>
                    <th className="py-2 font-medium">Last Practiced</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {data.concept_recency.map((row) => (
                    <tr key={row.concept_id} className="text-slate-200">
                      <td className="py-2.5 pr-3 font-medium">{row.concept_name}</td>
                      <td className="py-2.5 pr-3">{row.attempts_count}</td>
                      <td className="py-2.5 pr-3">{Math.round(row.accuracy_rate * 100)}%</td>
                      <td className="py-2.5 text-slate-400">
                        <span className="inline-flex items-center gap-1">
                          <CalendarClock className="h-3 w-3" />
                          {new Date(row.last_practiced_at).toLocaleDateString()}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
