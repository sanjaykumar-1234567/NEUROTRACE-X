# NEUROTRACE Public Dataset Preparation & Provenance

## 1. Primary Dataset: EdNet KT1

- **Official Source**: https://github.com/riiid/ednet
- **Contents Metadata Downloaded & Verified**: `data/raw/ednet_contents/contents/questions.csv` (173,976 bytes zip)

### Verified Fields (Inspected Directly)

1. **EdNet Contents (`questions.csv`)**:
   - `question_id` (e.g., `q1`)
   - `bundle_id` (e.g., `b1`)
   - `explanation_id` (e.g., `e1`)
   - `correct_answer` (e.g., `b`)
   - `part` (integer TOEIC part, e.g., `1`)
   - `tags` (semicolon-separated skill IDs, e.g., `1;2;179;181`)
   - `deployed_at` (Unix timestamp in ms, e.g., `1558093217098`)

2. **EdNet KT1 (`{user_id}.csv`, documented in official `riiid/ednet` `README.md`)**:
   - `timestamp` (Unix timestamp in milliseconds, shifted by fixed offset for privacy)
   - `solving_id` (integer bundle-solving session identifier)
   - `question_id` (`q{integer}`)
   - `user_answer` (`a`..`d`)
   - `elapsed_time` (response duration in milliseconds)

### Missing Fields (Explicitly Preserved as `NULL`, Never Fabricated)

- `confidence_rating` -> `NULL` (not collected in EdNet KT1)
- `hint_usage` -> `NULL` (not collected in EdNet KT1)
- `retry_count` -> `NULL` (not collected in EdNet KT1)
- `attempt_number` -> `NULL` (not explicitly provided in KT1; can only be inferred if needed, kept `NULL` in raw ingestion)
- `prerequisite_relationships` -> Not present in EdNet; never fabricated.

### Transformations & Isolation

- `user_id` from filename `{user_id}.csv` -> `external_user_id` in `benchmark_events` (completely separate from NEUROTRACE `users` table).
- `timestamp` (ms) -> UTC `datetime`.
- `correctness` -> Derived by joining `question_id` with `questions.csv` (`user_answer == correct_answer`); `NULL` if question metadata is unavailable.
- `external_concept_id` -> `tags` from `questions.csv`.
- `source_provenance` -> `"ednet_kt1"`.
- Streaming: Files are read line-by-line via `csv.DictReader` and inserted in batches without loading the full dataset into memory.

### Running Ingestion on a Subset

Place EdNet KT1 `{user_id}.csv` files (or a `.zip` containing them) into `data/raw/ednet_kt1/`, then call `POST /api/datasets/ingest` (as an educator) or run `backend/app/services/dataset_ingestor.py`.

---

## 2. Secondary Dataset: OULAD (Open University Learning Analytics Dataset)

- **Official Source**: https://analyse.kmi.open.ac.uk/open_dataset (redirects to https://research.stem.open.ac.uk/ouanalyse/dataset/)
- **Status**: Inspected; deferred for full ingestion so primary application delivery is not delayed.

### Planned Ingestion Strategy

- Course-level activity and assessment analytics map to `BenchmarkEvent` with `source_provenance = "oulad"`:
  - `studentAssessment.csv` (`id_assessment`, `id_student`, `date_submitted`, `is_banked`, `score`) + `assessments.csv` (`code_module`, `code_presentation`, `assessment_type`, `weight`) -> assessment submission events.
  - `studentVle.csv` (`code_module`, `code_presentation`, `id_student`, `id_site`, `date`, `sum_click`) -> daily VLE interaction aggregates.
- Missing fields (`confidence_rating`, `hint_usage`, `retry_count`, `response_duration_ms`, item-level `submitted_answer`) remain `NULL`.
