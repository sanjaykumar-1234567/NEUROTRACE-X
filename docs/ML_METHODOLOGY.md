# NEUROTRACE X — Machine Learning Methodology

## 1. Live Knowledge Tracing: Bayesian Knowledge Tracing (BKT)
- **Role**: Primary live learner knowledge-state estimator (`backend/app/services/bkt.py`).
- **Parameters**: Prior $P(L_0) = 0.25$, Learn/Transit $P(T) = 0.20$, Guess $P(G) = 0.20$, Slip $P(S) = 0.10$.
- **Distinction**: BKT posterior $P(L_n)$ is persisted in `learner_concept_mastery` and `mastery_snapshots` (`estimation_method = 'bkt_standard'`) and is never conflated with empirical accuracy. Concepts with fewer than 3 observations are flagged `insufficient_data` / provisional.

## 2. Retention & Forgetting Curve Model
- **Model**: $R(t) = M_0 \exp(-\lambda t)$, implemented in `backend/app/services/retention.py`.
- **Epistemic Status**: Heuristic exponential decay unless matched against observed delayed-retest outcomes (`delayed_retest` evidence). Both predicted and observed values are displayed separately.

## 3. Benchmark ML Pipeline (EdNet KT1)
Trained offline on **100,000 real EdNet KT1 interactions across 348 learners** (`backend/ml/artifacts/`), strictly isolated from live NEUROTRACE learners:
- **Benchmark BKT**: Grid-fitted BKT baseline evaluated on chronological learner-aware splits.
- **Deep Knowledge Tracing (DKT)**: PyTorch LSTM sequence model (`backend/ml/dkt_pipeline.py`) trained with padded/masked variable-length sequences and learner-aware train/val/test splits.
- **Logistic Regression & XGBoost**: Tabular response-prediction models with rolling accuracy, response latency, and elapsed features; XGBoost provides **global gain-based feature importance** (`backend/ml/artifacts/response/metadata.json`).
- **K-Means Behavioural Clustering**: Unsupervised clustering ($k=4$, `StandardScaler`) over session accuracy, latency, hint rate, and retry rate, evaluated with silhouette score.

## 4. Explainability & Curriculum Transfer Guard
- **Individual Attribution**: Deterministic evidence-based attribution (`backend/app/services/explainable_ai.py`) combining BKT posterior, empirical accuracy, hint/retry friction, retention $R(t)$, weak upstream prerequisites, and missing-evidence warnings. **No SHAP values are fabricated.**
- **Curriculum Transfer**: EdNet KT1 is TOEIC English data; benchmark models run in explicit **shadow/benchmark provenance** mode and do not silently overwrite live CS/Math/Physics BKT estimates.
