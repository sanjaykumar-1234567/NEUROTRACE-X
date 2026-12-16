"""Reproducible PyTorch LSTM Deep Knowledge Tracing training & checkpointing."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import torch
import torch.nn as nn

from app.services.ml_metrics import compute_binary_metrics
from ..config import DKT_ARTIFACTS_DIR
from .train_bkt import _history_length_breakdown


class DKTLSTMModel(nn.Module):
    def __init__(self, n_skills: int, embed_dim: int = 32, hidden_dim: int = 64, dropout: float = 0.15):
        super().__init__()
        self.n_skills = n_skills
        self.embed_dim = embed_dim
        self.hidden_dim = hidden_dim
        # Token 0 = padding; 1..2*n_skills = (skill_idx + correctness * n_skills) + 1
        self.embedding = nn.Embedding(2 * n_skills + 1, embed_dim, padding_idx=0)
        self.dropout = nn.Dropout(dropout)
        self.lstm = nn.LSTM(embed_dim, hidden_dim, batch_first=True)
        self.fc = nn.Linear(hidden_dim, n_skills)

    def forward(self, x_interactions: torch.Tensor, lengths: torch.Tensor) -> torch.Tensor:
        emb = self.dropout(self.embedding(x_interactions))
        packed = nn.utils.rnn.pack_padded_sequence(
            emb, lengths.cpu(), batch_first=True, enforce_sorted=False
        )
        packed_out, _ = self.lstm(packed)
        out, _ = nn.utils.rnn.pad_packed_sequence(
            packed_out, batch_first=True, total_length=x_interactions.size(1)
        )
        return self.fc(self.dropout(out))


def _collate_batch(seqs: List[List[Tuple[int, int]]], n_skills: int):
    max_len = max(len(s) - 1 for s in seqs)
    bsz = len(seqs)
    x_in = torch.zeros((bsz, max_len), dtype=torch.long)
    target_skill = torch.zeros((bsz, max_len), dtype=torch.long)
    target_y = torch.zeros((bsz, max_len), dtype=torch.float32)
    mask = torch.zeros((bsz, max_len), dtype=torch.float32)
    lengths = torch.zeros(bsz, dtype=torch.long)

    for i, seq in enumerate(seqs):
        seq_len = len(seq) - 1
        lengths[i] = seq_len
        for t in range(seq_len):
            s_t, c_t = seq[t]
            s_next, c_next = seq[t + 1]
            s_t_safe = min(max(0, s_t), n_skills - 1)
            s_next_safe = min(max(0, s_next), n_skills - 1)
            x_in[i, t] = 1 + s_t_safe + c_t * n_skills
            target_skill[i, t] = s_next_safe
            target_y[i, t] = float(c_next)
            mask[i, t] = 1.0
    return x_in, target_skill, target_y, mask, lengths


def _evaluate_dkt_split(
    model: DKTLSTMModel,
    seqs: List[List[Tuple[int, int]]],
    n_skills: int,
    device: torch.device,
    batch_size: int = 64,
) -> Tuple[float, List[int], List[float], List[int]]:
    model.eval()
    loss_fn = nn.BCEWithLogitsLoss(reduction="none")
    total_loss = 0.0
    total_tokens = 0.0
    y_true: List[int] = []
    y_prob: List[float] = []
    steps: List[int] = []

    with torch.no_grad():
        for start in range(0, len(seqs), batch_size):
            batch = seqs[start : start + batch_size]
            x_b, s_b, y_b, m_b, l_b = _collate_batch(batch, n_skills)
            x_b, s_b, y_b, m_b = x_b.to(device), s_b.to(device), y_b.to(device), m_b.to(device)
            logits = model(x_b, l_b)
            gathered = logits.gather(2, s_b.unsqueeze(-1)).squeeze(-1)
            losses = loss_fn(gathered, y_b) * m_b
            total_loss += float(losses.sum().item())
            total_tokens += float(m_b.sum().item())

            probs = torch.sigmoid(gathered).cpu().numpy()
            y_np = y_b.cpu().numpy()
            m_np = m_b.cpu().numpy()
            for r in range(len(batch)):
                seq_len = int(l_b[r].item())
                for t in range(seq_len):
                    if m_np[r, t] > 0.5:
                        y_true.append(int(y_np[r, t]))
                        y_prob.append(float(probs[r, t]))
                        steps.append(t + 1)

    avg_loss = total_loss / max(1.0, total_tokens)
    return avg_loss, y_true, y_prob, steps


def train_and_evaluate_dkt(
    train_seqs: List[List[Tuple[int, int]]],
    val_seqs: List[List[Tuple[int, int]]],
    test_seqs: List[List[Tuple[int, int]]],
    skill_vocab: Dict[str, int],
    epochs: int = 12,
    batch_size: int = 64,
    embed_dim: int = 32,
    hidden_dim: int = 64,
    lr: float = 2e-3,
    seed: int = 42,
    artifacts_dir: Path = DKT_ARTIFACTS_DIR,
) -> dict:
    """
    Train PyTorch LSTM DKT with mini-batches, validation loss tracking, best-val checkpointing,
    and held-out test evaluation.
    """
    t0 = time.perf_counter()
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    n_skills = len(skill_vocab)

    model = DKTLSTMModel(n_skills=n_skills, embed_dim=embed_dim, hidden_dim=hidden_dim).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-5)
    loss_fn = nn.BCEWithLogitsLoss(reduction="none")

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = artifacts_dir / "dkt_lstm_ednet.pt"
    meta_path = artifacts_dir / "metadata.json"

    best_val_loss = float("inf")
    best_epoch = 0
    history: List[dict] = []
    rng = np.random.default_rng(seed)

    for epoch in range(1, epochs + 1):
        model.train()
        order = rng.permutation(len(train_seqs))
        tr_loss_sum = 0.0
        tr_tokens = 0.0

        for start in range(0, len(order), batch_size):
            idxs = order[start : start + batch_size]
            batch = [train_seqs[int(i)] for i in idxs]
            x_b, s_b, y_b, m_b, l_b = _collate_batch(batch, n_skills)
            x_b, s_b, y_b, m_b = x_b.to(device), s_b.to(device), y_b.to(device), m_b.to(device)

            optimizer.zero_grad()
            logits = model(x_b, l_b)
            gathered = logits.gather(2, s_b.unsqueeze(-1)).squeeze(-1)
            loss = (loss_fn(gathered, y_b) * m_b).sum() / m_b.sum().clamp(min=1.0)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()

            tok = float(m_b.sum().item())
            tr_loss_sum += float(loss.item()) * tok
            tr_tokens += tok

        train_loss = tr_loss_sum / max(1.0, tr_tokens)
        val_loss, val_y, val_p, _ = _evaluate_dkt_split(model, val_seqs, n_skills, device, batch_size)
        val_metrics = compute_binary_metrics(val_y, val_p) if val_y else {}
        history.append(
            {
                "epoch": epoch,
                "train_loss": round(train_loss, 4),
                "val_loss": round(val_loss, 4),
                "val_roc_auc": val_metrics.get("roc_auc"),
            }
        )

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_epoch = epoch
            torch.save(
                {
                    "state_dict": model.state_dict(),
                    "n_skills": n_skills,
                    "embed_dim": embed_dim,
                    "hidden_dim": hidden_dim,
                    "skill_vocab": skill_vocab,
                    "best_epoch": best_epoch,
                    "best_val_loss": best_val_loss,
                    "seed": seed,
                },
                ckpt_path,
            )

    # Reload best validation checkpoint for held-out test evaluation
    best_ckpt = torch.load(ckpt_path, map_location=device, weights_only=True)
    model.load_state_dict(best_ckpt["state_dict"])

    t_inf0 = time.perf_counter()
    test_loss, y_test, p_test, steps_test = _evaluate_dkt_split(model, test_seqs, n_skills, device, batch_size)
    inf_ms = (time.perf_counter() - t_inf0) * 1000.0
    test_metrics = compute_binary_metrics(y_test, p_test)
    duration_sec = round(time.perf_counter() - t0, 3)

    metadata = {
        "model_name": "dkt_lstm_ednet",
        "model_version": "2.0.0",
        "device": str(device),
        "n_skills": n_skills,
        "embed_dim": embed_dim,
        "hidden_dim": hidden_dim,
        "epochs": epochs,
        "best_epoch": best_epoch,
        "best_val_loss": round(best_val_loss, 4),
        "test_loss": round(test_loss, 4),
        "training_duration_sec": duration_sec,
        "inference_eval_ms": round(inf_ms, 2),
        "checkpoint_path": str(ckpt_path),
        "checkpoint_bytes": ckpt_path.stat().st_size,
        "training_history": history,
        "metrics": test_metrics,
        "by_history_length": _history_length_breakdown(y_test, p_test, steps_test),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata
