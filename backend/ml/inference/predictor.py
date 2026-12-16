"""Artifact integrity checks and inference helpers for DKT, Response Models, and K-Means."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import joblib
import numpy as np
import torch
import xgboost as xgb

from ..config import CLUSTERING_ARTIFACTS_DIR, DKT_ARTIFACTS_DIR, RESPONSE_ARTIFACTS_DIR
from ..training.train_dkt import DKTLSTMModel


def verify_artifact_inventory() -> dict:
    """Check presence and byte sizes of all Phase 10 trained model artifacts."""
    items = {
        "dkt_checkpoint": DKT_ARTIFACTS_DIR / "dkt_lstm_ednet.pt",
        "dkt_metadata": DKT_ARTIFACTS_DIR / "metadata.json",
        "response_scaler": RESPONSE_ARTIFACTS_DIR / "scaler_response.joblib",
        "response_logreg": RESPONSE_ARTIFACTS_DIR / "logreg_response.joblib",
        "response_xgboost": RESPONSE_ARTIFACTS_DIR / "xgb_response.json",
        "response_metadata": RESPONSE_ARTIFACTS_DIR / "metadata.json",
        "clustering_scaler": CLUSTERING_ARTIFACTS_DIR / "scaler_behaviour.joblib",
        "clustering_kmeans": CLUSTERING_ARTIFACTS_DIR / "kmeans_behaviour.joblib",
        "clustering_metadata": CLUSTERING_ARTIFACTS_DIR / "metadata.json",
    }
    return {
        key: {
            "path": str(path),
            "exists": path.exists(),
            "bytes": path.stat().st_size if path.exists() else 0,
        }
        for key, path in items.items()
    }


def predict_dkt_next_step(
    history: List[Tuple[str, int]],
    next_skill_id: str,
    ckpt_path: Path = DKT_ARTIFACTS_DIR / "dkt_lstm_ednet.pt",
) -> float:
    """
    Predict P(correct) on next_skill_id given prior (skill_id, is_correct) history.
    Uses saved PyTorch DKT checkpoint.
    """
    if not ckpt_path.exists():
        raise FileNotFoundError(f"DKT checkpoint not found at {ckpt_path}")
    if not history:
        raise ValueError("History must contain at least 1 interaction.")

    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    n_skills = int(ckpt["n_skills"])
    skill_vocab: Dict[str, int] = ckpt["skill_vocab"]
    model = DKTLSTMModel(
        n_skills=n_skills,
        embed_dim=int(ckpt["embed_dim"]),
        hidden_dim=int(ckpt["hidden_dim"]),
    )
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    tokens = [
        1 + skill_vocab.get(str(s), 0) + (1 if c else 0) * n_skills
        for s, c in history
    ]
    x = torch.tensor([tokens], dtype=torch.long)
    lengths = torch.tensor([len(tokens)], dtype=torch.long)
    with torch.no_grad():
        logits = model(x, lengths)
        last_logits = logits[0, -1, :]
        target_idx = skill_vocab.get(str(next_skill_id), 0)
        prob = float(torch.sigmoid(last_logits[target_idx]).item())
    return round(prob, 6)


def predict_response_probabilities(
    X_raw: np.ndarray,
    artifacts_dir: Path = RESPONSE_ARTIFACTS_DIR,
) -> dict:
    """Run inference using saved scaler, Logistic Regression, and XGBoost artifacts."""
    scaler = joblib.load(artifacts_dir / "scaler_response.joblib")
    lr_obj = joblib.load(artifacts_dir / "logreg_response.joblib")
    booster = xgb.Booster()
    booster.load_model(str(artifacts_dir / "xgb_response.json"))

    X_norm = (X_raw - scaler["mean"]) / scaler["std"]
    z = np.clip(X_norm @ lr_obj["weights"] + lr_obj["bias"], -20.0, 20.0)
    p_lr = 1.0 / (1.0 + np.exp(-z))
    dmat = xgb.DMatrix(X_norm, feature_names=scaler["feature_names"])
    p_xgb = booster.predict(dmat)
    return {
        "logreg_probs": p_lr.tolist(),
        "xgboost_probs": p_xgb.tolist(),
    }


def assign_behaviour_cluster(
    X_raw: np.ndarray,
    artifacts_dir: Path = CLUSTERING_ARTIFACTS_DIR,
) -> List[int]:
    """Assign learner feature vectors to trained K-Means clusters."""
    scaler = joblib.load(artifacts_dir / "scaler_behaviour.joblib")
    km = joblib.load(artifacts_dir / "kmeans_behaviour.joblib")
    X_norm = (X_raw - scaler["mean"]) / scaler["std"]
    dists = np.stack([np.sum((X_norm - c) ** 2, axis=1) for c in km["centers_norm"]], axis=1)
    return np.argmin(dists, axis=1).astype(int).tolist()
