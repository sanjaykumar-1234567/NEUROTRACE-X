# NEUROTRACE Honest Gap Analysis

## 1. What the User Actually Sees vs What Is Hidden in Code
- **Visible & Working**:
  - 7-item sidebar (`Command Center`, `Exploration Studios`, `Knowledge Intelligence`, `Memory Intelligence`, `Learning Behaviour Lab`, `Adaptive Learning Studio` / `Educator Intervention Studio`, `Research & Educator Lab`).
  - Role-based dashboards for Students and Educators (`user_id=3` SANJAY has 9 attempts, 3 experiments, 5 concept maps).
  - Real Recharts visualizations (`BktProgressionChart`, `KnowledgeStateRadarChart`, `ConceptComparisonBarChart`, `ForgettingCurvesChart`, `CalibrationChart`, `WhatIfTrajectoryChart`, `Discovery LineChart`) and interactive SVG `PrerequisiteGraph` + `ConceptMapCanvas`.
- **Hidden in Backend Code (No Frontend UI)**:
  1. **Educator Project Review**: `GET /api/studios/projects` and `PATCH /api/studios/projects/{id}/review` exist in backend, but educators have no UI panel to view or grade submitted projects.
  2. **Intervention Delivery & Outcome Evaluation UI**: `POST /api/cognitive/interventions/{id}/deliver` and `/evaluate` exist in backend, but neither students nor educators have UI buttons to deliver an intervention or submit independent follow-up/transfer scores.
  3. **Concept Map Position Persistence**: Dragging nodes on `ConceptMapCanvas` updates local React state, but there is no "Save Layout" button calling `PUT /api/studios/concept-maps/{id}`.
  4. **Educator Reference Concept Maps**: `is_reference_map` is supported in backend, with no UI checkbox for educators.
  5. **Studio History Lists**: `GET /api/studios/experiments`, `GET /api/studios/teach-back`, `GET /api/studios/debugging`, and `GET /api/studios/scenarios` exist in backend, but the Studio tabs do not render past submissions tables.
  6. **Agent Execution Logs Viewer**: `GET /api/cognitive/agent-logs` exists in backend, with no dedicated timeline/log viewer UI (only the immediate response of clicking `Run Cognitive Agents`).

## 2. What Is Partially Implemented or Only a Label
- **Semantic Evaluation (Studio 2 & Studio 6)**: Uses deterministic keyword/rubric matching + 3 hardcoded contradiction patterns (`evaluation_mode: "deterministic_rubric_semantic_fallback"`), not semantic NLP/LLM grading. Only 2 concepts have custom Teach-Back rubrics; 11 concepts fall back to `binary_search_default`.
- **Cross-Studio Orchestration Loop**: Studios 1–6 write `CognitiveEvidence`, which updates `MasteryIntegrityIndex` and `DigitalTwinV3` counts, **but**:
  - Studio submissions do **not** automatically trigger `CognitiveIntelligenceOrchestrator` or `MisconceptionDiagnosisAgent`.
  - `MisconceptionDiagnosisAgent` only reads `diagnostic` and `written_explanation` `CognitiveEvidence` rows—it ignores `experiment`, `teach_back`, `concept_map`, `debugging`, and `scenario` rows.
- **Adaptive Missions (Studio 7)**: Missions are assembled and displayed, but mission steps are not deep-linked to studio tabs and `current_step_index` cannot be advanced from the UI.
- **Scenario Arena (Studio 6)**: Single-step option selection (A/B/C), not a multi-level branching decision tree.
- **Biology & Statistics**: Mentioned in Phase 7 prompt examples; NOT implemented in `ExperimentTemplates` or `SubjectPack`s (only CS, Math, Physics exist).
- **Empty Charts on Live DB**: `RocCurveChart`, `ConfusionMatrixCard`, and `BehaviourScatterChart` are implemented in `Charts.tsx`, but hidden behind `Insufficient Data` empty states on the live DB because `question_attempts` has 9 rows (`< 30` needed for Difficulty) and `learning_sessions` has 3 rows (`< 6` needed for K-Means).

## 3. What Would Make the Biggest Visible Difference Next
1. **Auto-Trigger Cognitive Loop on Studio Submissions**: Have `MisconceptionDiagnosisAgent` consume all `evidence_type`s (`experiment`, `teach_back`, `concept_map`, `debugging`, `scenario`) and auto-update learner state.
2. **Wire Intervention Delivery & Follow-Up UI**: Add "Start Recommended Intervention" and "Complete Independent Follow-Up" controls in `CommandCenter` / `ExplorationStudios`.
3. **Wire Educator Project Review & Teach-Back Review UI** in `ResearchEducatorLab` or `AdaptiveLearningStudio`.
4. **Deep-Link Adaptive Mission Steps**: Clicking Step 1..4 in a Cognitive Mission opens the exact studio tab and pre-selects the target concept/template.
5. **Code-Split Recharts**: Reduce the 760 kB Vite JS bundle warning via `React.lazy` per section.
