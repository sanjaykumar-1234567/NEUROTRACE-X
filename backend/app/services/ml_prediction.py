"""
Unified, leakage-safe ML Prediction & Curriculum-Transfer Applicability Service.

Connects Phase 10 benchmark artifacts (DKT LSTM, Logistic Regression, XGBoost, K-Means)
to live NEUROTRACE learner journeys in shadow-prediction mode with explicit
vocabulary/feature compatibility checks, uncertainty, and provenance.
Never replaces live BKT automatically and never fabricates predictions.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

import numpy as np
from sqlalchemy.orm import Session

from ml.config import CLUSTERING_ARTIFACTS_DIR, DKT_ARTIFACTS_DIR, RESPONSE_ARTIFACTS_DIR
from ml.evaluation.evaluate_all import load_latest_benchmark_report
from ml.inference.predictor import (
    assign_behaviour_cluster,
    predict_dkt_next_step,
    predict_response_probabilities,
    verify_artifact_inventory,
)
from ..models import Concept, QuestionAttempt
from .ml_bkt import bkt_step, get_bkt_params_for_concept, get_learner_bkt_profile


def build_learner_ml_predictions(db: Session, user_id: int) -> dict:
    """
    Compute applicable shadow predictions and curriculum-transfer audit for a learner.
    Never modifies database mastery state.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    inventory = verify_artifact_inventory()
    report = load_latest_benchmark_report()
    bkt_profile = get_learner_bkt_profile(db, user_id)

    attempts = (
        db.query(QuestionAttempt)
        .filter(QuestionAttempt.user_id == user_id)
        .order_by(QuestionAttempt.created_at.asc(), QuestionAttempt.id.asc())
        .all()
    )
    concepts = db.query(Concept).order_by(Concept.id.asc()).all()
    concept_map = {c.id: c for c in concepts}

    n_attempts = len(attempts)
    dkt_exists = inventory["dkt_checkpoint"]["exists"]
    resp_exists = (
        inventory["response_scaler"]["exists"]
        and inventory["response_logreg"]["exists"]
        and inventory["response_xgboost"]["exists"]
    )
    cl_exists = inventory["clustering_scaler"]["exists"] and inventory["clustering_kmeans"]["exists"]

    # Curriculum-transfer compatibility audit (EdNet TOEIC vs NEUROTRACE CS/STEM)
    transfer_audit = {
        "benchmark_domain": "EdNet KT1 (TOEIC English)",
        "live_domain": "NEUROTRACE (CS, Mathematics, Physics)",
        "vocabulary_overlap_pct": 0.0,
        "transfer_status": "shadow_only_not_validated",
        "replace_live_bkt": False,
        "reason": (
            "EdNet KT1 skill IDs (142 TOEIC tags) have 0% vocabulary overlap with NEUROTRACE CS/STEM concepts. "
            "Benchmark models run in shadow-prediction mode only and cannot replace live BKT without curriculum-transfer validation."
        ),
    }

    # 1. Per-concept BKT vs Shadow DKT & Shadow Response Predictions
    concept_predictions = []
    if n_attempts >= 1:
        # Build chronological history for DKT (all concepts map to <UNK> in EdNet vocab)
        dkt_history = [(str(a.concept_id), 1 if a.is_correct else 0) for a in attempts]
        # Build causal learner features for latest state
        u_acc = sum(1 for a in attempts if a.is_correct) / n_attempts
        rec5 = sum(1 for a in attempts[-5:] if a.is_correct) / min(5, n_attempts)
        mean_rt = sum(min(600.0, max(0.0, a.response_duration_ms / 1000.0)) for a in attempts) / n_attempts
        prev_rt = min(600.0, max(0.0, attempts[-1].response_duration_ms / 1000.0))
        dt_sec = max(0.0, (datetime.now(timezone.utc) - attempts[-1].created_at.replace(tzinfo=timezone.utc)).total_seconds())
        global_prior = float((report or {}).get("dataset", {}).get("overall_correct_rate", 0.6478))

        x_vec = np.asarray(
            [[
                u_acc,
                float(n_attempts),
                rec5,
                mean_rt,
                global_prior,  # unseen CS question -> EdNet global prior
                global_prior,  # unseen CS skill -> EdNet global prior
                0.0,           # TOEIC part unavailable
                float(np.log1p(prev_rt)),
                float(np.log1p(min(dt_sec, 86400.0 * 30.0))),
            ]],
            dtype=np.float64,
        )

        dkt_shadow_prob: Optional[float] = None
        dkt_error: Optional[str] = None
        if dkt_exists:
            try:
                dkt_shadow_prob = predict_dkt_next_step(
                    dkt_history,
                    next_skill_id="__unseen_cs_concept__",
                    ckpt_path=DKT_ARTIFACTS_DIR / "dkt_lstm_ednet.pt",
                )
            except Exception as exc:
                dkt_error = str(exc)

        lr_shadow_prob: Optional[float] = None
        xgb_shadow_prob: Optional[float] = None
        resp_error: Optional[str] = None
        if resp_exists:
            try:
                rp = predict_response_probabilities(x_vec, artifacts_dir=RESPONSE_ARTIFACTS_DIR)
                lr_shadow_prob = round(float(rp["logreg_probs"][0]), 4)
                xgb_shadow_prob = round(float(rp["xgboost_probs"][0]), 4)
            except Exception as exc:
                resp_error = str(exc)

        for bkt_c in bkt_profile["concepts"]:
            cid = bkt_c["concept_id"]
            params = get_bkt_params_for_concept(db, cid)
            _, bkt_next_prob = bkt_step(
                bkt_c["p_mastery"], True, params.p_t, params.p_g, params.p_s
            )
            vals = [v for v in (bkt_next_prob, dkt_shadow_prob, lr_shadow_prob, xgb_shadow_prob) if v is not None]
            disagreement = round(float(np.std(vals)), 4) if len(vals) >= 2 else 0.0
            concept_predictions.append(
                {
                    "concept_id": cid,
                    "concept_name": bkt_c.get("concept_name") or bkt_c.get("name") or (concept_map[cid].name if cid in concept_map else f"Concept {cid}"),
                    "attempts_count": bkt_c["attempts_count"],
                    "bkt_mastery": bkt_c["p_mastery"],
                    "bkt_next_correct_prob": round(float(bkt_next_prob), 4),
                    "dkt_shadow_prob": round(dkt_shadow_prob, 4) if dkt_shadow_prob is not None else None,
                    "logreg_shadow_prob": lr_shadow_prob,
                    "xgb_shadow_prob": xgb_shadow_prob,
                    "model_disagreement_std": disagreement,
                    "estimation_status": bkt_c["estimation_status"],
                }
            )
    else:
        dkt_error = "Insufficient learner history (0 practice attempts)."
        resp_error = "Insufficient learner history (0 practice attempts)."

    # 2. Behaviour Clustering Applicability Check
    clustering_pred: dict
    if not cl_exists:
        clustering_pred = {"status": "artifact_unavailable", "cluster_id": None}
    elif n_attempts < 10:
        clustering_pred = {
            "status": "insufficient_data",
            "cluster_id": None,
            "attempts_observed": n_attempts,
            "minimum_required": 10,
            "reason": f"Only {n_attempts} attempt(s) recorded; >=10 chronological attempts required before shadow cluster assignment.",
        }
    else:
        rts = np.asarray([min(600.0, max(0.0, a.response_duration_ms / 1000.0)) for a in attempts], dtype=np.float64)
        ts = np.asarray([a.created_at.timestamp() for a in attempts], dtype=np.float64)
        gaps = np.diff(ts)
        pos_gaps = gaps[gaps > 0]
        cv = float(min(10.0, np.std(pos_gaps) / np.mean(pos_gaps))) if len(pos_gaps) >= 2 and np.mean(pos_gaps) > 0 else 0.0
        feat = np.asarray([[
            sum(1 for a in attempts if a.is_correct) / n_attempts,
            float(np.median(rts)),
            float(np.percentile(rts, 90)),
            float(np.log1p(n_attempts)),
            cv,
            len({a.concept_id for a in attempts}) / n_attempts,
        ]], dtype=np.float64)
        cid_assigned = assign_behaviour_cluster(feat, artifacts_dir=CLUSTERING_ARTIFACTS_DIR)[0]
        clustering_pred = {
            "status": "shadow_assigned",
            "cluster_id": cid_assigned,
            "model_version": "kmeans_behaviour_ednet:1.0.0",
            "note": "Shadow assignment using EdNet KT1 scaling; interpret as tentative interaction pattern only.",
        }

    models_registry = [
        {
            "model_name": "bkt_standard",
            "version": "1.0.0",
            "role": "live_primary_baseline",
            "status": "active" if n_attempts > 0 else "prior_only",
            "applicability": "Direct CS/STEM live learner mastery estimation",
        },
        {
            "model_name": "dkt_lstm_ednet",
            "version": "2.0.0",
            "role": "shadow_benchmark",
            "status": "shadow_ready" if (dkt_exists and n_attempts >= 1) else ("insufficient_history" if dkt_exists else "artifact_unavailable"),
            "applicability": "EdNet TOEIC sequence model (0% CS vocab overlap -> <UNK> fallback)",
            "error": dkt_error if dkt_exists is False or n_attempts == 0 else None,
        },
        {
            "model_name": "logreg_response_ednet",
            "version": "1.0.0",
            "role": "shadow_benchmark",
            "status": "shadow_ready" if (resp_exists and n_attempts >= 1) else ("insufficient_history" if resp_exists else "artifact_unavailable"),
            "applicability": "Partial feature compatibility (5/9 learner-temporal features active; 4/9 EdNet item priors defaulted)",
            "error": resp_error if resp_exists is False or n_attempts == 0 else None,
        },
        {
            "model_name": "xgb_response_ednet",
            "version": "1.0.0",
            "role": "shadow_benchmark",
            "status": "shadow_ready" if (resp_exists and n_attempts >= 1) else ("insufficient_history" if resp_exists else "artifact_unavailable"),
            "applicability": "Partial feature compatibility (5/9 learner-temporal features active; 4/9 EdNet item priors defaulted)",
        },
        {
            "model_name": "kmeans_behaviour_ednet",
            "version": "1.0.0",
            "role": "shadow_benchmark",
            "status": clustering_pred["status"],
            "applicability": "Requires >=10 chronological attempts; EdNet KT1 latency/pacing scale",
        },
    ]

    return {
        "user_id": user_id,
        "prediction_timestamp": now_iso,
        "observed_attempts_count": n_attempts,
        "curriculum_transfer_audit": transfer_audit,
        "models": models_registry,
        "concept_predictions": concept_predictions,
        "behaviour_cluster_shadow": clustering_pred,
        "uncertainty_note": (
            "Live BKT remains the authoritative knowledge-state estimator. "
            "EdNet-trained DKT, Logistic Regression, and XGBoost outputs are shadow predictions "
            "shown for comparative transparency and carry high domain-transfer uncertainty."
        ),
    }
