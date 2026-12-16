r"""
NEUROTRACE Phase 10 Reproducible ML Research Pipeline.

Usage (from repo root):
    backend\.venv\Scripts\python.exe backend\ml\run_pipeline.py --max-learners 800 --max-interactions 100000 --epochs 12
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal
from app.models import ModelExperiment, ModelVersion
from ml.config import (
    DEFAULT_SEED,
    EDNET_KT1_LEARNERS_DIR,
    EDNET_KT1_ZIP,
    EXPERIMENTS_DIR,
    PROCESSED_DATA_DIR,
)
from ml.datasets.ednet_kt1 import download_ednet_kt1, prepare_ednet_kt1_subset
from ml.inference.predictor import verify_artifact_inventory
from ml.preprocessing.behaviour_features import build_learner_behaviour_matrix
from ml.preprocessing.response_features import (
    build_causal_response_features,
    compute_train_priors,
)
from ml.preprocessing.sequences import (
    build_skill_vocab,
    encode_and_chunk_sequences,
    load_processed_interactions,
    split_learners,
)
from ml.training.train_bkt import fit_and_evaluate_bkt
from ml.training.train_clustering import train_and_evaluate_clustering
from ml.training.train_dkt import train_and_evaluate_dkt
from ml.training.train_response import train_and_evaluate_response_models


def _register_model_version(db, name: str, version: str, model_type: str, metrics: dict) -> None:
    existing = db.query(ModelVersion).filter(ModelVersion.name == name, ModelVersion.version == version).first()
    if existing:
        existing.metrics_json = json.dumps(metrics)
        existing.trained_at = datetime.now(timezone.utc)
        existing.status = "benchmark_evaluated"
    else:
        db.add(
            ModelVersion(
                name=name,
                version=version,
                model_type=model_type,
                status="benchmark_evaluated",
                metrics_json=json.dumps(metrics),
                trained_at=datetime.now(timezone.utc),
            )
        )


def run_phase10_pipeline(
    max_learners: int = 800,
    max_interactions: int = 100000,
    epochs: int = 12,
    seed: int = DEFAULT_SEED,
    download_if_missing: bool = True,
    persist_to_db: bool = True,
) -> dict:
    EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)
    processed_csv = PROCESSED_DATA_DIR / "ednet_kt1_subset.csv"
    manifest_path = PROCESSED_DATA_DIR / "ednet_kt1_manifest.json"

    if not processed_csv.exists() or not manifest_path.exists():
        if download_if_missing and not EDNET_KT1_ZIP.exists() and not list(EDNET_KT1_LEARNERS_DIR.glob("*.csv")):
            download_ednet_kt1(EDNET_KT1_ZIP)
        manifest = prepare_ednet_kt1_subset(
            max_learners=max_learners,
            max_interactions_total=max_interactions,
        )
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    by_learner = load_processed_interactions(processed_csv)
    learner_ids = sorted(by_learner.keys())
    train_ids, val_ids, test_ids = split_learners(learner_ids, seed=seed)

    # 1. Knowledge Tracing (BKT vs DKT)
    skill_vocab = build_skill_vocab(by_learner, train_ids)
    train_seqs = encode_and_chunk_sequences(by_learner, train_ids, skill_vocab, max_seq_len=200)
    val_seqs = encode_and_chunk_sequences(by_learner, val_ids, skill_vocab, max_seq_len=200)
    test_seqs = encode_and_chunk_sequences(by_learner, test_ids, skill_vocab, max_seq_len=200)

    bkt_res = fit_and_evaluate_bkt(train_seqs, test_seqs)
    dkt_res = train_and_evaluate_dkt(
        train_seqs=train_seqs,
        val_seqs=val_seqs,
        test_seqs=test_seqs,
        skill_vocab=skill_vocab,
        epochs=epochs,
        seed=seed,
    )

    # 2. Response Prediction (Logistic Regression vs XGBoost)
    q_rate, s_rate, g_prior = compute_train_priors(by_learner, train_ids)
    X_tr, y_tr = build_causal_response_features(by_learner, train_ids, q_rate, s_rate, g_prior)
    X_va, y_va = build_causal_response_features(by_learner, val_ids, q_rate, s_rate, g_prior)
    X_te, y_te = build_causal_response_features(by_learner, test_ids, q_rate, s_rate, g_prior)
    response_res = train_and_evaluate_response_models(X_tr, y_tr, X_va, y_va, X_te, y_te, seed=seed)

    # 3. Behaviour Clustering (K-Means)
    X_cl_tr, _ = build_learner_behaviour_matrix(by_learner, train_ids, min_interactions=10)
    X_cl_te, _ = build_learner_behaviour_matrix(by_learner, test_ids, min_interactions=10)
    clustering_res = train_and_evaluate_clustering(X_cl_tr, X_cl_te, seed=seed)

    experiment_id = f"phase10_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    report = {
        "experiment_id": experiment_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "dataset": manifest,
        "split_summary": {
            "strategy": "learner_aware_70_15_15_chronological",
            "total_learners": len(learner_ids),
            "train_learners": len(train_ids),
            "val_learners": len(val_ids),
            "test_learners": len(test_ids),
            "train_chunks": len(train_seqs),
            "val_chunks": len(val_seqs),
            "test_chunks": len(test_seqs),
            "train_skill_vocab_size": len(skill_vocab),
        },
        "knowledge_tracing": {
            "bkt": bkt_res,
            "dkt": dkt_res,
        },
        "response_prediction": response_res,
        "behaviour_clustering": clustering_res,
        "artifacts_inventory": verify_artifact_inventory(),
        "epistemic_note": (
            "All models in this report were trained and evaluated exclusively on the isolated "
            "EdNet KT1 benchmark subset (TOEIC domain). They are NOT mixed with live NEUROTRACE "
            "CS learner records and must not replace live BKT without curriculum-transfer validation."
        ),
    }

    report_path = EXPERIMENTS_DIR / "latest_benchmark_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    (EXPERIMENTS_DIR / f"{experiment_id}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    if persist_to_db:
        db = SessionLocal()
        try:
            now = datetime.now(timezone.utc)
            exps = [
                ModelExperiment(
                    model_name="bkt_ednet_fitted",
                    model_family="bkt",
                    model_version=bkt_res["model_version"],
                    dataset_name="ednet_kt1_benchmark_subset",
                    sample_size=bkt_res["sample_size"],
                    split_strategy="learner_aware_70_15_15_chronological",
                    status="evaluated",
                    metrics_json=json.dumps(bkt_res["metrics"]),
                    config_json=json.dumps({"fitted_params": bkt_res["fitted_params"], "seed": seed}),
                    notes=bkt_res["limitations"],
                    evaluated_at=now,
                ),
                ModelExperiment(
                    model_name="dkt_lstm_ednet",
                    model_family="dkt",
                    model_version=dkt_res["model_version"],
                    dataset_name="ednet_kt1_benchmark_subset",
                    sample_size=dkt_res["metrics"]["sample_size"],
                    split_strategy="learner_aware_70_15_15_chronological",
                    status="trained",
                    metrics_json=json.dumps(dkt_res["metrics"]),
                    config_json=json.dumps(
                        {
                            "epochs": dkt_res["epochs"],
                            "best_epoch": dkt_res["best_epoch"],
                            "embed_dim": dkt_res["embed_dim"],
                            "hidden_dim": dkt_res["hidden_dim"],
                            "seed": seed,
                        }
                    ),
                    checkpoint_path=dkt_res["checkpoint_path"],
                    notes=(
                        f"Trained on {len(train_ids)} EdNet KT1 learners ({len(train_seqs)} chunks), "
                        f"best val_loss={dkt_res['best_val_loss']} at epoch {dkt_res['best_epoch']}."
                    ),
                    evaluated_at=now,
                ),
                ModelExperiment(
                    model_name="logreg_response_ednet",
                    model_family="response_prediction",
                    model_version=response_res["logistic_regression"]["model_version"],
                    dataset_name="ednet_kt1_benchmark_subset",
                    sample_size=response_res["test_samples"],
                    split_strategy="learner_aware_70_15_15_causal_features",
                    status="trained",
                    metrics_json=json.dumps(response_res["logistic_regression"]["metrics"]),
                    config_json=json.dumps({"tuned_l2": response_res["logistic_regression"]["tuned_l2"], "seed": seed}),
                    checkpoint_path=response_res["logistic_regression"]["artifact_path"],
                    notes="Logistic Regression baseline with strictly causal prior features.",
                    evaluated_at=now,
                ),
                ModelExperiment(
                    model_name="xgb_response_ednet",
                    model_family="response_prediction",
                    model_version=response_res["xgboost"]["model_version"],
                    dataset_name="ednet_kt1_benchmark_subset",
                    sample_size=response_res["test_samples"],
                    split_strategy="learner_aware_70_15_15_causal_features",
                    status="trained",
                    metrics_json=json.dumps(response_res["xgboost"]["metrics"]),
                    config_json=json.dumps({"tuned_max_depth": response_res["xgboost"]["tuned_max_depth"], "seed": seed}),
                    checkpoint_path=response_res["xgboost"]["artifact_path"],
                    notes="XGBoost classifier with strictly causal prior features.",
                    evaluated_at=now,
                ),
            ]
            if clustering_res.get("status") == "trained":
                exps.append(
                    ModelExperiment(
                        model_name="kmeans_behaviour_ednet",
                        model_family="clustering",
                        model_version=clustering_res["model_version"],
                        dataset_name="ednet_kt1_benchmark_subset",
                        sample_size=clustering_res["train_learners"],
                        split_strategy="learner_aware_train_fit_test_eval",
                        status="trained",
                        metrics_json=json.dumps(
                            {
                                "selected_k": clustering_res["selected_k"],
                                "train_silhouette_score": clustering_res["train_silhouette_score"],
                                "test_silhouette_score": clustering_res["test_silhouette_score"],
                                "seed_stability_agreement": clustering_res["seed_stability_agreement"],
                            }
                        ),
                        config_json=json.dumps({"k_grid": [2, 3, 4, 5], "seed": seed}),
                        checkpoint_path=clustering_res["artifact_path"],
                        notes=clustering_res["disclaimer"],
                        evaluated_at=now,
                    )
                )
            for exp in exps:
                db.add(exp)

            _register_model_version(db, "dkt_lstm_ednet", dkt_res["model_version"], "deep_knowledge_tracing_lstm", dkt_res["metrics"])
            _register_model_version(db, "logreg_response_ednet", "1.0.0", "logistic_regression", response_res["logistic_regression"]["metrics"])
            _register_model_version(db, "xgb_response_ednet", "1.0.0", "xgboost_classifier", response_res["xgboost"]["metrics"])
            if clustering_res.get("status") == "trained":
                _register_model_version(
                    db,
                    "kmeans_behaviour_ednet",
                    "1.0.0",
                    "kmeans_clustering",
                    {"silhouette": clustering_res["train_silhouette_score"], "k": clustering_res["selected_k"]},
                )
            db.commit()
        finally:
            db.close()

    return report


def main():
    parser = argparse.ArgumentParser(description="NEUROTRACE Phase 10 ML Research Pipeline")
    parser.add_argument("--max-learners", type=int, default=800)
    parser.add_argument("--max-interactions", type=int, default=100000)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--no-download", action="store_true")
    parser.add_argument("--no-db", action="store_true")
    args = parser.parse_args()

    rep = run_phase10_pipeline(
        max_learners=args.max_learners,
        max_interactions=args.max_interactions,
        epochs=args.epochs,
        seed=args.seed,
        download_if_missing=not args.no_download,
        persist_to_db=not args.no_db,
    )
    print(json.dumps({
        "experiment_id": rep["experiment_id"],
        "learners": rep["dataset"]["learners_count"],
        "interactions": rep["dataset"]["interactions_count"],
        "bkt_auc": rep["knowledge_tracing"]["bkt"]["metrics"].get("roc_auc"),
        "dkt_auc": rep["knowledge_tracing"]["dkt"]["metrics"].get("roc_auc"),
        "logreg_auc": rep["response_prediction"]["logistic_regression"]["metrics"].get("roc_auc"),
        "xgb_auc": rep["response_prediction"]["xgboost"]["metrics"].get("roc_auc"),
        "kmeans_k": rep["behaviour_clustering"].get("selected_k"),
        "kmeans_sil": rep["behaviour_clustering"].get("train_silhouette_score"),
    }, indent=2))


if __name__ == "__main__":
    main()
