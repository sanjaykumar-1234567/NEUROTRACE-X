# 5. Cognitive Agent & Orchestration Sequence

```mermaid
sequenceDiagram
    participant Learner
    participant Studio as Studio / Cognitive Tutor
    participant Int as cognitive_integration.py
    participant DB as SQLite (CognitiveEvidence)
    participant Agents as Cognitive Agents
    participant Twin as Digital Twin v3

    Learner->>Studio: Submit activity / tutor verification
    Studio->>Int: add_evidence_idempotent(source_activity_key)
    Int->>DB: Upsert CognitiveEvidence (unique index)
    Int->>Agents: run_automatic_cognitive_update()
    Agents->>Agents: KnowledgeStateAgent (BKT posterior)
    Agents->>Agents: MisconceptionDiagnosisAgent (multi-signal check)
    Agents->>Agents: CognitiveGraphReasoningAgent (prerequisite trace)
    Agents->>Agents: MemoryRetentionAgent (R(t) decay update)
    Agents->>DB: Persist AgentExecutionLog & MisconceptionHypothesis
    Agents->>Twin: Refresh 7-dimension Mastery Integrity & Epistemic State
    Twin-->>Learner: Updated mastery, explanation & next recommendation
```
