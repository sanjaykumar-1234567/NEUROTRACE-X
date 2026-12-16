import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { normalizeProportion } from '../../utils/format';

export interface BarDatum {
  label: string;
  value: number | null;
  countLabel: string;
}

const TOOLTIP_STYLE = {
  backgroundColor: '#0a1022',
  border: '1px solid #1e293b',
  borderRadius: '0.5rem',
  fontSize: '12px',
  color: '#e2e8f0',
};

const AXIS_TICK = { fill: '#94a3b8', fontSize: 11 };

export function HorizontalBarChart({
  data,
  emptyLabel = 'No recorded attempts yet.',
}: {
  data: BarDatum[];
  emptyLabel?: string;
}) {
  const hasAny = data.some((d) => d.value !== null);
  if (!hasAny) {
    return (
      <div className="rounded-lg border border-dashed border-slate-800 bg-[#070c1b] p-6 text-center text-xs text-slate-400">
        {emptyLabel}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {data.map((item) => {
        const prop = normalizeProportion(item.value);
        const pct = prop !== null ? Math.round(prop * 100) : null;
        return (
          <div key={item.label} className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-200">{item.label}</span>
              <span className="text-slate-400">
                {pct !== null ? `${pct}%` : 'Unpracticed'} · {item.countLabel}
              </span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800/80">
              {pct !== null && (
                <div
                  className="h-full rounded-full bg-gradient-to-r from-blue-500 to-violet-500 transition-all duration-300"
                  style={{ width: `${Math.max(pct, 3)}%` }}
                />
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function BktProgressionChart({
  snapshots,
}: {
  snapshots: Array<{
    attempts_count: number;
    bkt_posterior?: number;
    mastery_score?: number;
    empirical_accuracy?: number;
    accuracy_rate?: number;
    concept_name?: string;
  }>;
}) {
  if (!snapshots || snapshots.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-800 bg-[#070c1b] p-6 text-center text-xs text-slate-400">
        No BKT progression snapshots available yet.
      </div>
    );
  }

  const chartData = snapshots
    .slice()
    .sort((a, b) => a.attempts_count - b.attempts_count)
    .map((s) => ({
      step: `#${s.attempts_count}`,
      bkt: Math.round(((s.bkt_posterior ?? s.mastery_score ?? 0) as number) * 100),
      empirical: Math.round(((s.empirical_accuracy ?? s.accuracy_rate ?? 0) as number) * 100),
    }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartData} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="step" tick={AXIS_TICK} />
          <YAxis domain={[0, 100]} tick={AXIS_TICK} unit="%" />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Legend wrapperStyle={{ fontSize: '11px' }} />
          <Line
            type="monotone"
            dataKey="bkt"
            name="BKT Posterior P(L)"
            stroke="#8b5cf6"
            strokeWidth={2.5}
            dot={{ r: 3.5, fill: '#8b5cf6' }}
          />
          <Line
            type="monotone"
            dataKey="empirical"
            name="Empirical Accuracy"
            stroke="#3b82f6"
            strokeWidth={2}
            strokeDasharray="4 4"
            dot={{ r: 3, fill: '#3b82f6' }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function ConceptComparisonBarChart({
  data,
}: {
  data: Array<{ name: string; bktPct: number | null; empiricalPct: number | null }>;
}) {
  const valid = data.filter((d) => d.empiricalPct !== null || d.bktPct !== null);
  if (valid.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-800 bg-[#070c1b] p-6 text-center text-xs text-slate-400">
        Practice at least one concept to compare BKT posterior mastery against empirical accuracy.
      </div>
    );
  }

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={valid} margin={{ top: 8, right: 12, left: -12, bottom: 18 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 10 }} interval={0} angle={-15} textAnchor="end" />
          <YAxis domain={[0, 100]} tick={AXIS_TICK} unit="%" />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Legend wrapperStyle={{ fontSize: '11px' }} />
          <Bar dataKey="bktPct" name="BKT Posterior P(L) %" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
          <Bar dataKey="empiricalPct" name="Empirical Accuracy %" fill="#3b82f6" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

const SERIES_COLORS = ['#3b82f6', '#8b5cf6', '#10b981', '#f59e0b', '#ec4899'];

export function ForgettingCurvesChart({
  estimates,
  maxHours = 168,
}: {
  estimates: Array<{
    concept_id: number;
    concept_name: string;
    forgetting_curve: Array<{ hours: number; retention: number }>;
  }>;
  maxHours?: number;
}) {
  if (!estimates || estimates.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-800 bg-[#070c1b] p-6 text-center text-xs text-slate-400">
        No retention curves available yet.
      </div>
    );
  }

  const hoursList = estimates[0].forgetting_curve
    .map((p) => p.hours)
    .filter((h) => h <= maxHours);

  const merged = hoursList.map((h) => {
    const row: Record<string, number | string> = { hour: `${h}h` };
    for (const est of estimates) {
      const pt = est.forgetting_curve.find((p) => p.hours === h);
      if (pt) row[est.concept_name] = Math.round(pt.retention * 100);
    }
    return row;
  });

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={merged} margin={{ top: 10, right: 16, left: -10, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="hour" tick={AXIS_TICK} />
          <YAxis domain={[0, 100]} tick={AXIS_TICK} unit="%" />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Legend wrapperStyle={{ fontSize: '11px' }} />
          <ReferenceLine y={70} stroke="#f59e0b" strokeDasharray="4 4" label={{ value: '70% Target', fill: '#f59e0b', fontSize: 10 }} />
          {estimates.map((est, idx) => (
            <Line
              key={est.concept_id}
              type="monotone"
              dataKey={est.concept_name}
              stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
              strokeWidth={2}
              dot={{ r: 3 }}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function CalibrationChart({
  buckets,
}: {
  buckets: Array<{ confidence_level: number; count: number; actual_accuracy?: number; observed_accuracy?: number }>;
}) {
  if (!buckets || buckets.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-800 bg-[#070c1b] p-6 text-center text-xs text-slate-400">
        Submit at least one question with a pre-answer confidence rating to view calibration.
      </div>
    );
  }

  const data = buckets.map((b) => ({
    label: `Conf ${b.confidence_level}/5`,
    expected: Math.round((b.confidence_level / 5) * 100),
    observed: Math.round(((b.actual_accuracy ?? b.observed_accuracy ?? 0) as number) * 100),
    count: b.count,
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="label" tick={AXIS_TICK} />
          <YAxis domain={[0, 100]} tick={AXIS_TICK} unit="%" />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Legend wrapperStyle={{ fontSize: '11px' }} />
          <Line type="monotone" dataKey="observed" name="Observed Accuracy %" stroke="#3b82f6" strokeWidth={2.5} dot={{ r: 4 }} />
          <Line type="monotone" dataKey="expected" name="Nominal Confidence %" stroke="#8b5cf6" strokeDasharray="4 4" strokeWidth={2} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function BehaviourScatterChart({
  points,
}: {
  points: Array<{
    session_id: number;
    cluster_id: number;
    cluster_label: string;
    accuracy: number;
    mean_response_sec: number;
    hints_per_attempt: number;
  }>;
}) {
  if (!points || points.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-800 bg-[#070c1b] p-6 text-center text-xs text-slate-400">
        Insufficient session points to render behaviour scatter plot.
      </div>
    );
  }

  const formatted = points.map((p) => ({
    ...p,
    accuracyPct: Math.round(p.accuracy * 100),
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 10, right: 16, left: -10, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis type="number" dataKey="mean_response_sec" name="Mean Response (s)" unit="s" tick={AXIS_TICK} />
          <YAxis type="number" dataKey="accuracyPct" name="Accuracy" unit="%" domain={[0, 100]} tick={AXIS_TICK} />
          <Tooltip cursor={{ strokeDasharray: '3 3' }} contentStyle={TOOLTIP_STYLE} />
          <Scatter name="Sessions" data={formatted}>
            {formatted.map((entry) => (
              <Cell key={entry.session_id} fill={SERIES_COLORS[entry.cluster_id % SERIES_COLORS.length]} />
            ))}
          </Scatter>
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
}

export function RocCurveChart({
  points,
}: {
  points: Array<{ fpr: number; tpr: number; threshold: number }>;
}) {
  if (!points || points.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-800 bg-[#070c1b] p-6 text-center text-xs text-slate-400">
        ROC curve requires both positive and negative outcomes in the evaluation split.
      </div>
    );
  }

  const sorted = points.slice().sort((a, b) => a.fpr - b.fpr);
  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={sorted} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="fpr" type="number" domain={[0, 1]} tick={AXIS_TICK} name="FPR" />
          <YAxis domain={[0, 1]} tick={AXIS_TICK} name="TPR" />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Area type="monotone" dataKey="tpr" name="TPR (Recall)" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.18} strokeWidth={2} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function ConfusionMatrixCard({
  cm,
}: {
  cm?: { tp: number; fp: number; tn: number; fn: number } | null;
}) {
  if (!cm) return null;
  return (
    <div className="grid grid-cols-2 gap-2 text-center text-xs">
      <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-2.5">
        <div className="text-[10px] text-emerald-300">True Positive</div>
        <div className="mt-0.5 text-base font-bold text-emerald-200">{cm.tp}</div>
      </div>
      <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5">
        <div className="text-[10px] text-rose-300">False Positive</div>
        <div className="mt-0.5 text-base font-bold text-rose-200">{cm.fp}</div>
      </div>
      <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5">
        <div className="text-[10px] text-amber-300">False Negative</div>
        <div className="mt-0.5 text-base font-bold text-amber-200">{cm.fn}</div>
      </div>
      <div className="rounded-lg border border-blue-500/30 bg-blue-500/10 p-2.5">
        <div className="text-[10px] text-blue-300">True Negative</div>
        <div className="mt-0.5 text-base font-bold text-blue-200">{cm.tn}</div>
      </div>
    </div>
  );
}

export function WhatIfTrajectoryChart({
  primary,
  comparison,
}: {
  primary: Array<{ day: number; projected_bkt_mastery: number; projected_retention: number }>;
  comparison?: Array<{ day: number; projected_bkt_mastery: number; projected_retention: number }> | null;
}) {
  if (!primary || primary.length === 0) return null;

  const data = primary.map((p, idx) => ({
    day: `Day ${p.day}`,
    bktA: Math.round(p.projected_bkt_mastery * 100),
    retA: Math.round(p.projected_retention * 100),
    bktB: comparison?.[idx] ? Math.round(comparison[idx].projected_bkt_mastery * 100) : undefined,
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="day" tick={AXIS_TICK} />
          <YAxis domain={[0, 100]} tick={AXIS_TICK} unit="%" />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Legend wrapperStyle={{ fontSize: '11px' }} />
          <Line type="monotone" dataKey="bktA" name="Scenario A: Projected BKT %" stroke="#8b5cf6" strokeWidth={2.5} />
          <Line type="monotone" dataKey="retA" name="Scenario A: Retention %" stroke="#3b82f6" strokeWidth={2} strokeDasharray="4 4" />
          {comparison && (
            <Line type="monotone" dataKey="bktB" name="Scenario B: Projected BKT %" stroke="#10b981" strokeWidth={2.5} />
          )}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function KnowledgeStateRadarChart({
  dimensions,
}: {
  dimensions: Array<{ dimension: string; score: number | null; evidence_count: number; status: string }>;
}) {
  const hasAny = dimensions.some((d) => d.score !== null);
  if (!hasAny) {
    return (
      <div className="rounded-lg border border-dashed border-slate-800 bg-[#070c1b] p-6 text-center text-xs text-slate-400">
        Complete activities across studios to populate the 7-dimension Knowledge State Radar.
      </div>
    );
  }

  const data = dimensions.map((d) => ({
    subject: d.dimension.split(' (')[0].replace(' Performance', ''),
    score: d.score !== null ? Math.round(d.score * 100) : 0,
    status: d.status,
  }));

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={data} outerRadius="72%">
          <PolarGrid stroke="#1e293b" />
          <PolarAngleAxis dataKey="subject" tick={{ fill: '#94a3b8', fontSize: 10 }} />
          <PolarRadiusAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 9 }} />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Radar
            name="Dimension Score %"
            dataKey="score"
            stroke="#8b5cf6"
            fill="#8b5cf6"
            fillOpacity={0.28}
          />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}
