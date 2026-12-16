# NEUROTRACE X — Testing & Verification Guide

## 1. Backend Automated Test Suite (`pytest`)
Run all backend unit, regression, isolation, ML pipeline, and integration tests against an isolated temporary SQLite database (`neurotrace_test.db` via `backend/tests/conftest.py`):

```powershell
& "backend\.venv\Scripts\python.exe" -m pytest backend\tests -v
```

Coverage includes:
- **BKT Regression & Atomicity** (`test_bkt_regression.py`): 5-attempt consistency, `insufficient_data` guard, learner isolation, atomic transaction rollback.
- **ML & Audit** (`test_ml_phase2.py`, `test_phase4_audit.py`, `test_phase10_ml_pipeline.py`, `test_phase11_integration.py`): BKT, retention decay, DKT PyTorch LSTM pipeline, EdNet KT1 preprocessing, shadow prediction isolation.
- **Cognitive Studios & Integration** (`test_phase6_neurotrace_x.py`, `test_phase7_studios.py`, `test_phase8_validation.py`, `test_phase9_integration.py`): All learning studios, concept map persistence, semantic contradiction detection, end-to-end cognitive update.
- **Synthetic Cohort & Role Separation** (`test_phase_x_synthetic_and_research.py`, `test_role_based_modules.py`): 20-persona cohort idempotency, real vs. synthetic isolation, educator cohort analytics.
- **Final Intelligence Expansion** (`test_final_intelligence.py`): `source_activity_key` idempotency, 6-stage evidence lineage, XAI investigator, randomized learning experiments + JSON/CSV/HTML report export, 14-step Recursion signature demo, and Adaptive Cognitive Tutor.

## 2. Frontend Automated Test Suite (`Vitest` + `React Testing Library`)
Run without any external browser or Chrome remote-debugging dependency:

```powershell
Push-Location frontend
npm test -- --run
Pop-Location
```

Verifies:
- `normalizeProportion` and `formatPercent` (prevents double-100x percentage bugs).
- `LoadingState`, `EmptyState`, and `ErrorBanner` states.
- All 18 lazy-loaded navigation modules mounting and global scope switching (`My Learning Data` vs. `Synthetic Cohort`).
- Counterfactual simulation and Research Experimentation Studio creation + JSON/CSV/HTML report export triggers.

## 3. Production TypeScript & Bundle Verification
```powershell
Push-Location frontend
npm run build
Pop-Location
```

## 4. Database Integrity & Real Learner Preservation
`backend/neurotrace.db` is backed up before migrations (`backend/neurotrace.db.bak_final`) and verified read-only to preserve all existing real user accounts (`users: 4`, `user_id=3 attempts: 9`) alongside the isolated 20-persona synthetic cohort (`880` attempts, `200` sessions).
