import { useEffect, useState } from 'react';
import { Flame, HelpCircle, MousePointerClick, RotateCcw } from 'lucide-react';
import { api } from '../services/api';
import type { BehaviourAnalytics, User } from '../types/api';
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel, StatCard } from '../components/ui/Card';
import { BehaviourScatterChart, CalibrationChart } from '../components/ui/Charts';

export function LearningBehaviourLab({
  currentUser,
  cohortMode = 'real',
  cohortUserId,
}: {
  currentUser: User;
  cohortMode?: 'real' | 'synthetic';
  cohortUserId?: number;
}) {
  const isEducator = currentUser.role === 'educator';
  const [data, setData] = useState<BehaviourAnalytics | null>(null);
  const [educatorIntel, setEducatorIntel] = useState<any | null>(null);
  const [calibration, setCalibration] = useState<any | null>(null);
  const [friction, setFriction] = useState<any | null>(null);
  const [clusters, setClusters] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    if (cohortMode === 'synthetic') {
      const uid = cohortUserId;
      Promise.all([
        api.behaviourClusters(uid ? 'self' : 'cohort', 'synthetic', uid),
        uid ? api.confidenceCalibration(uid) : api.syntheticCohortAggregate(),
        uid ? api.learningFriction(uid) : Promise.resolve(null),
      ])
        .then(([clu, calOrAgg, fri]) => {
          if (!active) return;
          setClusters(clu);
          if (uid) {
            setCalibration(calOrAgg);
            setFriction(fri);
          } else {
            setData({
              total_sessions: calOrAgg?.sessions_count || 0,
              mean_response_duration_ms: null,
              hint_usage_count: 0,
              retry_count: 0,
              answer_change_count: 0,
              confidence_calibration: (calOrAgg?.confidence_vs_accuracy || []).map((b: any) => ({
                confidence_level: b.confidence,
                count: b.count,
                actual_accuracy: b.observed_pct / 100,
              })),
            } as any);
            setCalibration({
              status: 'evaluated',
              sample_size: calOrAgg?.attempts_count || 0,
              brier_score: null,
              bias_label: 'Cohort-wide synthetic distribution',
              reliability_diagram: (calOrAgg?.confidence_vs_accuracy || []).map((b: any) => ({
                confidence_level: b.confidence,
                count: b.count,
                observed_accuracy: b.observed_pct / 100,
              })),
            });
          }
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load synthetic behaviour lab');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else if (isEducator) {
      Promise.all([api.educatorIntelligence('real'), api.behaviourClusters('cohort', 'real')])
        .then(([intel, clu]) => {
          if (active) {
            setEducatorIntel(intel);
            setClusters(clu);
          }
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load cohort behaviour analytics');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else {
      Promise.all([
        api.behaviour(),
        api.confidenceCalibration(),
        api.learningFriction(),
        api.behaviourClusters('self'),
      ])
        .then(([beh, cal, fri, clu]) => {
          if (active) {
            setData(beh);
            setCalibration(cal);
            setFriction(fri);
            setClusters(clu);
          }
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load behaviour lab');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }
    return () => {
      active = false;
    };
  }, [isEducator, currentUser.id, cohortMode, cohortUserId]);

  if (loading) return <LoadingState label="Loading K-Means clusters, calibration, and friction analysis..." />;
  if (error) return <ErrorBanner message={error} />;

  if (isEducator && educatorIntel) {
    const cb = educatorIntel.cohort_behaviour;
    const cal = cb.confidence_calibration;
    return (
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Cohort Mean Latency"
            value={cb.mean_response_ms !== null ? `${(cb.mean_response_ms / 1000).toFixed(1)}s` : 'No data'}
            hint={`${educatorIntel.cohort_summary.total_attempts} learner attempt(s)`}
            accent="blue"
            icon={<MousePointerClick className="h-5 w-5" />}
          />
          <StatCard
            label="Cohort Hints Used"
            value={cb.total_hints}
            hint="Across all learner attempts"
            accent="violet"
            icon={<HelpCircle className="h-5 w-5" />}
          />
          <StatCard
            label="Cohort Retries"
            value={cb.total_retries}
            hint="Observed retry count"
            accent="slate"
            icon={<RotateCcw className="h-5 w-5" />}
          />
          <StatCard
            label="Repeated Difficulty"
            value={cb.learners_with_repeated_difficulty.length}
            hint="Learners with elevated friction/errors"
            accent="emerald"
            icon={<Flame className="h-5 w-5" />}
          />
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <Panel
            title="Cohort Confidence Calibration"
            subtitle={`Sample size: ${cal.sample_size} rated attempt(s) · Self-reported pre-answer confidence vs correctness`}
            action={
              <div className="flex gap-2">
                {cal.brier_score !== null && <Badge tone="blue">Brier: {cal.brier_score}</Badge>}
                <Badge tone="violet">{cal.bias_label}</Badge>
              </div>
            }
          >
            <CalibrationChart buckets={cal.reliability_diagram} />
          </Panel>

          <Panel title="Behavioural Indicators by Concept" subtitle={cb.disclaimer}>
            {cb.concept_behaviour.length === 0 ? (
              <EmptyState title="No cohort behaviour data yet" description="Indicators appear once learners submit attempts." />
            ) : (
              <div className="max-h-72 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Concept</th>
                      <th className="py-2 pr-3">Attempts</th>
                      <th className="py-2 pr-3">Mean RT</th>
                      <th className="py-2 pr-3">Hints/Att</th>
                      <th className="py-2">Error Rate</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 text-slate-200">
                    {cb.concept_behaviour.map((row: any) => (
                      <tr key={row.concept_id}>
                        <td className="py-2.5 pr-3 font-medium">{row.concept_name}</td>
                        <td className="py-2.5 pr-3">{row.attempts_count}</td>
                        <td className="py-2.5 pr-3">{(row.mean_response_ms / 1000).toFixed(1)}s</td>
                        <td className="py-2.5 pr-3">{row.hints_per_attempt}</td>
                        <td className="py-2.5">{Math.round(row.error_rate * 100)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>

        <Panel
          title="Cohort K-Means Session Behaviour Clustering"
          subtitle={clusters?.disclaimer || 'Observed interaction patterns across cohort sessions'}
          action={
            <Badge tone={clusters?.status === 'trained' ? 'emerald' : 'amber'}>
              {clusters?.status === 'trained'
                ? `k=${clusters.selected_k} · Silhouette=${clusters.silhouette_score}`
                : clusters?.status || 'insufficient_data'}
            </Badge>
          }
        >
          {clusters?.status !== 'trained' ? (
            <EmptyState
              title="Insufficient cohort sessions for K-Means clustering"
              description={clusters?.notes || 'At least 6 non-empty sessions are required.'}
            />
          ) : (
            <div className="space-y-5">
              <BehaviourScatterChart points={clusters.session_points || []} />
              <div className="grid gap-4 md:grid-cols-3">
                {clusters.clusters.map((c: any) => (
                  <div key={c.cluster_id} className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
                    <div className="flex items-center justify-between">
                      <h4 className="font-semibold text-slate-100">{c.label}</h4>
                      <Badge tone="blue">{c.session_count} session(s)</Badge>
                    </div>
                    <ul className="mt-3 space-y-1 text-slate-300">
                      <li>Mean Accuracy: {Math.round(c.mean_accuracy * 100)}%</li>
                      <li>Mean Response Time: {c.mean_response_sec}s</li>
                      <li>Hints / Attempt: {c.mean_hints_per_attempt}</li>
                      <li>Retries / Attempt: {c.mean_retries_per_attempt}</li>
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Panel>
      </div>
    );
  }

  if (!data) return null;

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Interaction Events"
          value={data.total_events}
          hint={`${data.total_attempts} submitted attempts`}
          accent="blue"
          icon={<MousePointerClick className="h-5 w-5" />}
        />
        <StatCard
          label="Hint Requests"
          value={data.hint_events_count}
          hint="Logged via /api/events/hint"
          accent="violet"
          icon={<HelpCircle className="h-5 w-5" />}
        />
        <StatCard
          label="Retries & Changes"
          value={data.retry_events_count}
          hint="Logged via /api/events/retry"
          accent="slate"
          icon={<RotateCcw className="h-5 w-5" />}
        />
        <StatCard
          label="Learning Friction"
          value={
            friction?.overall_friction_score !== null && friction?.overall_friction_score !== undefined
              ? `${friction.overall_friction_score}/100`
              : 'No data'
          }
          hint="Traceable event-based score"
          accent="emerald"
          icon={<Flame className="h-5 w-5" />}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel
          title="Metacognitive Confidence Calibration"
          subtitle={calibration?.disclaimer || 'Self-reported pre-answer confidence vs correctness'}
          action={
            <div className="flex items-center gap-2">
              {calibration?.brier_score !== null && calibration?.brier_score !== undefined && (
                <Badge tone="blue">Brier: {calibration.brier_score}</Badge>
              )}
              <Badge tone="violet">{calibration?.bias_label || 'insufficient_data'}</Badge>
            </div>
          }
        >
          <CalibrationChart buckets={data.confidence_calibration} />
        </Panel>

        <Panel
          title="Explainable Learning Friction"
          subtitle={friction?.note || 'Traceable indicators from actual interaction events'}
        >
          {!friction || friction.concept_friction.length === 0 ? (
            <EmptyState
              title="No friction indicators yet"
              description="Practice questions in Adaptive Learning Studio to observe hint, retry, latency, and error patterns."
            />
          ) : (
            <div className="max-h-72 space-y-2.5 overflow-y-auto pr-1">
              {friction.concept_friction.map((item: any) => (
                <div
                  key={item.concept_id}
                  className="rounded-lg border border-slate-800 bg-[#070c1b] p-3 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-200">{item.concept_name}</span>
                    <Badge tone={item.friction_score >= 50 ? 'rose' : item.friction_score >= 25 ? 'amber' : 'emerald'}>
                      Friction {item.friction_score}/100
                    </Badge>
                  </div>
                  <ul className="mt-1.5 space-y-0.5 text-[11px] text-slate-400">
                    {item.reasons.map((r: string) => (
                      <li key={r}>• {r}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>

      {/* K-Means Behaviour Clustering */}
      <Panel
        title="K-Means Session Behaviour Clustering"
        subtitle={clusters?.disclaimer || 'Observed interaction patterns across sessions'}
        action={
          <Badge tone={clusters?.status === 'trained' ? 'emerald' : 'amber'}>
            {clusters?.status === 'trained'
              ? `k=${clusters.selected_k} · Silhouette=${clusters.silhouette_score}`
              : clusters?.status || 'insufficient_data'}
          </Badge>
        }
      >
        {clusters?.status !== 'trained' ? (
          <EmptyState
            title="Insufficient sessions for K-Means clustering"
            description={
              clusters?.notes ||
              'At least 6 non-empty practice sessions are required to fit K-Means session clusters.'
            }
          />
        ) : (
          <div className="space-y-5">
            <BehaviourScatterChart points={clusters.session_points || []} />
            <div className="grid gap-4 md:grid-cols-3">
              {clusters.clusters.map((c: any) => (
                <div key={c.cluster_id} className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <h4 className="font-semibold text-slate-100">{c.label}</h4>
                    <Badge tone="blue">{c.session_count} session(s)</Badge>
                  </div>
                  <ul className="mt-3 space-y-1 text-slate-300">
                    <li>Mean Accuracy: {Math.round(c.mean_accuracy * 100)}%</li>
                    <li>Mean Response Time: {c.mean_response_sec}s</li>
                    <li>Hints / Attempt: {c.mean_hints_per_attempt}</li>
                    <li>Retries / Attempt: {c.mean_retries_per_attempt}</li>
                    <li>Answer Change Rate: {Math.round(c.mean_answer_change_rate * 100)}%</li>
                  </ul>
                </div>
              ))}
            </div>
          </div>
        )}
      </Panel>
    </div>
  );
}
