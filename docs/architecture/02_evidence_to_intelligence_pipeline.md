# 2. Evidence-to-Intelligence Pipeline

```mermaid
flowchart LR
    A["Learner Activity (Practice, Experiment, Teach-Back, Concept Map, Debugger, Project, Scenario, Tutor Verify)"] --> B["add_evidence_idempotent() with source_activity_key"]
    B --> C["CognitiveEvidence Table (uq_ce_user_source_key)"]
    C --> D["run_automatic_cognitive_update()"]
    D --> E["BKT Posterior Update (learner_concept_mastery + mastery_snapshots)"]
    D --> F["MisconceptionDiagnosisAgent & CognitiveGraphReasoningAgent"]
    D --> G["MemoryRetentionAgent (R(t) = M0 * exp(-lambda * t))"]
    E & F & G --> H["Learning Digital Twin v3 (7 Dimensions + Epistemic Labels)"]
    H --> I["Explainable AI Investigator (explain_prediction_and_diagnosis)"]
    H --> J["Adaptive Intervention & Mission Orchestration"]
    J --> K["Independent Outcome Measurement (Immediate, Delayed Retest, Transfer)"]
    K --> B
```
