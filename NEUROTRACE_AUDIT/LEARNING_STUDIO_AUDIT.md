# NEUROTRACE Learning Studio Functionality Audit (Studios 1–8)

All 8 studios exist in code (`studios_engine.py`, `cognitive_exploration.py`, `studios.py`, `ExplorationStudios.tsx`, `ResearchEducatorLab.tsx`). Below is the exact runtime reality for each.

## Studio 1: Discovery & Experimentation Lab (`ExplorationStudios.tsx` -> `discovery`)
- **Templates Available**: 3 working deterministic simulations (`physics_ohms_law`, `math_quadratic`, `cs_sorting_complexity`). (Biology & Statistics templates mentioned in the Phase 7 prompt were NOT implemented.)
- **Workflow**: Select template -> adjust parameter sliders -> enter hypothesis, numerical prediction, and explanation -> `Run Preview` (`POST /api/studios/experiments/preview`) -> `Record Evidence` (`POST /api/studios/experiments`).
- **Persistence**: Saves `ExperimentRecord` + `CognitiveEvidence(evidence_type='experiment', source_provenance='neurotrace_x_studio1')`. Currently `3` experiment rows exist in `backend/neurotrace.db`.
- **Visuals**: Recharts `LineChart` of parameter response curve + metric cards.
- **Status**: **WORKS END TO END**. (Minor UX gap: no experiment history table displayed on the Studio 1 tab itself, even though `GET /api/studios/experiments` exists.)

## Studio 2: Reasoning & Teach-Back Lab (`ExplorationStudios.tsx` -> `teach-back`)
- **Workflow**: Select any of the 13 concepts -> write explanation -> click `Teach AI Learner` (`POST /api/studios/teach-back`) -> view `covered_elements`, `missing_elements`, coverage score, and AI follow-up question -> enter follow-up response -> re-submit.
- **Evaluation Logic**: Deterministic keyword rubric (`CONCEPT_RUBRICS` for `ohms-law-circuits`, `recursion`, and fallback `binary_search_default`) + hardcoded contradiction detector (`I = V * R`, `no base case ... terminates`, `shifts left ... positive h`). Explicitly returns `evaluation_mode: "deterministic_rubric_semantic_fallback"`.
- **Persistence**: Saves `TeachBackSession` + `CognitiveEvidence(evidence_type='teach_back', source_provenance='neurotrace_x_studio2')`. Currently `0` rows in `backend/neurotrace.db`.
- **Status**: **WORKS END TO END**, but **PARTIALLY IMPLEMENTED** semantically (only 2 concepts have custom rubrics; the other 11 fall back to `binary_search_default`; no UI history list or educator review UI for teach-back sessions).

## Studio 3: Knowledge Construction Studio (`ExplorationStudios.tsx` -> `concept-map`)
- **Workflow**: Enter map title + subject (`computer-science`, `mathematics`, `physics`) -> add nodes -> link `A -> B` -> click `Evaluate & Save Map` (`POST /api/studios/concept-maps`) -> renders immediately on `<ConceptMapCanvas>` with drag-and-drop nodes, zoom/pan, directed labelled edges, missing prerequisite ghost links, reversed/circular error highlights, and Saved Concept Maps Library.
- **Persistence**: Saves `ConceptMapRecord` + `CognitiveEvidence(evidence_type='concept_map')`. Currently `5` concept maps exist in `backend/neurotrace.db`.
- **Gap**: Moving nodes by dragging updates React state, but there is **no "Save Node Positions" button** calling `PUT /api/studios/concept-maps/{id}` in the UI (though the `PUT` endpoint exists in backend and is tested). Also, educator reference map creation has no UI toggle (backend-only via `is_reference_map: true`).
- **Status**: **WORKS END TO END** for creation, visualization, evaluation, and reopening saved maps.

## Studio 4: Debugging & Error Investigation Lab (`ExplorationStudios.tsx` -> `debugging`)
- **Cases Available**: 3 curated cases (`debug_binary_search`, `debug_ohms_law`, `debug_quadratic_shift`).
- **Workflow**: Select case -> inspect faulty code/equation -> optionally click `Show Progressive Hint` -> enter identified error, explanation, and repaired solution -> `Submit Repair` (`POST /api/studios/debugging`).
- **Persistence**: Saves `DebuggingAttempt` + `CognitiveEvidence(evidence_type='debugging')`. Currently `0` rows in `backend/neurotrace.db`.
- **Status**: **WORKS END TO END** (keyword-based repair check; no debugging history list in UI).

## Studio 5: Project & Mission Studio (`ExplorationStudios.tsx` -> `projects`)
- **Templates Available**: 3 interdisciplinary missions (`energy-efficient-building`, `water-quality-investigation`, `predictive-route-optimizer`).
- **Workflow**: Select mission -> check milestones -> enter proposal & final submission -> `Submit Project Mission` (`POST /api/studios/projects`).
- **Persistence**: Saves `ProjectSubmission` + `CognitiveEvidence(evidence_type='project')`. Currently `0` rows in `backend/neurotrace.db`.
- **Gap**: Backend has `GET /api/studios/projects` and educator `PATCH /api/studios/projects/{id}/review`, **but there is NO UI in `ResearchEducatorLab` or `ExplorationStudios` to list submitted projects or submit educator feedback/rubric scores!**
- **Status**: **PARTIALLY IMPLEMENTED** (learner submission works; educator review is **backend-only**).

## Studio 6: Scenario & Decision Arena (`ExplorationStudios.tsx` -> `scenarios`)
- **Templates Available**: 2 scenarios (`server-scaling-tradeoff`, `grid-energy-management`).
- **Workflow**: Select scenario -> pick Option A/B/C -> write justification -> `Commit Decision` (`POST /api/studios/scenarios`) -> view `reasoning_quality_score` & `outcome_summary`.
- **Persistence**: Saves `ScenarioDecision` + `CognitiveEvidence(evidence_type='scenario')`. Currently `0` rows in `backend/neurotrace.db`.
- **Gap**: Single-step choice rather than multi-level branching tree; no decision tree diagram or counterfactual comparison UI rendered (even though backend returns `counterfactuals`).
- **Status**: **PARTIALLY IMPLEMENTED** (single-step decision + keyword-based quality score works; multi-step branching & decision tree visuals missing).

## Studio 7: Cognitive Investigation & Mastery Stress Test (`ExplorationStudios.tsx` -> `investigation`)
- **Workflow**: Displays `Active Cognitive Debugger` hypotheses (sorted by Shannon-entropy expected information gain), 7-dimension `Mastery Integrity Index` (`provisional` vs `verified`), and `Assemble Adaptive Mission` (`POST /api/studios/cognitive/missions/assemble`).
- **Gap**:
  - Assembled missions display as a 4-step card list, but steps are **not clickable links** to jump directly to the target studio, and there is no "Mark Step Complete" or mission progression tracking in the UI (`current_step_index` in DB is never incremented via API).
  - Active Cognitive Debugger is read-only in the UI (shows hypotheses and recommended diagnostic text, but no inline "Launch Selected Diagnostic" button).
- **Status**: **WORKS FOR READ/ASSEMBLE**, **PARTIALLY IMPLEMENTED** for interactive mission progression.

## Studio 8: Research & Intelligence Lab (`ResearchEducatorLab.tsx`)
- **Educator Experience**: Educator Intelligence Dashboard (cohort KPIs, learner table with `Drill-Down` inline BKT/retention viewer, `Export Cohort CSV`/`JSON`), Unified Model Reliability Center (11-component audit), BKT vs DKT Comparison + `Run DKT Experiment`, Registered Accounts, EdNet Benchmark Pipeline.
- **Student Experience**: Sees Unified Model Reliability Center, BKT vs DKT Comparison, Dataset Provenance, and an access-restricted notice for educator-only tables.
- **Status**: **WORKS END TO END** (with honest `BLOCKED` / `Insufficient Data` labels where data is missing).
