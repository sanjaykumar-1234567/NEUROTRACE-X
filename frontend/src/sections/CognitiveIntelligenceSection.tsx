import { useEffect, useMemo, useState } from 'react';
import { Bug, Layers, Search, ShieldCheck } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import type { User } from '../types/api';
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel } from '../components/ui/Card';

export function CognitiveIntelligenceSection({
  currentUser,
  cohortMode = 'real',
  cohortUserId,
}: {
  currentUser: User;
  cohortMode?: 'real' | 'synthetic';
  cohortUserId?: number;
}) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [debuggerData, setDebuggerData] = useState<any | null>(null);
  const [integrityData, setIntegrityData] = useState<any | null>(null);
  const [cognitiveProfile, setCognitiveProfile] = useState<any | null>(null);
  const [evidenceList, setEvidenceList] = useState<any[]>([]);
  const [lineageData, setLineageData] = useState<any | null>(null);
  const [xaiData, setXaiData] = useState<any | null>(null);
  const [sourceFilter, setSourceFilter] = useState<string>('all');
  const [selectedHypothesis, setSelectedHypothesis] = useState<any | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    const targetUid = cohortUserId;
    const cohortParam = cohortMode === 'synthetic' && !cohortUserId ? 'synthetic' : undefined;
    Promise.all([
      api.activeDebugger(targetUid),
      api.masteryIntegrity(targetUid),
      api.cognitiveMisconceptions(targetUid),
      api.cognitiveEvidenceList(targetUid, cohortParam, 200),
      api.evidenceLineage(targetUid),
      api.xaiExplain(targetUid),
    ])
      .then(([dbg, integ, prof, evRows, lin, xai]) => {
        if (cancelled) return;
        setDebuggerData(dbg);
        setIntegrityData(integ);
        setCognitiveProfile(prof);
        setLineageData(lin);
        setXaiData(xai);
        const mappedEvidence = (evRows || []).map((e: any) => ({
          id: e.id,
          source_type: e.evidence_type || e.source_provenance || 'evidence',
          concept_name: e.concept_name || `Concept ${e.concept_id}`,
          concept_id: e.concept_id,
          score: e.is_correct === null || e.is_correct === undefined ? null : e.is_correct ? 1 : 0,
          summary: e.summary || e.evidence_type,
          created_at: e.created_at,
        }));
        setEvidenceList(mappedEvidence);
        const hyps = dbg?.hypotheses || prof?.diagnoses || [];
        if (hyps.length > 0) setSelectedHypothesis(hyps[0]);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load cognitive intelligence');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [currentUser.id, cohortMode, cohortUserId]);

  const evidenceBySource = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const ev of evidenceList) {
      const k = ev.source_type || 'unknown';
      counts[k] = (counts[k] || 0) + 1;
    }
    return Object.entries(counts).map(([source, count]) => ({ source, count }));
  }, [evidenceList]);

  const filteredEvidence = useMemo(() => {
    if (sourceFilter === 'all') return evidenceList;
    return evidenceList.filter((e) => e.source_type === sourceFilter);
  }, [evidenceList, sourceFilter]);

  const integrityRadarData = useMemo(() => {
    const dims = integrityData?.dimensions;
    if (Array.isArray(dims)) {
      return dims.map((d: any) => ({
        dimension: String(d.label || d.dimension || '').replace(/_/g, ' '),
        score: typeof d.score === 'number' ? Number((d.score * 100).toFixed(1)) : 0,
      }));
    }
    return Object.entries(dims || {}).map(([k, v]) => ({
      dimension: k.replace(/_/g, ' '),
      score: typeof v === 'number' ? Number((v * 100).toFixed(1)) : 0,
    }));
  }, [integrityData]);

  if (loading) return <LoadingState label="Loading Cognitive Intelligence & Misconception Engine..." />;

  const hypotheses = debuggerData?.hypotheses || [];
  const misconceptions = cognitiveProfile?.diagnoses || cognitiveProfile?.misconceptions || [];
  const integrityScore =
    integrityData?.overall_integrity_score ??
    (integrityData?.tested_dimensions_count !== undefined
      ? integrityData.tested_dimensions_count / 7
      : undefined);
  const entropyBits = debuggerData?.shannon_entropy_bits ?? debuggerData?.shannon_entropy;

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}

      {/* Top KPI Row */}
      <div className="grid gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-[#080e1f] p-4">
          <p className="text-[11px] text-slate-400">Mastery Integrity Index</p>
          <p className="mt-1 text-2xl font-bold text-blue-300">
            {integrityScore !== undefined
              ? `${Math.round(integrityScore * 100)}%`
              : 'N/A'}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            Status: {integrityData?.status || integrityData?.verification_status || 'provisional'}
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#080e1f] p-4">
          <p className="text-[11px] text-slate-400">Diagnostic Entropy</p>
          <p className="mt-1 text-2xl font-bold text-violet-300">
            {entropyBits !== undefined ? `${Number(entropyBits).toFixed(2)} bits` : 'N/A'}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">Uncertainty across hypotheses</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#080e1f] p-4">
          <p className="text-[11px] text-slate-400">Tracked Misconceptions</p>
          <p className="mt-1 text-2xl font-bold text-amber-300">{misconceptions.length}</p>
          <p className="mt-1 text-[11px] text-slate-500">Never confirmed from 1 weak signal</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#080e1f] p-4">
          <p className="text-[11px] text-slate-400">Persisted Evidence</p>
          <p className="mt-1 text-2xl font-bold text-emerald-300">{evidenceList.length}</p>
          <p className="mt-1 text-[11px] text-slate-500">Cross-studio cognitive records</p>
        </div>
      </div>

      {/* 7-Dimension Mastery Integrity Radar & Evidence Source Distribution */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel
          title="Seven-Dimension Mastery Integrity Index"
          subtitle="Conceptual, retention, reasoning, application, construction, calibration, and transfer"
          action={<ShieldCheck className="h-4 w-4 text-blue-400" />}
        >
          {integrityRadarData.length === 0 ? (
            <EmptyState title="No integrity dimensions computed yet" description="Complete activities across studios to populate integrity dimensions." />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={integrityRadarData}>
                  <PolarGrid stroke="#1e293b" />
                  <PolarAngleAxis dataKey="dimension" stroke="#94a3b8" fontSize={10} />
                  <PolarRadiusAxis domain={[0, 100]} stroke="#475569" fontSize={10} />
                  <Radar name="Integrity %" dataKey="score" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.3} />
                  <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>

        <Panel
          title="Cognitive Evidence Distribution by Source"
          subtitle="Unified evidence collected across practice and learning studios"
          action={<Layers className="h-4 w-4 text-violet-400" />}
        >
          {evidenceBySource.length === 0 ? (
            <EmptyState title="No cognitive evidence recorded yet" description="Complete studio experiments, teach-backs, or practice attempts." />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={evidenceBySource}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="source" stroke="#94a3b8" fontSize={10} />
                  <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                  <Bar dataKey="count" name="Evidence Records" fill="#a78bfa" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
      </div>

      {/* Active Cognitive Debugger & Competing Hypotheses */}
      <Panel
        title="Active Cognitive Debugger & Competing Misconception Hypotheses"
        subtitle="Click any hypothesis to inspect supporting vs contradicting evidence"
        action={<Bug className="h-4 w-4 text-amber-400" />}
      >
        {hypotheses.length === 0 && misconceptions.length === 0 ? (
          <EmptyState
            title="No active misconception hypotheses"
            description="Submit diagnostic answers or studio activities to generate competing hypotheses."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-2 text-xs">
            <div className="space-y-2">
              {(hypotheses.length > 0 ? hypotheses : misconceptions).map((h: any, idx: number) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setSelectedHypothesis(h)}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    selectedHypothesis === h
                      ? 'border-blue-500/50 bg-blue-500/10'
                      : 'border-slate-800 bg-[#070c1b] hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">
                      {h.label || h.misconception_code || h.hypothesis || `Hypothesis #${idx + 1}`}
                    </span>
                    <Badge tone={h.status === 'confirmed' ? 'rose' : 'amber'}>
                      {h.status || 'candidate'} · {Math.round((h.probability ?? h.posterior_probability ?? 0.3) * 100)}%
                    </Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">
                    {h.reason || h.description || h.evidence_summary || 'Tracked cognitive hypothesis.'}
                  </p>
                </button>
              ))}
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
              <h4 className="font-semibold text-slate-100">Hypothesis Inspection</h4>
              {selectedHypothesis ? (
                <div className="mt-3 space-y-2">
                  <p className="text-slate-300">
                    <strong>Target:</strong> {selectedHypothesis.label || selectedHypothesis.misconception_code}
                  </p>
                  <p className="text-slate-300">
                    <strong>Probability:</strong>{' '}
                    {Math.round((selectedHypothesis.probability ?? selectedHypothesis.posterior_probability ?? 0) * 100)}%
                  </p>
                  <p className="text-slate-400">
                    {selectedHypothesis.reason || selectedHypothesis.evidence_summary || 'Awaiting additional diagnostic evidence.'}
                  </p>
                  {debuggerData?.recommended_probe && (
                    <div className="mt-3 rounded-lg border border-blue-500/30 bg-blue-500/10 p-2.5 text-blue-200">
                      <strong>Recommended Diagnostic Probe:</strong> {debuggerData.recommended_probe.prompt || debuggerData.recommended_probe.reason}
                    </div>
                  )}
                </div>
              ) : (
                <p className="mt-2 text-slate-400">Select a hypothesis on the left to inspect its evidence.</p>
              )}
            </div>
          </div>
        )}
      </Panel>

      {/* Evidence Explorer */}
      <Panel
        title="Cognitive Evidence Explorer"
        subtitle="Filter persisted observations across studios and assessments"
        action={
          <div className="flex items-center gap-2 text-xs">
            <Search className="h-3.5 w-3.5 text-slate-400" />
            <select
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#060b18] px-2.5 py-1 text-slate-200"
            >
              <option value="all">All Sources ({evidenceList.length})</option>
              {evidenceBySource.map((s) => (
                <option key={s.source} value={s.source}>
                  {s.source} ({s.count})
                </option>
              ))}
            </select>
          </div>
        }
      >
        {filteredEvidence.length === 0 ? (
          <EmptyState title="No matching evidence records" description="Try another source filter or complete a learning studio activity." />
        ) : (
          <div className="max-h-72 overflow-x-auto text-xs">
            <table className="w-full text-left">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Source</th>
                  <th className="py-2 pr-3">Concept</th>
                  <th className="py-2 pr-3">Score / Signal</th>
                  <th className="py-2 pr-3">Summary</th>
                  <th className="py-2">Recorded</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300">
                {filteredEvidence.slice(0, 25).map((ev: any) => (
                  <tr key={ev.id}>
                    <td className="py-2 pr-3">
                      <Badge tone="blue">{ev.source_type}</Badge>
                    </td>
                    <td className="py-2 pr-3">{ev.concept_name || ev.concept_id || 'General'}</td>
                    <td className="py-2 pr-3">{ev.score !== null && ev.score !== undefined ? Number(ev.score).toFixed(2) : 'N/A'}</td>
                    <td className="py-2 pr-3 text-slate-400">{ev.summary || ev.notes || 'Recorded'}</td>
                    <td className="py-2 text-slate-500">
                      {ev.created_at ? new Date(ev.created_at).toLocaleString() : ''}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {/* Part A: Evidence-to-Intelligence Lineage */}
      {lineageData && (
        <Panel
          title="Evidence-to-Intelligence Lineage"
          subtitle={`Traceable pipeline for ${lineageData.concept_name}`}
        >
          <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6 text-xs">
            {(lineageData.stages || []).map((st: any) => (
              <div key={st.stage} className="rounded-xl border border-slate-800 bg-[#070c1b] p-3">
                <div className="font-semibold text-slate-100">{st.stage}</div>
                <div className="mt-1 text-lg font-bold text-blue-300">{st.count}</div>
                <Badge tone="slate">{st.epistemic_type}</Badge>
                <p className="mt-1 text-[10px] text-slate-400">{st.summary}</p>
              </div>
            ))}
          </div>
        </Panel>
      )}

      {/* Part B: Explainable AI Investigator */}
      {xaiData && (
        <Panel
          title={`Explainable AI Investigator · ${xaiData.concept_name}`}
          subtitle={xaiData.model_provenance?.explanation_method}
        >
          <div className="grid gap-6 lg:grid-cols-2 text-xs">
            <div className="space-y-2">
              <h4 className="font-semibold text-slate-200">Individual Evidence & Rule Attribution</h4>
              {(xaiData.individual_factors || []).map((f: any, idx: number) => (
                <div key={idx} className="rounded-lg border border-slate-800 bg-[#070c1b] p-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-100">{f.factor}</span>
                    <Badge tone={f.direction === 'positive' ? 'emerald' : 'rose'}>
                      {f.direction} ({f.contribution >= 0 ? '+' : ''}{f.contribution})
                    </Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">{f.evidence} · [{f.source_type}]</p>
                </div>
              ))}
              {(xaiData.missing_evidence_warnings || []).length > 0 && (
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-amber-200">
                  <strong>Missing Evidence Warnings:</strong>{' '}
                  {xaiData.missing_evidence_warnings.join(' ')}
                </div>
              )}
            </div>
            <div className="space-y-2">
              <h4 className="font-semibold text-slate-200">Global Benchmark Feature Importance (XGBoost Gain)</h4>
              {(xaiData.global_feature_importance || []).slice(0, 6).map((g: any) => (
                <div key={g.feature} className="flex items-center justify-between rounded border border-slate-800/80 bg-[#070c1b] px-3 py-1.5">
                  <span className="text-slate-300">{g.feature}</span>
                  <span className="font-semibold text-emerald-300">{(g.importance * 100).toFixed(1)}%</span>
                </div>
              ))}
            </div>
          </div>
        </Panel>
      )}
    </div>
  );
}
