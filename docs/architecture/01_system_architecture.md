# 1. System Architecture (React, FastAPI, SQLite, ML & Cognitive Agents)

```mermaid
flowchart TB
    subgraph Client["Frontend (React 18 + TypeScript + Vite + Tailwind + Recharts)"]
        UI["18-Module Navigation Shell (App.tsx)"]
        Scope["Global Scope Selector: My Learning Data | Synthetic Cohort | Persona"]
        Charts["Recharts + Interactive Knowledge Graph + Concept Map Canvas"]
        API["Typed API Client (frontend/src/services/api.ts)"]
        UI --> Scope --> API
        UI --> Charts
    end

    subgraph Backend["Backend (FastAPI + SQLAlchemy + JWT Auth)"]
        Routers["API Routers: auth, curriculum, practice, ml, adaptive, educator, research, studios, cognitive"]
        Auth["RBAC & Isolation Guard (assert_learner_access / resolve_learner_or_synthetic_access)"]
        Services["Core Services: bkt, retention, digital_twin, explainable_ai, experiment_engine, cognitive_tutor, signature_demo, cognitive_integration"]
        Agents["Cognitive Agents: MisconceptionDiagnosis, Metacognitive, CognitiveGraphReasoning, KnowledgeState, MemoryRetention, InterventionStrategy"]
        Routers --> Auth --> Services --> Agents
    end

    subgraph Storage["Persistence & ML Artifacts"]
        DB[("SQLite (backend/neurotrace.db)")]
        Artifacts["Trained ML Artifacts (backend/ml/artifacts/: DKT LSTM, BKT, LogReg, XGBoost, K-Means)"]
        EdNet[("EdNet KT1 Benchmark Subset (data/raw/ednet_kt1 & ednet_contents)")]
    end

    API -->|HTTP + Bearer JWT| Routers
    Services --> DB
    Services --> Artifacts
    EdNet -->|Offline Benchmark Pipeline| Artifacts
```
