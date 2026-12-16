import { useEffect, useState } from 'react';
import {
  Beaker,
  Bug,
  Compass,
  FolderKanban,
  GitFork,
  MessageSquare,
  Network,
  Sparkles,
} from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../services/api';
import type { Concept, User } from '../types/api';
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel, SuccessBanner } from '../components/ui/Card';
import { ConceptMapCanvas } from '../components/ui/ConceptMapCanvas';

type StudioTab =
  | 'discovery'
  | 'tutor'
  | 'teach-back'
  | 'concept-map'
  | 'debugging'
  | 'projects'
  | 'scenarios'
  | 'investigation';

const TABS: Array<{ id: StudioTab; label: string; icon: typeof Beaker }> = [
  { id: 'discovery', label: 'Discovery Lab', icon: Beaker },
  { id: 'tutor', label: 'Cognitive Tutor', icon: Sparkles },
  { id: 'teach-back', label: 'Teach-Back Lab', icon: MessageSquare },
  { id: 'concept-map', label: 'Knowledge Map', icon: Network },
  { id: 'debugging', label: 'Debugging Lab', icon: Bug },
  { id: 'projects', label: 'Projects & Missions', icon: FolderKanban },
  { id: 'scenarios', label: 'Scenario Arena', icon: GitFork },
  { id: 'investigation', label: 'Cognitive Investigation', icon: Sparkles },
];

export function ExplorationStudios({
  currentUser,
  onNavigateToSection,
}: {
  currentUser: User;
  onNavigateToSection?: (section: string) => void;
}) {
  const [activeTab, setActiveTab] = useState<StudioTab>('discovery');
  const [concepts, setConcepts] = useState<Concept[]>([]);
  const [subjects, setSubjects] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Part E: Cognitive Tutor state
  const [tutorCtx, setTutorCtx] = useState<any | null>(null);
  const [tutorConceptId, setTutorConceptId] = useState<number>(2);
  const [tutorInput, setTutorInput] = useState('');
  const [tutorHintLevel, setTutorHintLevel] = useState(1);
  const [tutorConf, setTutorConf] = useState(3);
  const [tutorAns, setTutorAns] = useState('A');
  const [tutorBusy, setTutorBusy] = useState(false);

  // Studio 1: Discovery
  const [expTemplates, setExpTemplates] = useState<any[]>([]);
  const [expSlug, setExpSlug] = useState('physics_ohms_law');
  const [expParams, setExpParams] = useState<Record<string, number>>({ voltage: 12, resistance: 6 });
  const [expPreview, setExpPreview] = useState<any | null>(null);
  const [expHypothesis, setExpHypothesis] = useState('');
  const [expPrediction, setExpPrediction] = useState<number>(2);
  const [expExplanation, setExpExplanation] = useState('');

  // Studio 2: Teach-Back
  const [tbConceptId, setTbConceptId] = useState<number>(1);
  const [tbExplanation, setTbExplanation] = useState('');
  const [tbFollowup, setTbFollowup] = useState('');
  const [tbResult, setTbResult] = useState<any | null>(null);

  // Studio 3: Concept Map
  const [mapTitle, setMapTitle] = useState('My Prerequisite Map');
  const [mapNodes, setMapNodes] = useState<Array<{ id: string; label: string }>>([
    { id: 'n1', label: 'Programming Fundamentals' },
    { id: 'n2', label: 'Arrays and Strings' },
    { id: 'n3', label: 'Searching and Sorting' },
  ]);
  const [mapEdges, setMapEdges] = useState<Array<{ from: string; to: string; label: string }>>([
    { from: 'Programming Fundamentals', to: 'Arrays and Strings', label: 'prerequisite' },
  ]);
  const [newNodeLabel, setNewNodeLabel] = useState('');
  const [edgeFrom, setEdgeFrom] = useState('Arrays and Strings');
  const [edgeTo, setEdgeTo] = useState('Searching and Sorting');
  const [mapSubject, setMapSubject] = useState('computer-science');
  const [mapIsReference, setMapIsReference] = useState(false);
  const [mapDirty, setMapDirty] = useState(false);
  const [savedMaps, setSavedMaps] = useState<any[]>([]);
  const [mapResult, setMapResult] = useState<any | null>(null);

  // Studio Histories
  const [expHistory, setExpHistory] = useState<any[]>([]);
  const [tbHistory, setTbHistory] = useState<any[]>([]);
  const [dbgHistory, setDbgHistory] = useState<any[]>([]);
  const [projHistory, setProjHistory] = useState<any[]>([]);
  const [scenHistory, setScenHistory] = useState<any[]>([]);
  const [interventionsData, setInterventionsData] = useState<any | null>(null);
  const [followupScoreInput, setFollowupScoreInput] = useState<Record<number, number>>({});

  // Studio 4: Debugging
  const [debugCases, setDebugCases] = useState<any[]>([]);
  const [debugSlug, setDebugSlug] = useState('debug_binary_search');
  const [debugErr, setDebugErr] = useState('');
  const [debugFix, setDebugFix] = useState('');
  const [debugReason, setDebugReason] = useState('');
  const [debugHintsUsed, setDebugHintsUsed] = useState(0);
  const [debugResult, setDebugResult] = useState<any | null>(null);

  // Studio 5: Projects
  const [projTemplates, setProjTemplates] = useState<any[]>([]);
  const [projSlug, setProjSlug] = useState('energy-efficient-building');
  const [projMilestones, setProjMilestones] = useState<string[]>([]);
  const [projProposal, setProjProposal] = useState('');
  const [projFinal, setProjFinal] = useState('');

  // Studio 6: Scenarios
  const [scenTemplates, setScenTemplates] = useState<any[]>([]);
  const [scenSlug, setScenSlug] = useState('server-scaling-tradeoff');
  const [scenOption, setScenOption] = useState('A');
  const [scenJustify, setScenJustify] = useState('');
  const [scenResult, setScenResult] = useState<any | null>(null);

  // Studio 7: Investigation, Integrity, Missions
  const [debuggerData, setDebuggerData] = useState<any | null>(null);
  const [integrityData, setIntegrityData] = useState<any | null>(null);
  const [missions, setMissions] = useState<any[]>([]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([
      api.listConcepts(),
      api.listSubjects(),
      api.experimentTemplates(),
      api.debuggingCases(),
      api.projectTemplates(),
      api.scenarioTemplates(),
      api.activeDebugger(),
      api.masteryIntegrity(),
      api.listMissions(),
      api.listConceptMaps(),
      api.listExperiments(),
      api.listTeachBacks(),
      api.listDebugging(),
      api.listProjects(),
      api.listScenarios(),
      api.listInterventions(),
    ])
      .then(([cList, subjs, exps, dbgs, projs, scens, dbg, integ, miss, cmaps, eh, th, dh, ph, sh, intv]) => {
        if (!active) return;
        setConcepts(cList);
        if (cList.length > 0) setTbConceptId(cList[0].id);
        setSubjects(subjs);
        setExpTemplates(exps);
        setDebugCases(dbgs);
        setProjTemplates(projs);
        setScenTemplates(scens);
        setDebuggerData(dbg);
        setIntegrityData(integ);
        setMissions(miss);
        setSavedMaps(cmaps);
        setExpHistory(eh);
        setTbHistory(th);
        setDbgHistory(dh);
        setProjHistory(ph);
        setScenHistory(sh);
        setInterventionsData(intv);
        if (cmaps.length > 0) {
          setMapResult(cmaps[0]);
          setMapTitle(cmaps[0].title);
          setMapSubject(cmaps[0].subject_slug);
          setMapNodes(cmaps[0].nodes || []);
          setMapEdges(cmaps[0].edges || []);
        }
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Failed to load exploration studios');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [currentUser.id]);

  const activeExpTemplate = expTemplates.find((t) => t.slug === expSlug) || expTemplates[0];
  const activeDebugCase = debugCases.find((c) => c.slug === debugSlug) || debugCases[0];
  const activeProjTemplate = projTemplates.find((p) => p.slug === projSlug) || projTemplates[0];
  const activeScenTemplate = scenTemplates.find((s) => s.slug === scenSlug) || scenTemplates[0];

  const handleSelectExpTemplate = (slug: string) => {
    setExpSlug(slug);
    const tpl = expTemplates.find((t) => t.slug === slug);
    if (tpl) {
      const defaults: Record<string, number> = {};
      for (const p of tpl.parameters) defaults[p.key] = p.default;
      setExpParams(defaults);
      setExpPreview(null);
    }
  };

  if (loading) return <LoadingState label="Loading NEUROTRACE X 2.0 Exploration Studios..." />;

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}
      {notice && <SuccessBanner message={notice} />}

      {/* Subject Packs Banner & Studio Navigation */}
      <Panel
        title="NEUROTRACE X 2.0 — Active Cognitive Exploration Studios"
        subtitle={`Multi-subject packs active: ${subjects.map((s) => `${s.name} (${s.concept_count})`).join(' · ')}`}
        action={<Badge tone="violet">Structured Evidence Engine</Badge>}
      >
        <div className="flex flex-wrap gap-2">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => {
                  setActiveTab(t.id);
                  setNotice(null);
                  setError(null);
                }}
                className={`inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium transition ${
                  active
                    ? 'border-blue-500/50 bg-blue-500/15 text-blue-200'
                    : 'border-slate-800 bg-[#070c1b] text-slate-400 hover:text-slate-200'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{t.label}</span>
              </button>
            );
          })}
        </div>
      </Panel>

      {/* STUDIO 1: Discovery & Experimentation */}
      {activeTab === 'discovery' && activeExpTemplate && (
        <Panel
          title={`Studio 1: ${activeExpTemplate.title}`}
          subtitle={activeExpTemplate.description}
          action={<Badge tone="blue">{activeExpTemplate.subject}</Badge>}
        >
          <div className="grid gap-6 lg:grid-cols-3 text-xs">
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-slate-400">Simulation Template</label>
                <select
                  value={expSlug}
                  onChange={(e) => handleSelectExpTemplate(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                >
                  {expTemplates.map((t) => (
                    <option key={t.slug} value={t.slug}>
                      {t.subject}: {t.title}
                    </option>
                  ))}
                </select>
              </div>
              {activeExpTemplate.parameters.map((p: any) => (
                <div key={p.key}>
                  <label className="mb-1 block text-slate-400">
                    {p.label}: {expParams[p.key] ?? p.default} {p.unit}
                  </label>
                  <input
                    type="range"
                    min={p.min}
                    max={p.max}
                    value={expParams[p.key] ?? p.default}
                    onChange={(e) =>
                      setExpParams((prev) => ({ ...prev, [p.key]: Number(e.target.value) }))
                    }
                    className="w-full"
                  />
                </div>
              ))}
              <div>
                <label className="mb-1 block text-slate-400">Hypothesis</label>
                <input
                  type="text"
                  value={expHypothesis}
                  onChange={(e) => setExpHypothesis(e.target.value)}
                  placeholder="State your prediction rationale..."
                  className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                />
              </div>
              <div>
                <label className="mb-1 block text-slate-400">{activeExpTemplate.prediction_label}</label>
                <input
                  type="number"
                  step="0.1"
                  value={expPrediction}
                  onChange={(e) => setExpPrediction(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                />
              </div>
              <div>
                <label className="mb-1 block text-slate-400">Explanation</label>
                <textarea
                  rows={2}
                  value={expExplanation}
                  onChange={(e) => setExpExplanation(e.target.value)}
                  placeholder="Why did this outcome occur?"
                  className="w-full rounded-lg border border-slate-700 bg-[#060b18] p-2 text-slate-100"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    const sim = await api.previewExperiment(expSlug, expParams);
                    setExpPreview(sim);
                  }}
                  className="flex-1 rounded-lg border border-blue-500/40 bg-blue-500/10 py-2 font-semibold text-blue-200 hover:bg-blue-500/20"
                >
                  Run Preview
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    const matchedConcept =
                      concepts.find((c) => c.slug === activeExpTemplate.concept_slug) || concepts[0];
                    const res = await api.submitExperiment({
                      concept_id: matchedConcept.id,
                      template_slug: expSlug,
                      hypothesis: expHypothesis || 'Exploratory run',
                      parameters: expParams,
                      predicted_value: expPrediction,
                      explanation_text: expExplanation,
                      conclusion: expExplanation,
                    });
                    setExpPreview(res.observed);
                    setExpHistory(await api.listExperiments());
                    setInterventionsData(await api.listInterventions());
                    setNotice(
                      `Experiment #${res.iteration_count} recorded (${Math.round(
                        res.prediction_accuracy * 100
                      )}% accuracy). ${res.cognitive_update?.change_explanation || ''}`
                    );
                  }}
                  className="flex-1 rounded-lg bg-blue-600 py-2 font-semibold text-white hover:bg-blue-500"
                >
                  Record Evidence
                </button>
              </div>
            </div>

            <div className="lg:col-span-2">
              {!expPreview ? (
                <EmptyState
                  title="Adjust parameters and run the experiment"
                  description="Predict the outcome before running to capture structured scientific inquiry evidence."
                />
              ) : (
                <div className="space-y-4">
                  <div className="flex flex-wrap gap-3">
                    {Object.entries(expPreview.metrics).map(([k, v]) => (
                      <div key={k} className="rounded-lg border border-slate-800 bg-[#070c1b] px-3 py-2">
                        <div className="text-[10px] uppercase text-slate-400">{k.replace(/_/g, ' ')}</div>
                        <div className="text-sm font-semibold text-blue-300">{String(v)}</div>
                      </div>
                    ))}
                  </div>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={expPreview.series}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="x" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                        <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                        <Tooltip contentStyle={{ backgroundColor: '#0a1022', border: '1px solid #1e293b' }} />
                        <Line type="monotone" dataKey="y" name={expPreview.y_label} stroke="#3b82f6" strokeWidth={2.5} />
                        {expPreview.series[0]?.y2 !== undefined && (
                          <Line type="monotone" dataKey="y2" name="Insertion Sort" stroke="#8b5cf6" strokeWidth={2} />
                        )}
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
            </div>
          </div>
          <div className="mt-5 border-t border-slate-800 pt-4 text-xs">
            <div className="mb-2 font-semibold text-slate-300">Experiment History ({expHistory.length})</div>
            {expHistory.length === 0 ? (
              <p className="text-slate-500">No experiments recorded yet.</p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-3">
                {expHistory.slice(0, 6).map((e) => (
                  <div key={e.id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-2.5">
                    <div className="font-medium text-slate-200">{e.template_slug}</div>
                    <div className="text-[11px] text-slate-400">
                      Accuracy: {Math.round(e.prediction_accuracy * 100)}% · Iter #{e.iteration_count}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Panel>
      )}

      {/* STUDIO 2: Reasoning & Teach-Back */}
      {activeTab === 'teach-back' && (
        <Panel
          title="Studio 2: Reasoning & Socratic Teach-Back Lab"
          subtitle="Explain a concept in your own words; the AI learner checks rubric coverage and asks targeted follow-ups."
        >
          <div className="grid gap-6 lg:grid-cols-2 text-xs">
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-slate-400">Concept to Teach</label>
                <select
                  value={tbConceptId}
                  onChange={(e) => setTbConceptId(Number(e.target.value))}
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
                <label className="mb-1 block text-slate-400">Your Explanation</label>
                <textarea
                  rows={4}
                  value={tbExplanation}
                  onChange={(e) => setTbExplanation(e.target.value)}
                  placeholder="Teach the concept clearly, including invariants, tradeoffs, and edge cases..."
                  className="w-full rounded-lg border border-slate-700 bg-[#060b18] p-2.5 text-slate-100"
                />
              </div>
              {tbResult && (
                <div>
                  <label className="mb-1 block text-violet-300">
                    AI Learner Follow-Up: {tbResult.ai_followup_question}
                  </label>
                  <textarea
                    rows={2}
                    value={tbFollowup}
                    onChange={(e) => setTbFollowup(e.target.value)}
                    placeholder="Respond to the AI learner's follow-up question..."
                    className="w-full rounded-lg border border-violet-500/40 bg-[#060b18] p-2.5 text-slate-100"
                  />
                </div>
              )}
              <button
                type="button"
                disabled={tbExplanation.trim().length < 5}
                onClick={async () => {
                  const res = await api.submitTeachBack({
                    concept_id: tbConceptId,
                    learner_explanation: tbExplanation,
                    learner_followup_response: tbFollowup || undefined,
                  });
                  setTbResult(res);
                  setNotice('Teach-back rubric evaluation saved to Cognitive Evidence.');
                }}
                className="rounded-lg bg-violet-600 px-4 py-2 font-semibold text-white hover:bg-violet-500 disabled:opacity-40"
              >
                {tbResult ? 'Submit Follow-Up Response' : 'Teach AI Learner'}
              </button>
            </div>

            <div className="space-y-2">
              {tbHistory.length > 0 && (
                <div className="mb-3 rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                  <div className="font-semibold text-slate-300">Teach-Back History ({tbHistory.length})</div>
                  {tbHistory.slice(0, 3).map((t) => (
                    <div key={t.id} className="mt-1 text-[11px] text-slate-400">
                      • Concept #{t.concept_id} — Coverage {Math.round(t.concept_coverage_score * 100)}%
                    </div>
                  ))}
                </div>
              )}
              {!tbResult ? (
                <EmptyState
                  title="No teach-back evaluated yet"
                  description="Submit an explanation to see which conceptual elements were demonstrated or missing."
                />
              ) : (
                <div className="space-y-3 rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-100">{tbResult.concept_name}</span>
                    <Badge tone="blue">Coverage: {Math.round(tbResult.concept_coverage_score * 100)}%</Badge>
                  </div>
                  <div className="text-emerald-300">
                    Covered: {tbResult.covered_elements.join(', ') || 'None yet'}
                  </div>
                  <div className="text-amber-300">
                    Missing: {tbResult.missing_elements.join(', ') || 'None'}
                  </div>
                </div>
              )}
            </div>
          </div>
          <div className="mt-5 border-t border-slate-800 pt-4 text-xs">
            <div className="mb-2 font-semibold text-slate-300">Experiment History ({expHistory.length})</div>
            {expHistory.length === 0 ? (
              <p className="text-slate-500">No experiments recorded yet.</p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-3">
                {expHistory.slice(0, 6).map((e) => (
                  <div key={e.id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-2.5">
                    <div className="font-medium text-slate-200">{e.template_slug}</div>
                    <div className="text-[11px] text-slate-400">
                      Accuracy: {Math.round(e.prediction_accuracy * 100)}% · Iter #{e.iteration_count}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Panel>
      )}

      {/* STUDIO 3: Knowledge Construction */}
      {activeTab === 'concept-map' && (
        <Panel
          title="Studio 3: Knowledge Construction Studio"
          subtitle="Build, drag, and evaluate interactive concept maps against verified prerequisite structures."
          action={<Badge tone="blue">{savedMaps.length} Saved Map(s)</Badge>}
        >
          <div className="grid gap-6 lg:grid-cols-3 text-xs">
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={mapTitle}
                  onChange={(e) => setMapTitle(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                />
                <select
                  value={mapSubject}
                  onChange={(e) => setMapSubject(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-[#060b18] px-2 py-2 text-slate-100"
                >
                  <option value="computer-science">Computer Science</option>
                  <option value="mathematics">Mathematics</option>
                  <option value="physics">Physics</option>
                </select>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={newNodeLabel}
                  onChange={(e) => setNewNodeLabel(e.target.value)}
                  placeholder="Add concept node..."
                  className="flex-1 rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                />
                <button
                  type="button"
                  onClick={() => {
                    if (!newNodeLabel.trim()) return;
                    setMapNodes((prev) => [...prev, { id: `n${prev.length + 1}`, label: newNodeLabel.trim() }]);
                    setNewNodeLabel('');
                  }}
                  className="rounded-lg border border-slate-700 px-3 py-2 text-slate-200 hover:bg-slate-800"
                >
                  Add Node
                </button>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <select
                  value={edgeFrom}
                  onChange={(e) => setEdgeFrom(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-[#060b18] px-2 py-2 text-slate-100"
                >
                  {mapNodes.map((n) => (
                    <option key={n.id} value={n.label}>{n.label}</option>
                  ))}
                </select>
                <select
                  value={edgeTo}
                  onChange={(e) => setEdgeTo(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-[#060b18] px-2 py-2 text-slate-100"
                >
                  {mapNodes.map((n) => (
                    <option key={n.id} value={n.label}>{n.label}</option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => setMapEdges((prev) => [...prev, { from: edgeFrom, to: edgeTo, label: 'prerequisite' }])}
                  className="rounded-lg border border-blue-500/40 bg-blue-500/10 text-blue-200 hover:bg-blue-500/20"
                >
                  Link A → B
                </button>
              </div>
              <div className="max-h-32 space-y-1 overflow-y-auto rounded-lg border border-slate-800 bg-[#070c1b] p-2.5">
                {mapEdges.map((e, i) => (
                  <div key={i} className="flex justify-between text-slate-300">
                    <span>{e.from} → {e.to}</span>
                    <button
                      type="button"
                      onClick={() => setMapEdges((prev) => prev.filter((_, idx) => idx !== i))}
                      className="text-rose-400 hover:underline"
                    >
                      Remove
                    </button>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {currentUser.role === 'educator' && (
                  <label className="flex items-center gap-1.5 text-[11px] text-slate-300">
                    <input
                      type="checkbox"
                      checked={mapIsReference}
                      onChange={(e) => setMapIsReference(e.target.checked)}
                    />
                    <span>Save as Educator Reference Map</span>
                  </label>
                )}
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    setError(null);
                    setNotice(null);
                    try {
                      const res = await api.submitConceptMap({
                        title: mapTitle,
                        subject_slug: mapSubject,
                        nodes: mapNodes,
                        edges: mapEdges,
                        is_reference_map: currentUser.role === 'educator' ? mapIsReference : false,
                      });
                      if (!res?.id) throw new Error('Map persistence confirmation missing');
                      setMapResult(res);
                      setMapDirty(false);
                      setSavedMaps(await api.listConceptMaps());
                      setNotice(`Concept map #${res.id} persisted and rendered.`);
                    } catch (err) {
                      setError(err instanceof Error ? err.message : 'Failed to save concept map');
                    }
                  }}
                  className="flex-1 rounded-lg bg-blue-600 px-3 py-2 font-semibold text-white hover:bg-blue-500"
                >
                  Evaluate & Save New
                </button>
                {mapResult?.id && (
                  <button
                    type="button"
                    onClick={async () => {
                      setError(null);
                      setNotice(null);
                      try {
                        const upd = await api.updateConceptMap(mapResult.id, {
                          title: mapTitle,
                          subject_slug: mapSubject,
                          nodes: mapNodes,
                          edges: mapEdges,
                        });
                        setMapResult((prev: any) => ({ ...prev, ...upd }));
                        setMapDirty(false);
                        setSavedMaps(await api.listConceptMaps());
                        setNotice(`Saved layout for map #${mapResult.id}.`);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : 'Failed to save layout (local changes preserved)');
                      }
                    }}
                    className={`rounded-lg border px-3 py-2 font-semibold ${
                      mapDirty
                        ? 'border-amber-500/50 bg-amber-500/15 text-amber-200'
                        : 'border-slate-700 bg-slate-800/80 text-slate-200'
                    }`}
                  >
                    {mapDirty ? 'Save Layout *' : 'Layout Saved'}
                  </button>
                )}
              </div>

              {savedMaps.length > 0 && (
                <div className="space-y-1.5 border-t border-slate-800 pt-3">
                  <div className="text-[11px] font-semibold text-slate-400">Saved Concept Maps Library</div>
                  <div className="max-h-36 space-y-1 overflow-y-auto">
                    {savedMaps.map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => {
                          setMapTitle(m.title);
                          setMapSubject(m.subject_slug);
                          setMapNodes(m.nodes || []);
                          setMapEdges(m.edges || []);
                          setMapResult(m);
                        }}
                        className="flex w-full items-center justify-between rounded border border-slate-800 bg-[#070c1b] px-2.5 py-1.5 text-left text-[11px] text-slate-300 hover:border-blue-500/40"
                      >
                        <span className="truncate">{m.title}</span>
                        <span className="text-slate-500">{m.subject_slug}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="lg:col-span-2 space-y-3">
              <ConceptMapCanvas
                nodes={mapResult?.nodes || mapNodes}
                edges={mapResult?.edges || mapEdges}
                missingLinks={mapResult?.missing_links || []}
                incorrectLinks={mapResult?.incorrect_links || []}
                circularLinks={mapResult?.circular_links || []}
                onMoveNode={(label, x, y) => {
                  setMapDirty(true);
                  setMapNodes((prev) => prev.map((n) => (n.label === label ? { ...n, x, y } : n)));
                  if (mapResult) {
                    setMapResult((prev: any) => ({
                      ...prev,
                      nodes: (prev.nodes || []).map((n: any) => (n.label === label ? { ...n, x, y } : n)),
                    }));
                  }
                }}
              />

              {mapResult && (
                <div className="space-y-2 rounded-xl border border-slate-800 bg-[#070c1b] p-3.5">
                  <div className="flex flex-wrap gap-2">
                    <Badge tone="blue">Coverage: {Math.round((mapResult.coverage_score || 0) * 100)}%</Badge>
                    <Badge tone="emerald">
                      Correctness: {Math.round((mapResult.relationship_correctness_score || 0) * 100)}%
                    </Badge>
                  </div>
                  {(mapResult.missing_links || []).map((m: any, i: number) => (
                    <p key={i} className="text-amber-300">• {m.reason}</p>
                  ))}
                  {(mapResult.incorrect_links || []).map((m: any, i: number) => (
                    <p key={i} className="text-rose-300">• {m.reason}</p>
                  ))}
                  {(mapResult.circular_links || []).length > 0 && (
                    <p className="text-rose-400">Circular dependency detected!</p>
                  )}
                </div>
              )}
            </div>
          </div>
          <div className="mt-5 border-t border-slate-800 pt-4 text-xs">
            <div className="mb-2 font-semibold text-slate-300">Experiment History ({expHistory.length})</div>
            {expHistory.length === 0 ? (
              <p className="text-slate-500">No experiments recorded yet.</p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-3">
                {expHistory.slice(0, 6).map((e) => (
                  <div key={e.id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-2.5">
                    <div className="font-medium text-slate-200">{e.template_slug}</div>
                    <div className="text-[11px] text-slate-400">
                      Accuracy: {Math.round(e.prediction_accuracy * 100)}% · Iter #{e.iteration_count}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Panel>
      )}

      {/* STUDIO 4: Debugging & Error Investigation */}
      {activeTab === 'debugging' && activeDebugCase && (
        <Panel
          title={`Studio 4: ${activeDebugCase.title}`}
          subtitle="Inspect the faulty work, identify the error, and propose a repaired solution."
          action={<Badge tone="amber">{activeDebugCase.subject} · {activeDebugCase.difficulty}</Badge>}
        >
          <div className="grid gap-6 lg:grid-cols-2 text-xs">
            <div className="space-y-3">
              <select
                value={debugSlug}
                onChange={(e) => {
                  setDebugSlug(e.target.value);
                  setDebugHintsUsed(0);
                  setDebugResult(null);
                }}
                className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
              >
                {debugCases.map((c) => (
                  <option key={c.slug} value={c.slug}>{c.subject}: {c.title}</option>
                ))}
              </select>
              <pre className="overflow-x-auto rounded-lg border border-slate-800 bg-[#060b18] p-3 text-slate-200">
                {activeDebugCase.faulty_artifact}
              </pre>
              {debugHintsUsed > 0 && (
                <div className="rounded-lg border border-violet-500/30 bg-violet-500/10 p-2.5 text-violet-200">
                  {activeDebugCase.hints.slice(0, debugHintsUsed).map((h: string, i: number) => (
                    <div key={i}>Hint {i + 1}: {h}</div>
                  ))}
                </div>
              )}
              <button
                type="button"
                onClick={() => setDebugHintsUsed((h) => Math.min(activeDebugCase.hints.length, h + 1))}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-200 hover:bg-slate-800"
              >
                Show Progressive Hint ({debugHintsUsed}/{activeDebugCase.hints.length})
              </button>
            </div>

            <div className="space-y-3">
              <input
                type="text"
                value={debugErr}
                onChange={(e) => setDebugErr(e.target.value)}
                placeholder="Identified error..."
                className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
              />
              <textarea
                rows={2}
                value={debugReason}
                onChange={(e) => setDebugReason(e.target.value)}
                placeholder="Explain why it fails..."
                className="w-full rounded-lg border border-slate-700 bg-[#060b18] p-2 text-slate-100"
              />
              <input
                type="text"
                value={debugFix}
                onChange={(e) => setDebugFix(e.target.value)}
                placeholder="Your repaired expression/fix..."
                className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
              />
              <button
                type="button"
                disabled={!debugErr.trim() || !debugFix.trim()}
                onClick={async () => {
                  const res = await api.submitDebugging({
                    case_slug: debugSlug,
                    identified_error: debugErr,
                    repair_explanation: debugReason || debugErr,
                    repaired_solution: debugFix,
                    hints_used: debugHintsUsed,
                  });
                  setDebugResult(res);
                  setNotice('Debugging investigation recorded.');
                }}
                className="rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white hover:bg-blue-500 disabled:opacity-40"
              >
                Submit Repair
              </button>
              {dbgHistory.length > 0 && (
                <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-2.5 text-[11px] text-slate-400">
                  Debugging History ({dbgHistory.length}): {dbgHistory.slice(0, 3).map((d) => `${d.case_slug} (${d.is_correct_repair ? 'Valid' : 'Needs work'})`).join(' · ')}
                </div>
              )}
              {debugResult && (
                <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                  <Badge tone={debugResult.is_correct_repair ? 'emerald' : 'amber'}>
                    {debugResult.is_correct_repair ? 'Valid Repair' : 'Needs Refinement'}
                  </Badge>
                  <p className="mt-1.5 text-slate-300">Reference: {debugResult.reference_fix}</p>
                </div>
              )}
            </div>
          </div>
          <div className="mt-5 border-t border-slate-800 pt-4 text-xs">
            <div className="mb-2 font-semibold text-slate-300">Experiment History ({expHistory.length})</div>
            {expHistory.length === 0 ? (
              <p className="text-slate-500">No experiments recorded yet.</p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-3">
                {expHistory.slice(0, 6).map((e) => (
                  <div key={e.id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-2.5">
                    <div className="font-medium text-slate-200">{e.template_slug}</div>
                    <div className="text-[11px] text-slate-400">
                      Accuracy: {Math.round(e.prediction_accuracy * 100)}% · Iter #{e.iteration_count}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Panel>
      )}

      {/* STUDIO 5: Project & Mission Studio */}
      {activeTab === 'projects' && activeProjTemplate && (
        <Panel
          title={`Studio 5: ${activeProjTemplate.title}`}
          subtitle={activeProjTemplate.problem_statement}
          action={<Badge tone="violet">{activeProjTemplate.subjects.join(' + ')}</Badge>}
        >
          <div className="grid gap-6 lg:grid-cols-2 text-xs">
            <div className="space-y-3">
              <select
                value={projSlug}
                onChange={(e) => setProjSlug(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
              >
                {projTemplates.map((p) => (
                  <option key={p.slug} value={p.slug}>{p.title}</option>
                ))}
              </select>
              <div className="space-y-1.5 rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                <div className="font-semibold text-slate-200">Milestones</div>
                {activeProjTemplate.milestones.map((m: string) => (
                  <label key={m} className="flex items-center gap-2 text-slate-300">
                    <input
                      type="checkbox"
                      checked={projMilestones.includes(m)}
                      onChange={(e) =>
                        setProjMilestones((prev) =>
                          e.target.checked ? [...prev, m] : prev.filter((x) => x !== m)
                        )
                      }
                    />
                    <span>{m}</span>
                  </label>
                ))}
              </div>
              <p className="text-[11px] text-slate-400">Rubric: {activeProjTemplate.rubric}</p>
            </div>
            <div className="space-y-3">
              <textarea
                rows={2}
                value={projProposal}
                onChange={(e) => setProjProposal(e.target.value)}
                placeholder="Project proposal & decision rationale..."
                className="w-full rounded-lg border border-slate-700 bg-[#060b18] p-2 text-slate-100"
              />
              <textarea
                rows={3}
                value={projFinal}
                onChange={(e) => setProjFinal(e.target.value)}
                placeholder="Final submission & evidence summary..."
                className="w-full rounded-lg border border-slate-700 bg-[#060b18] p-2 text-slate-100"
              />
              <button
                type="button"
                onClick={async () => {
                  await api.submitProject({
                    mission_slug: projSlug,
                    proposal_text: projProposal,
                    completed_milestones: projMilestones,
                    decisions_justification: projProposal,
                    final_submission: projFinal,
                    status: 'submitted',
                  });
                  setProjHistory(await api.listProjects());
                  setNotice('Project mission submitted for educator review.');
                }}
                className="rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white hover:bg-blue-500"
              >
                Submit Project Mission
              </button>
            </div>
          </div>
          <div className="mt-5 border-t border-slate-800 pt-4 text-xs">
            <div className="mb-2 font-semibold text-slate-300">Your Project Submissions ({projHistory.length})</div>
            {projHistory.length === 0 ? (
              <p className="text-slate-500">No project submissions yet.</p>
            ) : (
              <div className="space-y-2">
                {projHistory.slice(0, 5).map((p) => (
                  <div key={p.id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-slate-200">{p.mission_slug}</span>
                      <Badge tone={p.status === 'reviewed' ? 'emerald' : p.status === 'revision_requested' ? 'rose' : 'amber'}>
                        {p.status}
                      </Badge>
                    </div>
                    {p.educator_feedback && (
                      <p className="mt-1 text-[11px] text-emerald-300">
                        Educator Feedback (Rubric {p.rubric_score ?? 'N/A'}): {p.educator_feedback}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </Panel>
      )}

      {/* STUDIO 6: Scenario & Decision Arena */}
      {activeTab === 'scenarios' && activeScenTemplate && (
        <Panel
          title={`Studio 6: ${activeScenTemplate.title}`}
          subtitle={activeScenTemplate.context}
        >
          <div className="space-y-4 text-xs">
            <select
              value={scenSlug}
              onChange={(e) => {
                setScenSlug(e.target.value);
                setScenResult(null);
              }}
              className="rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
            >
              {scenTemplates.map((s) => (
                <option key={s.slug} value={s.slug}>{s.title}</option>
              ))}
            </select>
            <div className="grid gap-3 md:grid-cols-3">
              {activeScenTemplate.options.map((opt: any) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setScenOption(opt.id)}
                  className={`rounded-xl border p-3.5 text-left transition ${
                    scenOption === opt.id
                      ? 'border-blue-500 bg-blue-500/15 text-blue-100'
                      : 'border-slate-800 bg-[#070c1b] text-slate-300'
                  }`}
                >
                  <div className="font-semibold">Option {opt.id}</div>
                  <div className="mt-1">{opt.label}</div>
                </button>
              ))}
            </div>
            <textarea
              rows={2}
              value={scenJustify}
              onChange={(e) => setScenJustify(e.target.value)}
              placeholder="Justify your decision with causal reasoning and tradeoffs..."
              className="w-full rounded-lg border border-slate-700 bg-[#060b18] p-2.5 text-slate-100"
            />
            <button
              type="button"
              disabled={scenJustify.trim().length < 5}
              onClick={async () => {
                const res = await api.submitScenario({
                  scenario_slug: scenSlug,
                  chosen_option: scenOption,
                  justification_text: scenJustify,
                });
                setScenResult(res);
                setNotice('Scenario decision and justification recorded.');
              }}
              className="rounded-lg bg-violet-600 px-4 py-2 font-semibold text-white hover:bg-violet-500 disabled:opacity-40"
            >
              Commit Decision
            </button>
            {scenHistory.length > 0 && (
              <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-2.5 text-[11px] text-slate-400">
                Decision History ({scenHistory.length}): {scenHistory.slice(0, 3).map((s) => `${s.scenario_slug} Option ${s.chosen_option} (${Math.round(s.reasoning_quality_score * 100)}%)`).join(' · ')}
              </div>
            )}
            {scenResult && (
              <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 space-y-2">
                <Badge tone="blue">Reasoning Quality: {Math.round(scenResult.reasoning_quality_score * 100)}%</Badge>
                <p className="text-slate-200">{scenResult.outcome_summary}</p>
              </div>
            )}
          </div>
        </Panel>
      )}

      {/* STUDIO 7: Cognitive Investigation, Mastery Integrity & Adaptive Missions */}
      {activeTab === 'investigation' && (
        <div className="space-y-6 text-xs">
          <div className="grid gap-6 lg:grid-cols-2">
            <Panel
              title="Active Cognitive Debugger"
              subtitle={debuggerData?.uncertainty_note}
            >
              {!debuggerData?.hypotheses?.length ? (
                <EmptyState title="No active hypotheses" description="Complete activities to generate diagnostic hypotheses." />
              ) : (
                <div className="space-y-2.5">
                  {debuggerData.hypotheses.map((h: any) => (
                    <div key={h.hypothesis_id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                      <div className="flex justify-between">
                        <span className="font-semibold text-slate-100">{h.label}</span>
                        <Badge tone="violet">Info Gain: {h.expected_information_gain}</Badge>
                      </div>
                      <p className="mt-1 text-slate-400">{h.recommended_diagnostic}</p>
                    </div>
                  ))}
                </div>
              )}
            </Panel>

            <Panel
              title="Mastery Integrity Index"
              subtitle={integrityData?.note}
              action={<Badge tone={integrityData?.status === 'verified' ? 'emerald' : 'amber'}>{integrityData?.status}</Badge>}
            >
              <div className="space-y-2">
                {(integrityData?.dimensions || []).map((d: any) => (
                  <div key={d.dimension} className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#070c1b] px-3 py-2">
                    <span className="text-slate-200">{d.dimension}</span>
                    <span className="text-slate-400">
                      {d.score !== null ? `${Math.round(d.score * 100)}%` : 'Untested'} ({d.evidence_count})
                    </span>
                  </div>
                ))}
              </div>
            </Panel>
          </div>

          <Panel
            title="Adaptive Cognitive Exploration Missions"
            subtitle="Click any mission step to launch the corresponding studio; progress persists across sessions."
            action={
              <button
                type="button"
                onClick={async () => {
                  const m = await api.assembleMission();
                  setMissions((prev) => [m, ...prev]);
                  setNotice(`Assembled mission: ${m.mission_title}`);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 font-semibold text-white hover:bg-blue-500"
              >
                <Compass className="h-3.5 w-3.5" />
                Assemble Adaptive Mission
              </button>
            }
          >
            {missions.length === 0 ? (
              <EmptyState title="No missions assembled yet" description="Click Assemble Adaptive Mission to generate a personalized exploration path." />
            ) : (
              <div className="space-y-3">
                {missions.slice(0, 3).map((m: any, idx: number) => {
                  const mid = m.id || m.mission_id;
                  const curIdx = m.current_step_index ?? 0;
                  return (
                    <div key={mid || idx} className="rounded-xl border border-slate-800 bg-[#070c1b] p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="font-semibold text-slate-100">{m.mission_title}</div>
                        <div className="flex items-center gap-2">
                          <Badge tone={m.status === 'completed' ? 'emerald' : 'blue'}>
                            {m.status} ({curIdx}/{m.steps.length})
                          </Badge>
                          {m.status === 'active' && mid && (
                            <button
                              type="button"
                              onClick={async () => {
                                const upd = await api.advanceMission(mid);
                                setMissions((prev) => prev.map((x) => ((x.id || x.mission_id) === mid ? upd : x)));
                                setNotice(`Mission #${mid} advanced (${upd.current_step_index}/${upd.steps.length}).`);
                              }}
                              className="rounded border border-emerald-500/40 px-2 py-0.5 text-[11px] text-emerald-200 hover:bg-emerald-500/10"
                            >
                              Complete Current Step
                            </button>
                          )}
                        </div>
                      </div>
                      <p className="mt-1 text-slate-400">{m.mission_reason}</p>
                      <div className="mt-3 grid gap-2 sm:grid-cols-4">
                        {m.steps.map((s: any, sIdx: number) => {
                          const isDone = s.completed || sIdx < curIdx;
                          const isCurrent = sIdx === curIdx && m.status === 'active';
                          return (
                            <button
                              key={s.step}
                              type="button"
                              onClick={() => {
                                if (s.studio === 'learn' && onNavigateToSection) {
                                  onNavigateToSection('studio');
                                } else if (s.studio === 'knowledge-map') {
                                  setActiveTab('concept-map');
                                } else if (['discovery', 'teach-back', 'debugging', 'projects', 'scenarios'].includes(s.studio)) {
                                  setActiveTab(s.studio as StudioTab);
                                }
                              }}
                              className={`rounded-lg border p-2.5 text-left transition ${
                                isDone
                                  ? 'border-emerald-500/40 bg-emerald-500/10'
                                  : isCurrent
                                  ? 'border-blue-500 bg-blue-500/15'
                                  : 'border-slate-800 bg-[#0a1022] hover:border-slate-700'
                              }`}
                            >
                              <div className="font-medium text-blue-300">
                                {isDone ? '✓ ' : ''}Step {s.step}: {s.title}
                              </div>
                              <div className="mt-0.5 text-[11px] text-slate-400">{s.reason}</div>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Panel>

          {/* Phase 9: Intervention Delivery & Follow-Up Outcome Workflow */}
          <Panel
            title="Intervention Delivery & Independent Follow-Up Outcomes"
            subtitle="Experimental contextual-bandit recommendations with pre/post mastery and follow-up evaluation."
          >
            {!interventionsData?.interventions?.length ? (
              <EmptyState
                title="No interventions recommended yet"
                description="Complete a Discovery Experiment or run Cognitive Agents in Command Center."
              />
            ) : (
              <div className="space-y-2.5">
                {interventionsData.interventions.slice(0, 5).map((iv: any) => (
                  <div key={iv.id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-100">
                        {iv.intervention_type.replace(/_/g, ' ')} (Concept #{iv.concept_id})
                      </span>
                      <Badge tone={iv.status === 'evaluated' ? 'emerald' : iv.status === 'delivered' ? 'blue' : 'amber'}>
                        {iv.status}
                      </Badge>
                    </div>
                    <p className="mt-1 text-slate-400">{iv.reason}</p>
                    <p className="mt-1 text-[11px] text-slate-500">
                      Pre-mastery: {iv.pre_mastery ?? 'N/A'} · Post-mastery: {iv.post_mastery ?? 'N/A'} · Gain:{' '}
                      {iv.learning_gain ?? 'Pending'}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      {iv.status === 'recommended' && (
                        <button
                          type="button"
                          onClick={async () => {
                            await api.deliverIntervention(iv.id);
                            setInterventionsData(await api.listInterventions());
                            setNotice(`Intervention #${iv.id} delivered.`);
                          }}
                          className="rounded bg-blue-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-500"
                        >
                          Start / Mark Delivered
                        </button>
                      )}
                      {iv.status !== 'evaluated' && (
                        <>
                          <input
                            type="number"
                            min={0}
                            max={1}
                            step={0.1}
                            value={followupScoreInput[iv.id] ?? 0.8}
                            onChange={(e) =>
                              setFollowupScoreInput((prev) => ({ ...prev, [iv.id]: Number(e.target.value) }))
                            }
                            className="w-20 rounded border border-slate-700 bg-[#060b18] px-2 py-1 text-[11px] text-slate-100"
                          />
                          <button
                            type="button"
                            onClick={async () => {
                              await api.evaluateIntervention(iv.id, {
                                followup_score: followupScoreInput[iv.id] ?? 0.8,
                              });
                              setInterventionsData(await api.listInterventions());
                              setNotice(`Evaluated independent follow-up for Intervention #${iv.id}.`);
                            }}
                            className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-semibold text-emerald-200 hover:bg-emerald-500/20"
                          >
                            Submit Follow-Up Outcome
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      )}

      {/* Part E: AI-Powered Cognitive Tutor */}
      {activeTab === 'tutor' && (
        <div className="grid gap-6 lg:grid-cols-3 text-xs">
          <Panel
            title="Concept Context & Prerequisites"
            subtitle={tutorCtx?.engine_disclosure || 'Uses live BKT, prerequisite graph, and deterministic rubric evaluation.'}
          >
            <div className="space-y-3">
              <select
                value={tutorConceptId}
                onChange={async (e) => {
                  const cid = Number(e.target.value);
                  setTutorConceptId(cid);
                  setTutorCtx(await api.tutorContext(cid));
                }}
                className="w-full rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
              >
                {concepts.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
              {!tutorCtx ? (
                <button
                  type="button"
                  onClick={async () => setTutorCtx(await api.tutorContext(tutorConceptId))}
                  className="w-full rounded-lg bg-blue-600 px-3 py-2 font-semibold text-white hover:bg-blue-500"
                >
                  Initialize Tutor Session
                </button>
              ) : (
                <>
                  <div className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                    <div className="text-slate-400">Current BKT Mastery</div>
                    <div className="mt-1 text-lg font-bold text-blue-300">{Math.round(tutorCtx.bkt_mastery * 100)}%</div>
                    <div className="text-[11px] text-slate-500">{tutorCtx.attempts_count} attempts · {tutorCtx.active_misconceptions_count} active misconception(s)</div>
                  </div>
                  <div className="space-y-1.5">
                    <div className="font-semibold text-slate-300">Prerequisites:</div>
                    {(tutorCtx.prerequisites || []).length === 0 ? (
                      <p className="text-slate-500">Foundational root concept.</p>
                    ) : (
                      tutorCtx.prerequisites.map((p: any) => (
                        <div key={p.concept_id} className="flex justify-between rounded border border-slate-800 px-2.5 py-1.5">
                          <span>{p.concept_name}</span>
                          <Badge tone={p.is_weak ? 'rose' : 'emerald'}>{Math.round(p.p_mastery * 100)}%</Badge>
                        </div>
                      ))
                    )}
                  </div>
                </>
              )}
            </div>
          </Panel>

          <div className="lg:col-span-2 space-y-6">
            <Panel title="Interactive Cognitive Tutor Dialogue" subtitle="Graduated hints, contradiction detection, and verification">
              <div className="space-y-3">
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={tutorBusy}
                    onClick={async () => {
                      setTutorBusy(true);
                      try {
                        await api.tutorTurn({ concept_id: tutorConceptId, turn_type: 'explain' });
                        setTutorCtx(await api.tutorContext(tutorConceptId));
                      } finally { setTutorBusy(false); }
                    }}
                    className="rounded-lg border border-blue-500/40 bg-blue-500/10 px-3 py-1.5 font-medium text-blue-200 hover:bg-blue-500/20"
                  >
                    Request Adaptive Explanation
                  </button>
                  <button
                    type="button"
                    disabled={tutorBusy}
                    onClick={async () => {
                      setTutorBusy(true);
                      try {
                        await api.tutorTurn({ concept_id: tutorConceptId, turn_type: 'hint', hint_level: tutorHintLevel });
                        setTutorHintLevel((h) => (h >= 3 ? 1 : h + 1));
                        setTutorCtx(await api.tutorContext(tutorConceptId));
                      } finally { setTutorBusy(false); }
                    }}
                    className="rounded-lg border border-violet-500/40 bg-violet-500/10 px-3 py-1.5 font-medium text-violet-200 hover:bg-violet-500/20"
                  >
                    Graduated Hint (Level {tutorHintLevel}/3)
                  </button>
                </div>

                <div className="max-h-52 space-y-2 overflow-y-auto rounded-lg border border-slate-800 bg-[#060b18] p-3">
                  {(tutorCtx?.turns || []).length === 0 ? (
                    <p className="text-slate-500">Click &quot;Initialize Tutor Session&quot; or request an explanation/hint to begin.</p>
                  ) : (
                    tutorCtx.turns.map((t: any) => (
                      <div key={t.id} className="rounded border border-slate-800/80 bg-[#0a1022] p-2.5">
                        <div className="flex items-center justify-between text-[10px] text-slate-400">
                          <span>{t.turn_type} · {t.evaluation_method}</span>
                          {t.contradiction_detected && <Badge tone="rose">Contradiction Detected</Badge>}
                        </div>
                        {t.learner_input && <p className="mt-1 text-slate-300"><strong>You:</strong> {t.learner_input}</p>}
                        <p className="mt-1 text-blue-200"><strong>Tutor:</strong> {t.tutor_response}</p>
                      </div>
                    ))
                  )}
                </div>

                <div className="flex gap-2">
                  <input
                    type="text"
                    placeholder="Explain your reasoning (e.g., how base case or invariant works)..."
                    value={tutorInput}
                    onChange={(e) => setTutorInput(e.target.value)}
                    className="flex-1 rounded-lg border border-slate-700 bg-[#060b18] px-3 py-2 text-slate-100"
                  />
                  <button
                    type="button"
                    disabled={tutorBusy || !tutorInput.trim()}
                    onClick={async () => {
                      setTutorBusy(true);
                      try {
                        await api.tutorTurn({ concept_id: tutorConceptId, turn_type: 'reasoning_check', learner_input: tutorInput, confidence_before: tutorConf });
                        setTutorInput('');
                        setTutorCtx(await api.tutorContext(tutorConceptId));
                      } finally { setTutorBusy(false); }
                    }}
                    className="rounded-lg bg-emerald-600 px-3 py-2 font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                  >
                    Check Reasoning
                  </button>
                </div>

                {tutorCtx?.verification_question && (
                  <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-3.5 space-y-2">
                    <div className="font-semibold text-slate-100">Independent Verification Question</div>
                    <p className="text-slate-300">{tutorCtx.verification_question.prompt}</p>
                    <div className="flex flex-wrap items-center gap-2">
                      <select value={tutorAns} onChange={(e) => setTutorAns(e.target.value)} className="rounded border border-slate-700 bg-[#060b18] px-2.5 py-1 text-slate-100">
                        {(tutorCtx.verification_question.options || []).map((o: any) => (
                          <option key={o.id} value={o.id}>{o.id}: {o.text}</option>
                        ))}
                      </select>
                      <select value={tutorConf} onChange={(e) => setTutorConf(Number(e.target.value))} className="rounded border border-slate-700 bg-[#060b18] px-2.5 py-1 text-slate-100">
                        {[1,2,3,4,5].map((v) => <option key={v} value={v}>Conf {v}/5</option>)}
                      </select>
                      <button
                        type="button"
                        disabled={tutorBusy}
                        onClick={async () => {
                          setTutorBusy(true);
                          try {
                            await api.tutorTurn({
                              concept_id: tutorConceptId,
                              turn_type: 'practice_verify',
                              learner_input: tutorAns,
                              question_id: tutorCtx.verification_question.id,
                              confidence_before: tutorConf,
                            });
                            setTutorCtx(await api.tutorContext(tutorConceptId));
                            setNotice('Tutor verification recorded into CognitiveEvidence and Digital Twin.');
                          } finally { setTutorBusy(false); }
                        }}
                        className="rounded-lg bg-blue-600 px-3 py-1.5 font-semibold text-white hover:bg-blue-500"
                      >
                        Verify Understanding
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </Panel>
          </div>
        </div>
      )}
    </div>
  );
}
