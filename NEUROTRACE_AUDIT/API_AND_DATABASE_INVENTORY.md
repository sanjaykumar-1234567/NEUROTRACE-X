# NEUROTRACE API & Database Inventory (Read-Only Verified)

## 1. Live SQLite Database (`backend/neurotrace.db`) — 34 Tables

| Table Name | Row Count | Domain |
|---|---|---|
| `users` | 4 | Core Auth (2 demo + SANJAY learner + SANJAY educator) |
| `courses` | 3 | Multi-subject (`CS-FOUNDATIONS`, `MATH-CORE`, `PHYS-CORE`) |
| `subject_packs` | 3 | Phase 7 Subject Packs |
| `concepts` | 13 | 7 CS + 3 Math + 3 Physics |
| `concept_prerequisites` | 11 | Directed prerequisite DAG |
| `questions` | 21 | Curated CS MCQ bank |
| `learning_sessions` | 3 | Practice sessions |
| `question_attempts` | 9 | Learner MCQ attempts (`user_id=3`) |
| `interaction_events` | 22 | Common Event Schema telemetry |
| `confidence_records` | 9 | Pre-answer confidence (`1..5`) |
| `mastery_snapshots` | 14 | 5 Phase-1 `empirical_accuracy` + 9 Phase-2+ `bkt_standard` |
| `learner_concept_mastery` | 2 | Current BKT state per `(user_id, concept_id)` |
| `retention_estimates` | 2 | Exponential decay `R(t)` estimates |
| `model_versions` | 2 | Registered model versions |
| `bkt_parameters` | 1 | Global default BKT parameters |
| `model_experiments` | 0 | Persisted ML experiment runs |
| `digital_twin_snapshots` | 0 | Saved Digital Twin snapshots |
| `revision_activities` | 0 | Completed revision log |
| `dataset_ingestion_runs` | 0 | EdNet/OULAD ingestion runs |
| `benchmark_events` | 0 | Isolated public benchmark events |
| `misconception_taxonomy` | 11 | 9 CS + 1 Math + 1 Physics misconceptions |
| `question_distractor_misconceptions` | 9 | MCQ distractor -> misconception links |
| `learner_misconception_states` | 0 | Diagnosed learner misconception states |
| `cognitive_evidence` | 8 | Studio 1–6 & written reasoning evidence |
| `intervention_records` | 0 | Contextual bandit intervention logs |
| `generated_challenges` | 0 | Curriculum-grounded challenges |
| `agent_execution_logs` | 0 | Orchestrator agent audit logs |
| `experiment_records` | 3 | Studio 1 experiments |
| `teach_back_sessions` | 0 | Studio 2 Socratic sessions |
| `concept_maps` | 5 | Studio 3 concept maps |
| `debugging_attempts` | 0 | Studio 4 debugging repairs |
| `project_submissions` | 0 | Studio 5 project missions |
| `scenario_decisions` | 0 | Studio 6 scenario decisions |
| `cognitive_missions` | 0 | Studio 7 adaptive missions |

## 2. Backend API Endpoints (Verified across 11 Router Files)
- **`health.py`**: `GET /api/health`
- **`auth.py`**: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `GET /api/users` (educator), `GET /api/learners/me/profile`, `GET /api/learners/{user_id}/profile` (isolated)
- **`curriculum.py`**: `GET /api/courses`, `GET /api/concepts`, `GET /api/questions`, `GET /api/questions/{question_id}`
- **`practice.py`**: `POST /api/sessions`, `GET /api/sessions`, `POST /api/sessions/{id}/end`, `POST /api/confidence`, `POST /api/events/hint`, `POST /api/events/retry`, `POST /api/attempts`, `GET /api/attempts/history`, `GET /api/events/common`
- **`analytics.py`**: `GET /api/analytics/command-center`, `GET /api/analytics/knowledge`, `GET /api/analytics/memory`, `GET /api/analytics/behaviour`
- **`datasets.py`**: `GET /api/datasets/status`, `POST /api/datasets/ingest` (educator), `GET /api/datasets/events` (educator)
- **`ml.py`**: `GET/PUT /api/ml/bkt/parameters`, `GET /api/ml/bkt/mastery`, `GET /api/ml/bkt/history`, `POST /api/ml/bkt/recompute`, `POST /api/ml/dkt/run` (educator), `GET /api/ml/dkt/status`, `GET /api/ml/comparison`, `GET /api/ml/retention`, `GET /api/ml/difficulty`, `GET /api/ml/behaviour/clusters`, `GET /api/ml/calibration`, `GET /api/ml/friction`, `GET /api/ml/digital-twin`, `GET /api/ml/digital-twin/snapshots`, `GET /api/ml/audit`, `GET /api/ml/bkt/evaluate`, `GET /api/ml/retention/validate`
- **`adaptive.py`**: `GET /api/adaptive/revision-plan`, `GET /api/adaptive/practice-recommendations`, `POST /api/adaptive/what-if`, `GET /api/educator/intelligence` (educator)
- **`reports.py`**: `GET /api/reports/learner`, `GET /api/reports/learner/export`, `GET /api/reports/educator` (educator), `GET /api/reports/educator/export` (educator)
- **`cognitive.py`**: `POST /api/cognitive/orchestrate`, `GET /api/cognitive/misconceptions`, `GET /api/cognitive/graph-reasoning`, `GET /api/cognitive/forecast`, `POST /api/cognitive/evidence`, `GET /api/cognitive/interventions`, `POST /api/cognitive/interventions/{id}/deliver`, `POST /api/cognitive/interventions/{id}/evaluate`, `GET /api/cognitive/challenges`, `POST /api/cognitive/challenges/generate`, `PATCH /api/cognitive/challenges/{id}/review` (educator), `GET /api/cognitive/agent-logs`
- **`studios.py`**: `GET /api/subjects`, `GET /api/studios/experiments/templates`, `POST /api/studios/experiments/preview`, `POST/GET /api/studios/experiments`, `POST/GET /api/studios/teach-back`, `POST/GET /api/studios/concept-maps`, `PUT /api/studios/concept-maps/{id}`, `GET /api/studios/debugging/cases`, `POST/GET /api/studios/debugging`, `GET /api/studios/projects/templates`, `POST/GET /api/studios/projects`, `PATCH /api/studios/projects/{id}/review` (educator), `GET /api/studios/scenarios/templates`, `POST/GET /api/studios/scenarios`, `GET /api/studios/cognitive/debugger`, `GET /api/studios/cognitive/mastery-integrity`, `POST/GET /api/studios/cognitive/missions/assemble`, `GET /api/studios/digital-twin/v3`

## 3. README Discrepancies
- `README.md` was last updated in Phase 3 and does **not** document Phase 6 (`/api/cognitive/*`, 7 cognitive tables, 9 agents) or Phase 7–8 (`/api/studios/*`, `/api/subjects`, 8 exploration studios, `recharts` dependency, `ExplorationStudios.tsx`).
