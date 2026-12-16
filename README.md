# NEUROTRACE X — Cognitive Learning Pattern & Knowledge Intelligence Platform

NEUROTRACE X is a full-stack **Cognitive Learning Intelligence Platform** built with **FastAPI + SQLAlchemy + SQLite** and **React + TypeScript + Tailwind CSS + Recharts**. It combines probabilistic knowledge tracing (**BKT**), heuristic forgetting-curve modeling, isolated **EdNet KT1** benchmark ML pipelines (**DKT LSTM**, **Logistic Regression**, **XGBoost**, **K-Means**), multi-agent cognitive diagnosis, an **Adaptive Cognitive Tutor**, and an **18-module visual analytics & research workstation**.

---

## Key Capabilities
- **Unified Evidence-to-Intelligence Pipeline**: Deterministic `source_activity_key` deduplication (`CognitiveEvidence`) → BKT posterior updates → cognitive diagnosis → Learning Digital Twin v3 → adaptive intervention → independent immediate/delayed/transfer outcome measurement, with a **6-stage Evidence Lineage** inspector.
- **Explainable AI Investigator**: Transparent individual factor attribution, global XGBoost gain importance (from EdNet benchmark artifacts), weak prerequisite tracing, missing-evidence warnings, and competing misconception hypotheses—without fabricated SHAP values.
- **Adaptive Cognitive Tutor**: Context-aware tutor inside Learning Studios using live BKT mastery, prerequisite readiness, graduated hints (Levels 1–3), deterministic reasoning contradiction detection, and verification questions that persist idempotently into `CognitiveEvidence`.
- **Treatment-vs-Control Learning Experiment Engine**: Seeded randomized synthetic assignment across 20 isolated personas with Cohen's *d*, 95% confidence intervals, and **JSON / CSV / HTML** research report exports.
- **14-Step Signature End-to-End Recursion Demonstration**: Traces a complete synthetic struggle-to-transfer loop inside Command Center (Synthetic Cohort view).
- **Strict Data & Privacy Isolation**: Real learner accounts (`neurotrace_learn`), the 20-persona `synthetic_research` cohort, and the 100,000-interaction **EdNet KT1** benchmark dataset are strictly separated.

---

## Repository Structure
- `backend/`: FastAPI application, SQLAlchemy models, cognitive agents, ML training/audit pipelines, and `pytest` suite (`backend/tests/`).
- `frontend/`: React 18 + TypeScript + Vite + Tailwind + Recharts application with 18 lazy-loaded modules and `Vitest` + `React Testing Library` suite (`frontend/src/__tests__/`).
- `data/`: `data/raw/ednet_contents/`, `data/raw/ednet_kt1/`, and `data/processed/`.
- `docs/`:
  - [ML Methodology](docs/ML_METHODOLOGY.md)
  - [Data Provenance & Isolation](docs/DATA_PROVENANCE.md)
  - [Research Validation & Epistemic Rigor](docs/RESEARCH_VALIDATION.md)
  - [Testing & Verification Guide](docs/TESTING_AND_VERIFICATION.md)
  - [18-Module Feature Catalog](docs/FEATURE_CATALOG.md)
  - `docs/architecture/`: 8 Mermaid architecture diagrams (`01_system_architecture.md` – `08_synthetic_vs_real_isolation.md`).

---

## Quickstart

### Backend (FastAPI)
```powershell
& "backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

### Frontend (Vite)
```powershell
Push-Location frontend
npm run dev
Pop-Location
```

---

## Automated Quality Assurance

### Backend Suite (`pytest`)
```powershell
& "backend\.venv\Scripts\python.exe" -m pytest backend\tests -v
```

### Frontend Suite (`Vitest` + `React Testing Library`)
```powershell
Push-Location frontend
npm test -- --run
Pop-Location
```

### Production Build
```powershell
Push-Location frontend
npm run build
Pop-Location
```
