# NEUROTRACE Cognitive Intelligence Audit

## 1. Component-by-Component Reality Classification

| Component | Classification | Real Implementation & Evidence |
|---|---|---|
| **BKT Knowledge Tracing** (`ml_bkt.py`) | **Fully implemented, insufficiently validated on live DB** | 4-param BKT (`P(L0)=0.25, P(T)=0.15, P(G)=0.20, P(S)=0.10`). Updates `learner_concept_mastery` & `mastery_snapshots` on every attempt. Live DB has 9 attempts (walk-forward eval requires `>=10` attempts). |
| **Retention & Forgetting Curve** (`ml_retention.py`) | **Implemented, unvalidated prior** | `R(t) = M0 * exp(-lambda * t)` with `lambda=0.015/hr` prior adjusted by `RevisionActivity` count. Delayed-retest validator (`validate_retention_against_delayed_attempts`) works, but live DB has 0 delayed retest pairs (`>=1h` apart). |
| **DKT LSTM Pipeline** (`ml_dkt.py`) | **Implemented, BLOCKED on live DB** | Full PyTorch `Embedding -> LSTM -> Linear` pipeline tested in `test_phase4_audit.py`. Live DB has `0` EdNet KT1 sequence rows (`data/raw/ednet_kt1/` empty), so `status = blocked_missing_data`. |
| **Logistic Regression & XGBoost Difficulty** (`ml_difficulty.py`) | **Implemented, Insufficient Data on live DB** | Causal prior-only features, `chronological_75_25` split, ROC-AUC/F1/LogLoss/Brier/Confusion Matrix. Requires `>=30` attempts; live DB has 9. |
| **K-Means Behaviour Clustering** (`ml_behaviour.py`) | **Implemented, Insufficient Data on live DB** | `k-means++` + Euclidean silhouette (`k in {2,3}`) on z-normalized session features. Requires `>=6` non-empty sessions; live DB has 3. |
| **Confidence Calibration** (`ml_calibration.py`) | **Fully implemented & working** | Computes Brier score, bias label, and 5-level reliability diagram from `confidence_before` (`9` rated attempts in live DB). |
| **Learning Friction** (`ml_friction.py`) | **Implemented (heuristic weights)** | Weighted `0..100` score from observed errors, hints, retries, answer changes, and slow latencies (`>45s` or `2x median`). |
| **Adaptive Revision & Practice** (`adaptive_revision.py`, `adaptive_practice.py`) | **Implemented (experimental rule weights)** | Multi-signal priority formula + 5 practice modes with exposure penalty. No A/B uplift validation yet. |
| **What-If Simulator** (`what_if_simulator.py`) | **Fully implemented & working (stateless)** | Projects BKT + `R(t)` over `1..30` days without touching DB. Explicitly labeled hypothetical. |
| **Misconception Diagnosis Agent** (`cognitive_agents.py`) | **Implemented, partially connected to Studios 1–6** | Reads `QuestionAttempt` distractors + `CognitiveEvidence` (`diagnostic`, `written_explanation`). **Gap**: Does NOT yet parse `experiment`, `teach_back`, `concept_map`, `debugging`, or `scenario` `CognitiveEvidence` rows! |
| **Active Cognitive Debugger** (`cognitive_exploration.py`) | **Implemented (read-only UI)** | Ranks hypotheses by Shannon entropy `H(p)` expected info gain. UI displays hypotheses, but no interactive "launch diagnostic" loop from the debugger card. |
| **Mastery Integrity Index** (`cognitive_exploration.py`) | **Fully implemented & working** | Aggregates 7 dimensions across `QuestionAttempt`, `TeachBackSession`, `ExperimentRecord`, `DebuggingAttempt`, `ConceptMapRecord`, `ScenarioDecision`, `CognitiveEvidence(transfer)`, and `ConfidenceCalibration`. |
| **9 Agents + Orchestrator** (`agents/`) | **Implemented (backend), triggered manually** | All 7 orchestrator agents run in `CognitiveIntelligenceOrchestrator.run_cycle()`, log to `agent_execution_logs`, and select an `InterventionRecord`. **Gap**: Only runs when user clicks `Run Cognitive Agents` in Command Center (or calls `POST /api/cognitive/orchestrate`) — does NOT auto-trigger on studio submissions! |
| **Intervention Outcome Evaluation** (`OutcomeEvaluationAgent`) | **Backend-only for deliver/evaluate** | `POST /api/cognitive/interventions/{id}/deliver` and `/evaluate` work in backend & tests, **but there are no UI buttons in the frontend** to mark an intervention delivered or submit follow-up scores! |
| **Digital Twin v3** (`build_digital_twin_v3`) | **Fully implemented & working** | Combines BKT, retention, calibration, friction, Mastery Integrity, Active Debugger, and Studio 1–6 counts. Displayed in Command Center. |

## 2. Cross-Module Integration Trace (Verified from Code & DB)
1. **Practice MCQ (`POST /api/attempts`)**:
   - Persists `QuestionAttempt` + `InteractionEvent` -> atomically calls `recompute_learner_bkt_for_concept` (updates `LearnerConceptMastery` + appends `bkt_standard` `MasterySnapshot`) + `update_retention_for_concept` (updates `RetentionEstimate`). **VERIFIED**.
2. **Discovery Experiment (`POST /api/studios/experiments`)**:
   - Persists `ExperimentRecord` + `CognitiveEvidence(evidence_type='experiment')`.
   - Updates `MasteryIntegrityIndex` (`Application & Experimentation` dimension) and `Digital Twin v3` (`studio_activity_counts.experiments`).
   - **Broken/Missing link**: Does NOT automatically trigger `CognitiveIntelligenceOrchestrator` or `MisconceptionDiagnosisAgent` (and `MisconceptionDiagnosisAgent` only inspects `diagnostic` and `written_explanation` types in `CognitiveEvidence`, ignoring `experiment`!).
3. **Orchestrator (`POST /api/cognitive/orchestrate`)**:
   - Runs 7 agents -> writes `InterventionRecord` + 7 `AgentExecutionLog` rows + `DigitalTwinSnapshot`. Currently `agent_execution_logs` and `intervention_records` have `0` rows in `backend/neurotrace.db` because the user hasn't clicked `Run Cognitive Agents` yet.
