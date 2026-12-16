"""
Phase 10 automated tests for dataset schema validation, leakage-safe preprocessing,
DKT/BKT/LogReg/XGBoost/K-Means training, artifact persistence, and API endpoints.
Uses deterministic tmp_path fixtures so real benchmark artifacts and live DB are untouched.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from ml.datasets.ednet_kt1 import load_questions_metadata, prepare_ednet_kt1_subset, validate_kt1_header
from ml.inference.predictor import (
    assign_behaviour_cluster,
    predict_dkt_next_step,
    predict_response_probabilities,
)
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
from ml.training.train_dkt import _collate_batch, train_and_evaluate_dkt
from ml.training.train_response import train_and_evaluate_response_models


def _create_deterministic_ednet_fixture(tmp_path: Path):
    questions_csv = tmp_path / "questions.csv"
    with questions_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["question_id", "bundle_id", "correct_answer", "part", "tags"])
        for q in range(1, 13):
            w.writerow([f"q{q}", f"b{q}", "a", (q % 5) + 1, f"{(q % 4) + 1};10"])

    learners_dir = tmp_path / "learners"
    learners_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    for u in range(1, 25):
        p_csv = learners_dir / f"u{u}.csv"
        with p_csv.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["timestamp", "solving_id", "question_id", "user_answer", "elapsed_time"])
            ts = 1558093217098
            # Write out-of-order timestamps to verify chronological sorting
            rows = []
            for step in range(24):
                qid = f"q{(step % 12) + 1}"
                ans = "a" if rng.random() < (0.75 if u % 2 == 0 else 0.35) else "b"
                rows.append([ts + step * 15000, step + 1, qid, ans, int(rng.integers(2000, 35000))])
            for r in reversed(rows):
                w.writerow(r)
    return questions_csv, learners_dir


def test_phase10_schema_preprocessing_training_and_artifacts(tmp_path: Path):
    # 1. Schema validation
    validate_kt1_header(["timestamp", "solving_id", "question_id", "user_answer", "elapsed_time"])
    with pytest.raises(ValueError):
        validate_kt1_header(["timestamp", "question_id"])

    questions_csv, learners_dir = _create_deterministic_ednet_fixture(tmp_path)
    qmeta = load_questions_metadata(questions_csv)
    assert "q1" in qmeta

    processed_dir = tmp_path / "processed"
    manifest = prepare_ednet_kt1_subset(
        zip_path=tmp_path / "nonexistent.zip",
        learners_dir=learners_dir,
        processed_dir=processed_dir,
        questions_csv=questions_csv,
        max_learners=30,
        min_interactions_per_learner=20,
        max_interactions_total=2000,
    )
    assert manifest["learners_count"] == 24
    assert manifest["interactions_count"] == 24 * 24

    # 2. Chronological ordering & learner-aware split isolation
    by_learner = load_processed_interactions(processed_dir / "ednet_kt1_subset.csv")
    for lid, events in by_learner.items():
        ts_list = [e["timestamp_ms"] for e in events]
        assert ts_list == sorted(ts_list), f"Chronological order violated for {lid}"

    train_ids, val_ids, test_ids = split_learners(list(by_learner.keys()), seed=42)
    assert set(train_ids).isdisjoint(set(val_ids))
    assert set(train_ids).isdisjoint(set(test_ids))
    assert set(val_ids).isdisjoint(set(test_ids))

    # 3. Sequence encoding, padding, masking, BKT & DKT training + inference
    vocab = build_skill_vocab(by_learner, train_ids)
    tr_seqs = encode_and_chunk_sequences(by_learner, train_ids, vocab, max_seq_len=50)
    va_seqs = encode_and_chunk_sequences(by_learner, val_ids, vocab, max_seq_len=50)
    te_seqs = encode_and_chunk_sequences(by_learner, test_ids, vocab, max_seq_len=50)

    x_b, s_b, y_b, m_b, l_b = _collate_batch(tr_seqs[:4], len(vocab))
    assert x_b.shape == m_b.shape
    assert int(m_b.sum().item()) == int(l_b.sum().item())

    bkt_res = fit_and_evaluate_bkt(tr_seqs, te_seqs, max_fit_sequences=20)
    assert bkt_res["sample_size"] > 0
    assert 0.0 <= bkt_res["metrics"]["brier_score"] <= 1.0

    dkt_dir = tmp_path / "artifacts" / "dkt"
    dkt_res = train_and_evaluate_dkt(
        tr_seqs, va_seqs, te_seqs, vocab, epochs=3, batch_size=8, seed=42, artifacts_dir=dkt_dir
    )
    ckpt_path = dkt_dir / "dkt_lstm_ednet.pt"
    assert ckpt_path.exists()
    assert len(dkt_res["training_history"]) == 3
    prob = predict_dkt_next_step([("1", 1), ("2", 0)], "1", ckpt_path=ckpt_path)
    assert 0.0 <= prob <= 1.0

    # 4. Leakage-safe response prediction (LogReg & XGBoost)
    q_rate, s_rate, g_prior = compute_train_priors(by_learner, train_ids)
    X_tr, y_tr = build_causal_response_features(by_learner, train_ids, q_rate, s_rate, g_prior)
    X_va, y_va = build_causal_response_features(by_learner, val_ids, q_rate, s_rate, g_prior)
    X_te, y_te = build_causal_response_features(by_learner, test_ids, q_rate, s_rate, g_prior)
    assert len(X_tr) > 0 and len(X_te) > 0

    resp_dir = tmp_path / "artifacts" / "response"
    resp_res = train_and_evaluate_response_models(
        X_tr, y_tr, X_va, y_va, X_te, y_te, seed=42, artifacts_dir=resp_dir
    )
    assert (resp_dir / "logreg_response.joblib").exists()
    assert (resp_dir / "xgb_response.json").exists()
    assert len(resp_res["xgboost"]["feature_importance"]) > 0
    preds = predict_response_probabilities(X_te[:5], artifacts_dir=resp_dir)
    assert len(preds["logreg_probs"]) == 5
    assert len(preds["xgboost_probs"]) == 5

    # 5. K-Means behaviour clustering + insufficient data guard
    X_cl_tr, _ = build_learner_behaviour_matrix(by_learner, train_ids, min_interactions=10)
    X_cl_te, _ = build_learner_behaviour_matrix(by_learner, test_ids, min_interactions=10)
    cl_dir = tmp_path / "artifacts" / "clustering"
    cl_res = train_and_evaluate_clustering(X_cl_tr, X_cl_te, seed=42, artifacts_dir=cl_dir)
    assert cl_res["status"] == "trained"
    assert (cl_dir / "kmeans_behaviour.joblib").exists()
    assigned = assign_behaviour_cluster(X_cl_te, artifacts_dir=cl_dir)
    assert len(assigned) == len(X_cl_te)

    insuff = train_and_evaluate_clustering(X_cl_tr[:3], X_cl_te, seed=42, artifacts_dir=cl_dir)
    assert insuff["status"] == "insufficient_data"


def test_phase10_missing_dataset_and_research_endpoints(client, tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        prepare_ednet_kt1_subset(
            zip_path=Path("nonexistent_12345.zip"),
            learners_dir=Path("nonexistent_dir_12345"),
            processed_dir=tmp_path / "missing_proc",
        )

    reg = client.post(
        "/api/auth/register",
        json={
            "email": "phase10_student@neurotrace.local",
            "password": "Password123!",
            "full_name": "Phase10 Student",
            "role": "learner",
        },
    )
    assert reg.status_code in (200, 201)
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    rep = client.get("/api/ml/research/benchmark-report", headers=headers)
    assert rep.status_code == 200
    assert rep.json()["status"] in ("available", "not_run")

    # Learner cannot trigger benchmark training
    run_res = client.post("/api/ml/research/run-benchmark", headers=headers)
    assert run_res.status_code == 403
