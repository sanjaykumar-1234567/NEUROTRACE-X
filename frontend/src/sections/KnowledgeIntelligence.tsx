import { useEffect, useMemo, useState } from 'react';
import { api } from '../services/api';
import type { KnowledgeAnalytics, User } from '../types/api';
import { Badge, EmptyState, ErrorBanner, LoadingState, Panel } from '../components/ui/Card';
import {
  BktProgressionChart,
  ConceptComparisonBarChart,
  ConfusionMatrixCard,
  RocCurveChart,
} from '../components/ui/Charts';
import { PrerequisiteGraph, type GraphNode } from '../components/ui/PrerequisiteGraph';

export function KnowledgeIntelligence({
  currentUser,
  cohortMode = 'real',
  cohortUserId,
}: {
  currentUser: User;
  cohortMode?: 'real' | 'synthetic';
  cohortUserId?: number;
}) {
  const isEducator = currentUser.role === 'educator';
  const [graph, setGraph] = useState<KnowledgeAnalytics | null>(null);
  const [bkt, setBkt] = useState<any | null>(null);
  const [bktHistory, setBktHistory] = useState<any[]>([]);
  const [educatorIntel, setEducatorIntel] = useState<any | null>(null);
  const [difficulty, setDifficulty] = useState<any | null>(null);
  const [misconceptions, setMisconceptions] = useState<any | null>(null);
  const [graphReasoning, setGraphReasoning] = useState<any | null>(null);
  const [selectedConceptId, setSelectedConceptId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    if (cohortMode === 'synthetic') {
      const uid = cohortUserId;
      Promise.all([
        api.knowledge(),
        uid ? api.bktMastery(uid) : api.syntheticCohortAggregate(),
        api.difficultyPrediction(),
        uid ? api.bktHistory(50, uid) : Promise.resolve([]),
        uid ? api.cognitiveMisconceptions(uid) : Promise.resolve(null),
        uid ? api.cognitiveGraphReasoning(uid) : Promise.resolve(null),
      ])
        .then(([g, bOrAgg, d, hist, mc, gr]) => {
          if (!active) return;
          setDifficulty(d);
          setBktHistory(hist || []);
          setMisconceptions(mc);
          setGraphReasoning(gr);
          if (uid) {
            setBkt(bOrAgg);
            const bMap = new Map<number, any>((bOrAgg?.concepts || []).map((c: any) => [c.concept_id, c]));
            setGraph({
              ...g,
              nodes: g.nodes.map((n: any) => {
                const bc = bMap.get(n.id);
                return bc
                  ? { ...n, mastery: bc.p_mastery, attempts: bc.attempts_count, accuracy: bc.raw_accuracy }
                  : n;
              }),
            });
          } else {
            const cMap = new Map<number, any>((bOrAgg?.concept_overview || []).map((c: any) => [c.concept_id, c]));
            setGraph({
              ...g,
              nodes: g.nodes.map((n: any) => {
                const ov = cMap.get(n.id);
                return ov
                  ? { ...n, mastery: ov.mean_bkt_mastery, attempts: ov.attempts_count, accuracy: ov.empirical_accuracy }
                  : n;
              }),
            });
          }
          if (g.nodes.length > 0) setSelectedConceptId(g.nodes[0].id);
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load synthetic knowledge graph');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else if (isEducator) {
      Promise.all([api.educatorIntelligence('real'), api.difficultyPrediction(), api.knowledge()])
        .then(([intel, d, g]) => {
          if (active) {
            setEducatorIntel(intel);
            setDifficulty(d);
            setGraph(g);
            if (g.nodes.length > 0) setSelectedConceptId(g.nodes[0].id);
          }
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load cohort knowledge intelligence');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else {
      Promise.all([
        api.knowledge(),
        api.bktMastery(),
        api.difficultyPrediction(),
        api.bktHistory(50),
        api.cognitiveMisconceptions(),
        api.cognitiveGraphReasoning(),
      ])
        .then(([g, b, d, hist, mc, gr]) => {
          if (active) {
            setGraph(g);
            setBkt(b);
            setDifficulty(d);
            setBktHistory(hist);
            setMisconceptions(mc);
            setGraphReasoning(gr);
            if (g.nodes.length > 0) setSelectedConceptId(g.nodes[0].id);
          }
        })
        .catch((err) => {
          if (active) setError(err instanceof Error ? err.message : 'Failed to load knowledge intelligence');
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }
    return () => {
      active = false;
    };
  }, [isEducator, currentUser.id, cohortMode, cohortUserId]);

  const graphNodes: GraphNode[] = useMemo(() => {
    if (!graph) return [];
    if (isEducator && educatorIntel) {
      const distById = new Map<number, any>(
        educatorIntel.concept_mastery_distribution.map((c: any) => [c.concept_id, c])
      );
      return graph.nodes.map((n) => {
        const d = distById.get(n.id);
        return {
          id: n.id,
          name: n.name,
          difficulty_level: n.difficulty_level,
          mastery: d?.mean_bkt_mastery ?? null,
          status: d?.mean_bkt_mastery !== null && d?.mean_bkt_mastery !== undefined ? 'active' : 'insufficient_data',
          prerequisite_ids: n.prerequisite_ids,
        };
      });
    }
    const bktById = new Map<number, any>((bkt?.concepts || []).map((c: any) => [c.concept_id, c]));
    return graph.nodes.map((n) => {
      const b = bktById.get(n.id);
      return {
        id: n.id,
        name: n.name,
        difficulty_level: n.difficulty_level,
        mastery: b?.p_mastery ?? null,
        status: b?.estimation_status || 'insufficient_data',
        prerequisite_ids: n.prerequisite_ids,
      };
    });
  }, [graph, isEducator, educatorIntel, bkt]);

  const selectedNode = graphNodes.find((n) => n.id === selectedConceptId) || null;
  const filteredHistory = useMemo(
    () => (selectedConceptId ? bktHistory.filter((h) => h.concept_id === selectedConceptId) : bktHistory),
    [bktHistory, selectedConceptId]
  );

  if (loading) return <LoadingState label="Loading interactive prerequisite graph and mastery intelligence..." />;
  if (error) return <ErrorBanner message={error} />;

  const comparisonData = isEducator && educatorIntel
    ? educatorIntel.concept_mastery_distribution.map((c: any) => ({
        name: c.concept_name,
        bktPct: c.mean_bkt_mastery !== null ? Math.round(c.mean_bkt_mastery * 100) : null,
        empiricalPct: c.mean_empirical_accuracy !== null ? Math.round(c.mean_empirical_accuracy * 100) : null,
      }))
    : (bkt?.concepts || []).map((c: any) => ({
        name: c.name,
        bktPct: c.attempts_count > 0 ? Math.round(c.p_mastery * 100) : null,
        empiricalPct: c.raw_accuracy !== null ? Math.round(c.raw_accuracy * 100) : null,
      }));

  return (
    <div className="space-y-6">
      {/* Interactive Prerequisite Knowledge Graph */}
      <Panel
        title="Interactive Prerequisite Knowledge Graph"
        subtitle={
          isEducator
            ? 'Cohort active BKT mastery across prerequisite dependencies'
            : 'Click any concept node to inspect its BKT posterior progression and empirical accuracy'
        }
        action={<Badge tone="blue">{graphNodes.length} CS Concepts</Badge>}
      >
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <PrerequisiteGraph
              nodes={graphNodes}
              selectedId={selectedConceptId}
              onSelectNode={(id) => setSelectedConceptId(id)}
            />
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
            {selectedNode ? (
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-100">{selectedNode.name}</h3>
                  <Badge tone={selectedNode.status === 'insufficient_data' ? 'amber' : 'emerald'}>
                    {selectedNode.status === 'insufficient_data' ? 'Insufficient data' : 'Active'}
                  </Badge>
                </div>
                <p className="text-slate-400">Difficulty Tier {selectedNode.difficulty_level}/5</p>

                {isEducator && educatorIntel ? (
                  (() => {
                    const row = educatorIntel.concept_mastery_distribution.find(
                      (c: any) => c.concept_id === selectedNode.id
                    );
                    if (!row) return null;
                    return (
                      <div className="space-y-2 rounded-lg border border-slate-800 bg-[#0a1022] p-3">
                        <div>
                          Cohort BKT P(L):{' '}
                          <strong className="text-violet-300">
                            {row.mean_bkt_mastery !== null ? `${Math.round(row.mean_bkt_mastery * 100)}%` : 'Insufficient'}
                          </strong>
                        </div>
                        <div>
                          Empirical Accuracy:{' '}
                          <strong className="text-blue-300">
                            {row.mean_empirical_accuracy !== null ? `${Math.round(row.mean_empirical_accuracy * 100)}%` : 'No data'}
                          </strong>
                        </div>
                        <div className="text-slate-400">
                          {row.total_attempts} attempts · {row.learners_with_sufficient_data} active learner(s)
                        </div>
                      </div>
                    );
                  })()
                ) : (
                  (() => {
                    const bNode = bkt?.concepts?.find((c: any) => c.concept_id === selectedNode.id);
                    if (!bNode) return null;
                    return (
                      <div className="space-y-2 rounded-lg border border-slate-800 bg-[#0a1022] p-3">
                        <div>
                          BKT Posterior P(L):{' '}
                          <strong className="text-violet-300">{Math.round(bNode.p_mastery * 100)}%</strong>
                        </div>
                        <div>
                          Empirical Accuracy:{' '}
                          <strong className="text-blue-300">
                            {bNode.raw_accuracy !== null
                              ? `${Math.round(bNode.raw_accuracy * 100)}% (${bNode.correct_count}/${bNode.attempts_count})`
                              : 'No attempts'}
                          </strong>
                        </div>
                        <p className="text-[11px] text-slate-400">{bNode.explanation}</p>
                      </div>
                    );
                  })()
                )}
              </div>
            ) : (
              <p className="text-slate-400">Select a node on the graph to inspect details.</p>
            )}
          </div>
        </div>
      </Panel>

      {/* Concept Comparison + BKT Progression */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel
          title="BKT Posterior vs Empirical Accuracy"
          subtitle="Distinguishes probabilistic BKT P(L) from raw empirical correctness"
        >
          <ConceptComparisonBarChart data={comparisonData} />
        </Panel>

        {!isEducator ? (
          <Panel
            title={`BKT Posterior Progression${selectedNode ? `: ${selectedNode.name}` : ''}`}
            subtitle="Chronological bkt_standard posterior trajectory"
          >
            <BktProgressionChart snapshots={filteredHistory} />
          </Panel>
        ) : (
          <Panel title="Concept Mastery Heatmap" subtitle="Cohort empirical accuracy & active BKT coverage">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 text-xs">
              {educatorIntel?.concept_mastery_distribution.map((c: any) => {
                const acc = c.mean_empirical_accuracy;
                const tone =
                  acc === null
                    ? 'border-slate-800 bg-[#070c1b] text-slate-400'
                    : acc >= 0.75
                    ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200'
                    : acc >= 0.5
                    ? 'border-blue-500/40 bg-blue-500/10 text-blue-200'
                    : 'border-rose-500/40 bg-rose-500/10 text-rose-200';
                return (
                  <button
                    key={c.concept_id}
                    type="button"
                    onClick={() => setSelectedConceptId(c.concept_id)}
                    className={`rounded-lg border p-3 text-left transition hover:brightness-110 ${tone}`}
                  >
                    <div className="truncate font-semibold">{c.concept_name}</div>
                    <div className="mt-1 text-[11px]">
                      {acc !== null ? `${Math.round(acc * 100)}% acc` : 'No attempts'}
                    </div>
                  </button>
                );
              })}
            </div>
          </Panel>
        )}
      </div>

      {/* Difficulty Prediction with ROC & Confusion Matrix */}
      <Panel
        title="Difficulty Prediction (Logistic Regression vs XGBoost)"
        subtitle={difficulty?.target_definition || 'Predicting probability of an incorrect response'}
        action={<Badge tone={difficulty?.status === 'trained' ? 'emerald' : 'amber'}>{difficulty?.status}</Badge>}
      >
        {difficulty?.status !== 'trained' ? (
          <EmptyState
            title="Insufficient historical attempts for Difficulty Prediction"
            description={difficulty?.notes || 'At least 30 chronological attempts are required.'}
          />
        ) : (
          <div className="grid gap-6 md:grid-cols-2">
            {difficulty.models.map((m: any) => (
              <div key={m.model_name} className="space-y-4 rounded-xl border border-slate-800 bg-[#070c1b] p-4 text-xs">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-semibold text-slate-100">{m.model_name}</h4>
                  <Badge tone="blue">ROC-AUC: {m.metrics.roc_auc ?? 'N/A'}</Badge>
                </div>
                <div className="grid grid-cols-3 gap-2 text-slate-300">
                  <div>F1: {m.metrics.f1_score}</div>
                  <div>Log Loss: {m.metrics.log_loss}</div>
                  <div>Brier: {m.metrics.brier_score}</div>
                </div>
                <RocCurveChart points={m.metrics.roc_curve || []} />
                <ConfusionMatrixCard cm={m.metrics.confusion_matrix} />
              </div>
            ))}
          </div>
        )}
      </Panel>

      {/* Cognitive Misconception & Root-Cause Reasoning */}
      {!isEducator && (misconceptions || graphReasoning) && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Panel
            title="Misconception Diagnosis Agent"
            subtitle={misconceptions?.uncertainty_note || 'Distinguishes candidate vs confirmed misconceptions'}
          >
            {!misconceptions?.diagnoses?.length ? (
              <EmptyState
                title="No candidate or confirmed misconceptions detected"
                description="Distractor patterns, diagnostic items, and written explanations are analyzed without treating a single wrong MCQ as proof."
              />
            ) : (
              <div className="space-y-2.5 text-xs">
                {misconceptions.diagnoses.map((d: any) => (
                  <div key={d.misconception_id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-100">{d.name}</span>
                      <Badge tone={d.status === 'confirmed' ? 'rose' : 'amber'}>
                        {d.status} ({Math.round(d.probability * 100)}%)
                      </Badge>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-400">
                      {d.concept_name} · {d.evidence_count} signal(s) · {d.note}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          <Panel
            title="Cognitive Graph Root-Cause Reasoning"
            subtitle="Upstream prerequisite traversal for struggling concepts"
          >
            {!graphReasoning?.root_causes?.length ? (
              <EmptyState
                title="No upstream prerequisite bottlenecks detected"
                description="When a downstream concept has low mastery, upstream weak prerequisites are traced here."
              />
            ) : (
              <div className="space-y-2.5 text-xs">
                {graphReasoning.root_causes.map((rc: any) => (
                  <div key={rc.target_concept_id} className="rounded-lg border border-slate-800 bg-[#070c1b] p-3">
                    <div className="font-semibold text-amber-200">{rc.target_concept_name}</div>
                    <p className="mt-1 text-[11px] text-slate-300">{rc.explanation}</p>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
}
