# NEUROTRACE Navigation Inventory (Verified from `frontend/src/App.tsx`)

## 1. Authentication Gate (`AuthGate.tsx`)
When no valid JWT token is present in `localStorage` (`neurotrace_token`), the user sees `AuthGate`:
- **Mode Toggle**: `Sign In` | `Create Account`
- **Registration Fields**: Full Name, Email, Password (`minLength=6`), Role (`learner` | `educator`)
- **Demo Autofill Buttons**: `Demo Learner` (`learner@neurotrace.local`), `Demo Educator` (`educator@neurotrace.local`)

## 2. Sidebar Navigation (`App.tsx`)
All authenticated users share a 7-item left sidebar (collapsible on mobile/tablet via top-bar menu button). Item #6 dynamically changes its label based on `user.role`:

| # | `SectionId` | Learner Label | Educator Label | Component |
|---|---|---|---|---|
| 1 | `command-center` | `Command Center` | `Command Center` | `CommandCenter.tsx` |
| 2 | `exploration` | `Exploration Studios` | `Exploration Studios` | `ExplorationStudios.tsx` |
| 3 | `knowledge` | `Knowledge Intelligence` | `Knowledge Intelligence` | `KnowledgeIntelligence.tsx` |
| 4 | `memory` | `Memory Intelligence` | `Memory Intelligence` | `MemoryIntelligence.tsx` |
| 5 | `behaviour` | `Learning Behaviour Lab` | `Learning Behaviour Lab` | `LearningBehaviourLab.tsx` |
| 6 | `studio` | `Adaptive Learning Studio` | `Educator Intervention Studio` | `AdaptiveLearningStudio.tsx` |
| 7 | `research` | `Research & Educator Lab` | `Research & Educator Lab` | `ResearchEducatorLab.tsx` |

### Sidebar Footer
- Displays `user.full_name`, `user.role` badge (`learner` or `educator`), `user.email`, and `Sign Out` button.
- Top header bar displays active section title, subtitle, and `API Connected` / `API Offline` badge (`/api/health`).

## 3. Sub-Navigation & Tabs Inside Sections

### `ExplorationStudios.tsx` (7 Tabs)
1. `Discovery Lab` (`discovery`)
2. `Teach-Back Lab` (`teach-back`)
3. `Knowledge Map` (`concept-map`)
4. `Debugging Lab` (`debugging`)
5. `Projects & Missions` (`projects`)
6. `Scenario Arena` (`scenarios`)
7. `Cognitive Investigation` (`investigation`)

### `AdaptiveLearningStudio.tsx`
- **Learner Mode**:
  - Top bar: 5-mode Adaptive Practice selector (`mixed_practice`, `weak_concept_reinforcement`, `prerequisite_strengthening`, `revision_practice`, `challenge_practice`), Concept filter dropdown, `Start Practice Session` / `End Session`.
  - Main area: Question workspace + optional post-submission `Written Reasoning (Cognitive Evidence)` box.
  - Right column: `Session History` + `Recent Attempt Log`.
  - Bottom panel: `What-If Learning Simulator` (`Run Projection`, `Compare +15m`).
- **Educator Mode** (`Educator Intervention Studio`):
  - `Cohort Teaching Priorities` cards.
  - `Targeted Learner What-If Intervention Simulator` (select target learner + concept).
  - `Intelligent Challenge Generator & Educator Review` (generate diagnostic challenges, `Approve` pending challenges).

### `ResearchEducatorLab.tsx`
- **Educator-only sections**:
  - `Educator Intelligence Dashboard` (cohort KPIs, learner summary table, `Drill-Down` inline panel, `Export Cohort CSV` / `JSON`).
  - `Registered NEUROTRACE Accounts` directory.
  - `Ingested Benchmark Events` table + `Run EdNet KT1 Subset Ingestion` button.
  - `Run DKT Experiment` button.
- **Shared sections (both roles)**:
  - `Unified Model Reliability Center` (11-component audit table).
  - `Model Intelligence: BKT vs LSTM DKT Comparison`.
  - `Public Benchmark Dataset Pipeline & Provenance` (EdNet KT1 & OULAD status).

## 4. State Reset on Account Switch
- `App.tsx` sets `key={`${user.id}-${user.role}`}` on `<main>` and resets `activeSection` to `'command-center'` on both `handleLogout` and `onAuthenticated`.
- **Gap**: There is no dedicated top-level "My Learning Digital Twin" page; Digital Twin v3 is embedded inside `CommandCenter.tsx`, and there are no separate "Curriculum Explorer" or "Mission and Project Management" sidebar pages for educators (unlike the Phase 7 prompt wishlist; educator project review is backend-only via `PATCH /api/studios/projects/{id}/review`).
