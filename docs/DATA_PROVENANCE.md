# NEUROTRACE X — Data Provenance & Isolation

## 1. Three Strictly Isolated Data Populations

1. **Real NEUROTRACE Users (`neurotrace_learn`, `neurotrace_tutor`, `neurotrace_studio`)**
   - Stored in `users`, `question_attempts`, `learning_sessions`, `learner_concept_mastery`, `mastery_snapshots`, `cognitive_evidence`, and `tutor_interactions`.
   - Protected by strict learner isolation (`assert_learner_access`): Learner A cannot view Learner B's private records. Educators can inspect real cohort aggregates (`cohort=real`).

2. **Synthetic Research Cohort (`synthetic_research`, `@synthetic.neurotrace.local`)**
   - Deterministically seeded (`backend/app/services/synthetic_cohort.py`): **20 distinct personas**, **880 practice attempts**, **200 learning sessions**, **880 confidence records**, and **320+ cognitive evidence records** across 9 evidence types.
   - Accessible through `resolve_learner_or_synthetic_access()` so researchers and learners can explore populated trajectories without compromising real learner privacy or polluting real analytics.

3. **Public Benchmark Datasets (`data/raw/ednet_contents/`, `data/raw/ednet_kt1/`)**
   - **EdNet KT1** (Riiid TOEIC dataset): 100,000 interactions from 348 learners used exclusively for offline ML benchmarking (`model_versions`, `model_experiments`).
   - **OULAD**: Inspected and documented for course-level engagement context; kept separate from question-level knowledge tracing.
   - Missing fields (e.g., confidence ratings, hints, or retries in EdNet KT1) are preserved as `NULL` and never fabricated.

## 2. Idempotent Evidence Provenance
- `CognitiveEvidence` enforces deterministic deduplication via `source_activity_key` and partial unique index `uq_ce_user_source_key(user_id, source_activity_key)` (`backend/app/models.py`, `backend/app/services/cognitive_integration.py`).
