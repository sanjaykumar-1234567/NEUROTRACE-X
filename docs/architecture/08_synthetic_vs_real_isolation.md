# 8. Synthetic vs. Real Learner vs. Benchmark Data Isolation

```mermaid
flowchart TB
    Real["Real NEUROTRACE Learners (user_id=3 etc.)"] --> Guard{"Auth & Provenance Guard"}
    Syn["Synthetic Research Cohort (20 personas, @synthetic.neurotrace.local, synthetic_research)"] --> Guard
    EdNet["EdNet KT1 Benchmark Dataset (TOEIC, data/raw/ednet_kt1)"] --> Train["Offline ML Benchmark Training"]

    Guard -->|Strict Own-User / Educator Check| RealScope["My Learning Data Scope (Real Attempts Only)"]
    Guard -->|resolve_learner_or_synthetic_access()| SynScope["Synthetic Cohort / Persona Scope"]
    Train -->|model_versions & model_experiments| Shadow["Shadow Evaluation Only (Never Mixed with Real Users)"]

    RealScope -.->|Never Mixed| SynScope
    SynScope -.->|Never Used for Real Training| Train
```
