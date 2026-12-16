# NEUROTRACE Visualization Inventory (Verified from `Charts.tsx`, `PrerequisiteGraph.tsx`, `ConceptMapCanvas.tsx`, and Section TSX Files)

## 1. Actively Rendered Visualizations

| Visualization | Component | Page & Section | Library / Type | Data Source | Data Nature | Interactive? |
|---|---|---|---|---|---|---|
| **BKT Posterior Progression** | `BktProgressionChart` | Command Center (Student), Knowledge Intelligence (Student) | Recharts `LineChart` | `GET /api/ml/bkt/history` | Model Estimate (`bkt_standard`) vs Observed (`empirical_accuracy`) | Yes (hover tooltip; Knowledge Intelligence filters by clicked graph node) |
| **Knowledge State Radar** | `KnowledgeStateRadarChart` | Command Center (Student -> Digital Twin v3) | Recharts `RadarChart` | `GET /api/studios/digital-twin/v3` | Composite of Observed + Model Estimates across 7 dimensions | Yes (hover tooltip) |
| **Concept Accuracy Bars** | `HorizontalBarChart` | Command Center (Student) | CSS progress bars | `GET /api/analytics/command-center` | Observed (`question_attempts`) | No |
| **Cohort Concept Comparison** | `ConceptComparisonBarChart` | Command Center (Educator), Knowledge Intelligence (Both) | Recharts grouped `BarChart` | `GET /api/educator/intelligence` / `GET /api/ml/bkt/mastery` | Model Estimate (BKT) vs Observed (Empirical) | Yes (hover tooltip) |
| **Prerequisite Knowledge Graph** | `PrerequisiteGraph` | Knowledge Intelligence (Both) | Custom SVG DAG | `GET /api/analytics/knowledge` + BKT/Cohort | Curriculum edges + Observed/Estimated mastery | Yes (zoom, drag-pan, node click updates detail panel & BKT chart) |
| **Concept Mastery Heatmap** | Inline grid | Knowledge Intelligence (Educator) | CSS color-coded grid | `GET /api/educator/intelligence` | Observed empirical accuracy | Yes (click cell selects concept) |
| **Difficulty ROC Curves** | `RocCurveChart` | Knowledge Intelligence (Both), Research & Educator Lab | Recharts `AreaChart` | `GET /api/ml/difficulty`, `GET /api/ml/comparison` | Predicted (`LogReg` & `XGBoost` on `75/25` split) | Yes (hover tooltip; hidden when `< 30` attempts) |
| **Difficulty Confusion Matrices** | `ConfusionMatrixCard` | Knowledge Intelligence (Both), Research & Educator Lab | 2×2 CSS Grid | `GET /api/ml/difficulty`, `GET /api/ml/comparison` | Predicted vs Actual (`TP/FP/FN/TN`) | No |
| **Forgetting Curves** | `ForgettingCurvesChart` | Memory Intelligence (Student) | Recharts multi-line `LineChart` + 70% `ReferenceLine` | `GET /api/ml/retention` | Heuristic Model Estimate `R(t) = M0*exp(-lambda*t)` | Yes (concept toggle pills, horizon selector `24h/48h/72h/168h`, tooltip) |
| **Confidence Calibration** | `CalibrationChart` | Learning Behaviour Lab (Both) | Recharts `LineChart` | `GET /api/analytics/behaviour` / `GET /api/educator/intelligence` | Observed (self-reported confidence vs correctness) | Yes (hover tooltip) |
| **Behaviour Clustering Scatter** | `BehaviourScatterChart` | Learning Behaviour Lab (Both) | Recharts `ScatterChart` | `GET /api/ml/behaviour/clusters` | Model Estimate (K-Means on session features) | Yes (hover tooltip; hidden when `< 6` sessions) |
| **What-If Trajectory Chart** | `WhatIfTrajectoryChart` | Adaptive Learning Studio (Both) | Recharts `LineChart` | `POST /api/adaptive/what-if` | Hypothetical Simulation | Yes (sliders, prerequisite checkbox, `Compare +15m` button, tooltip) |
| **Discovery Simulation Curve** | Inline `LineChart` | Exploration Studios -> Discovery Lab | Recharts `LineChart` | `POST /api/studios/experiments/preview` & `/api/studios/experiments` | Deterministic physics/math/CS simulation | Yes (parameter sliders, template switch, tooltip) |
| **Interactive Concept Map** | `ConceptMapCanvas` | Exploration Studios -> Knowledge Map | Custom SVG Graph Editor | `POST/GET /api/studios/concept-maps` | Observed learner map + reference link comparison | Yes (drag nodes, zoom, pan, add/remove edges, reopen saved maps) |

## 2. Missing / Non-Rendered Visualizations (Mentioned in Prompts, Not Implemented in UI)
1. **No Activity Calendar / Daily Heatmap** in Command Center (only concept breakdown bars/charts exist).
2. **No Decision Tree Diagram** in Scenario Arena (Studio 6 renders option cards + text outcome, not a visual tree).
3. **No Sankey Learning Journey Flow** anywhere in the UI.
4. **No Misconception Co-Occurrence Matrix/Heatmap** in Research & Educator Lab.
5. **No Dedicated Retention Observation vs Prediction Scatter Plot** in Memory Intelligence (only summary metrics `sample_size`, `mae`, `parameters_fitted` are shown in Educator Memory Intelligence).
6. **No Prediction Confidence Intervals** shaded on What-If trajectories.
7. **No Cognitive Timeline Chart**: `CommandCenter` shows `studio_activity_counts` (counters) rather than a chronological timeline of events/mastery/interventions.
