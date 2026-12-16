# NEUROTRACE X — Research Validation & Epistemic Rigor

## 1. Epistemic Labeling Across the Platform
Every metric, diagnosis, prediction, and simulation in NEUROTRACE X is explicitly categorized:
- **Observed**: Direct learner attempts, empirical accuracy, response latency, hint/retry counts, delayed-retest outcomes, and transfer task scores.
- **Estimated**: BKT posterior mastery $P(L)$, heuristic retention $R(t)$, diagnostic entropy, and Mastery Integrity Index.
- **Predicted**: Benchmark DKT LSTM, Logistic Regression, and XGBoost response probabilities (labeled with dataset provenance and transfer limitations).
- **Hypothetical**: Counterfactual Learning Lab trajectories and What-If Simulator projections.

## 2. Scientific Model Audit & Reliability Center
Implemented in `backend/app/services/model_audit.py` and surfaced in **ML Research Center**:
- Reports implementation status, training status, validation status, dataset provenance, sample sizes, ROC-AUC, Log Loss, Brier Score, Accuracy, and known limitations.
- Clearly distinguishes `Evaluated`, `Implemented`, `Insufficient Data`, and `Experimental` states without misleading success badges.

## 3. Randomized Synthetic Experiment Engine
Implemented in `backend/app/services/experiment_engine.py` and surfaced in **Research Experimentation Studio**:
- Assigns the 20 isolated `synthetic_research` personas deterministically (seeded RNG) to Treatment vs. Control strategies.
- Computes baseline, immediate post-test, delayed retention, independent transfer, **Cohen's d**, and **95% confidence intervals**.
- Exports structured research reports in **JSON**, **CSV**, and printable **HTML**, always disclosing that results reflect deterministic synthetic assignment rather than real-world clinical proof.
