# 7. 18-Module Frontend Navigation & Data Flow

```mermaid
flowchart LR
    App["App.tsx (18 Lazy-Loaded Modules)"] --> Core["Core Intelligence (10 Modules)"]
    App --> Res["Cognitive Research Labs (8 Modules)"]

    Core --> M1["Command Center (Student / Educator / Signature Demo)"]
    Core --> M2["Learning Studios (8 Studios + Cognitive Tutor)"]
    Core --> M3["Cognitive Intelligence (Twin + Lineage + XAI Investigator)"]
    Core --> M4["Knowledge Graph Explorer"]
    Core --> M5["Memory & Retention Lab"]
    Core --> M6["Prediction & Simulation Lab"]
    Core --> M7["Adaptive Learning Center"]
    Core --> M8["Learning Behaviour Analytics"]
    Core --> M9["ML Research Center"]
    Core --> M10["Educator Intelligence (Educator Role Only)"]

    Res --> R1["Cognitive Dependency Observatory"]
    Res --> R2["Counterfactual Learning Lab"]
    Res --> R3["Knowledge Evolution Observatory"]
    Res --> R4["Cognitive Uncertainty Investigator"]
    Res --> R5["Knowledge Transfer Lab"]
    Res --> R6["Intervention Effectiveness Observatory"]
    Res --> R7["Learning Path Intelligence"]
    Res --> R8["Research Experimentation Studio (Treatment vs Control + Export)"]
```
