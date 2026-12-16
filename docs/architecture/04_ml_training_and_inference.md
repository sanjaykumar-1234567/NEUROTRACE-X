# 4. ML Training & Inference Architecture

```mermaid
flowchart TD
    Raw["EdNet KT1 Raw CSVs (100,000 interactions, 348 learners)"] --> Prep["Chronological Learner-Aware Split (Train / Val / Test)"]
    Prep --> BKT_BM["Benchmark BKT (grid-fitted P(L0), P(T), P(G), P(S))"]
    Prep --> DKT_LSTM["PyTorch LSTM Deep Knowledge Tracing"]
    Prep --> Tabular["Feature Engineering (rolling accuracy, latency, elapsed)"]
    Tabular --> LogReg["Logistic Regression Response Predictor"]
    Tabular --> XGB["XGBoost Response Predictor + Gain Feature Importance"]
    Tabular --> KMeans["K-Means Behavioural Clustering (k=4, StandardScaler)"]

    BKT_BM & DKT_LSTM & LogReg & XGB & KMeans --> Eval["Held-Out Evaluation (ROC-AUC, Log Loss, Brier, Accuracy, Silhouette)"]
    Eval --> Registry["model_versions & model_experiments tables + metadata.json"]

    Live["Live NEUROTRACE Learner Attempts (CS / Math / Physics)"] --> LiveBKT["Live BKT Engine (Default Primary Estimator)"]
    Live --> Shadow["Shadow Inference Guard (Curriculum Transfer & Feature Audit)"]
    Registry --> Shadow
    Shadow -->|Explicitly Labeled Shadow / Benchmark Provenance| Twin["Digital Twin & ML Research Center"]
    LiveBKT --> Twin
```
