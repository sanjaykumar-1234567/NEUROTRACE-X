import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from ..config import BASE_DIR
from ..models import BenchmarkEvent, ModelExperiment, ModelVersion

CHECKPOINT_DIR = BASE_DIR / "checkpoints"


def _load_torch():
    """Import PyTorch lazily so DLL/App-Control blocks are caught cleanly without crashing the API."""
    import torch
    import torch.nn as nn
    return torch, nn


def _prepare_ednet_sequences(db: Session, min_seq_len: int = 5, max_seq_len: int = 100):
    """
    Build chronological learner interaction sequences from isolated benchmark_events (EdNet KT1).
    Returns (sequences_by_user, skill_to_idx).
    """
    rows = (
        db.query(BenchmarkEvent)
        .filter(
            BenchmarkEvent.source_provenance == "ednet_kt1",
            BenchmarkEvent.correctness.isnot(None),
        )
        .order_by(BenchmarkEvent.external_user_id.asc(), BenchmarkEvent.timestamp.asc())
        .all()
    )
    if not rows:
        return {}, {}

    skill_to_idx: dict[str, int] = {}
    by_user: dict[str, list[tuple[int, int]]] = {}
    for r in rows:
        skill_key = (r.external_concept_id or r.external_question_id).split(";")[0]
        if skill_key not in skill_to_idx:
            skill_to_idx[skill_key] = len(skill_to_idx)
        s_idx = skill_to_idx[skill_key]
        c_val = 1 if r.correctness else 0
        by_user.setdefault(r.external_user_id, []).append((s_idx, c_val))

    filtered = {
        uid: seq[:max_seq_len]
        for uid, seq in by_user.items()
        if len(seq) >= min_seq_len
    }
    return filtered, skill_to_idx


def run_dkt_experiment(
    db: Session,
    epochs: int = 10,
    hidden_dim: int = 64,
    embed_dim: int = 32,
    lr: float = 1e-3,
    seed: int = 42,
) -> ModelExperiment:
    """
    Reproducible PyTorch LSTM-based Deep Knowledge Tracing experiment on EdNet KT1 benchmark sequences.
    Never fabricates training data or metrics; reports blocked status honestly if data or PyTorch DLL is unavailable.
    """
    config = {
        "architecture": "Embedding -> LSTM -> Linear",
        "epochs": epochs,
        "hidden_dim": hidden_dim,
        "embed_dim": embed_dim,
        "learning_rate": lr,
        "seed": seed,
        "split_strategy": "learner_aware_70_15_15_chronological",
    }

    sequences_by_user, skill_to_idx = _prepare_ednet_sequences(db)
    total_events = sum(len(s) for s in sequences_by_user.values())

    if len(sequences_by_user) < 10 or total_events < 100:
        exp = ModelExperiment(
            model_name="dkt_lstm_ednet",
            model_family="dkt",
            model_version="1.0.0",
            dataset_name="ednet_kt1_benchmark",
            sample_size=total_events,
            split_strategy=config["split_strategy"],
            status="blocked_missing_data",
            config_json=json.dumps(config),
            notes=(
                f"Insufficient EdNet KT1 benchmark sequences in database "
                f"({len(sequences_by_user)} learners with >=5 events, {total_events} total events; "
                "need >=10 learners and >=100 events). Download EdNet KT1 CSVs to data/raw/ednet_kt1/ and ingest."
            ),
        )
        db.add(exp)
        db.commit()
        db.refresh(exp)
        return exp

    try:
        torch, nn = _load_torch()
    except Exception as exc:
        exp = ModelExperiment(
            model_name="dkt_lstm_ednet",
            model_family="dkt",
            model_version="1.0.0",
            dataset_name="ednet_kt1_benchmark",
            sample_size=total_events,
            split_strategy=config["split_strategy"],
            status="blocked_environment",
            config_json=json.dumps(config),
            notes=f"PyTorch runtime blocked by host environment policy: {exc}",
        )
        db.add(exp)
        db.commit()
        db.refresh(exp)
        return exp

    # Reproducible PyTorch training pipeline
    torch.manual_seed(seed)
    num_skills = len(skill_to_idx)

    class DKTLSTMModel(nn.Module):
        def __init__(self, n_skills: int, emb_d: int, hid_d: int):
            super().__init__()
            # Interaction tokens: 0 = pad, 1..2*n_skills = skill + correctness*n_skills
            self.embedding = nn.Embedding(2 * n_skills + 1, emb_d, padding_idx=0)
            self.lstm = nn.LSTM(emb_d, hid_d, batch_first=True)
            self.fc = nn.Linear(hid_d, n_skills)

        def forward(self, x_interactions, lengths):
            emb = self.embedding(x_interactions)
            packed = nn.utils.rnn.pack_padded_sequence(
                emb, lengths.cpu(), batch_first=True, enforce_sorted=False
            )
            packed_out, _ = self.lstm(packed)
            out, _ = nn.utils.rnn.pad_packed_sequence(packed_out, batch_first=True, total_length=x_interactions.size(1))
            return self.fc(out)

    # Learner-aware split (no learner appears in more than one split)
    user_ids = sorted(sequences_by_user.keys())
    n_users = len(user_ids)
    n_train = max(1, int(0.70 * n_users))
    n_val = max(1, int(0.15 * n_users))
    train_uids = user_ids[:n_train]
    val_uids = user_ids[n_train : n_train + n_val]
    test_uids = user_ids[n_train + n_val :] or val_uids

    def make_tensors(uids: list[str]):
        max_len = max(len(sequences_by_user[u]) - 1 for u in uids)
        x_in = torch.zeros((len(uids), max_len), dtype=torch.long)
        target_skill = torch.zeros((len(uids), max_len), dtype=torch.long)
        target_y = torch.zeros((len(uids), max_len), dtype=torch.float32)
        mask = torch.zeros((len(uids), max_len), dtype=torch.float32)
        lengths = torch.zeros(len(uids), dtype=torch.long)

        for i, uid in enumerate(uids):
            seq = sequences_by_user[uid]
            seq_len = len(seq) - 1
            lengths[i] = seq_len
            for t in range(seq_len):
                s_t, c_t = seq[t]
                s_next, c_next = seq[t + 1]
                x_in[i, t] = 1 + s_t + c_t * num_skills
                target_skill[i, t] = s_next
                target_y[i, t] = float(c_next)
                mask[i, t] = 1.0
        return x_in, target_skill, target_y, mask, lengths

    x_tr, s_tr, y_tr, m_tr, l_tr = make_tensors(train_uids)
    x_te, s_te, y_te, m_te, l_te = make_tensors(test_uids)

    model = DKTLSTMModel(num_skills, embed_dim, hidden_dim)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.BCEWithLogitsLoss(reduction="none")

    final_loss = 0.0
    model.train()
    for _epoch in range(epochs):
        optimizer.zero_grad()
        logits = model(x_tr, l_tr)  # (B, T, num_skills)
        gathered = logits.gather(2, s_tr.unsqueeze(-1)).squeeze(-1)
        loss = (loss_fn(gathered, y_tr) * m_tr).sum() / m_tr.sum().clamp(min=1.0)
        loss.backward()
        optimizer.step()
        final_loss = float(loss.item())

    model.eval()
    with torch.no_grad():
        test_logits = model(x_te, l_te)
        test_gathered = test_logits.gather(2, s_te.unsqueeze(-1)).squeeze(-1)
        test_probs = torch.sigmoid(test_gathered)[m_te.bool()].cpu().numpy().tolist()
        test_y = y_te[m_te.bool()].cpu().numpy().astype(int).tolist()

    from .ml_metrics import compute_binary_metrics
    eval_metrics = compute_binary_metrics(test_y, test_probs)
    eval_metrics["final_train_loss"] = round(final_loss, 4)

    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    ckpt_path = CHECKPOINT_DIR / "dkt_lstm_ednet.pt"
    torch.save(
        {
            "state_dict": model.state_dict(),
            "num_skills": num_skills,
            "skill_to_idx": skill_to_idx,
            "config": config,
        },
        ckpt_path,
    )

    mv = ModelVersion(
        name="dkt_lstm_ednet",
        version="1.0.0",
        model_type="deep_knowledge_tracing_lstm",
        status="active",
        metrics_json=json.dumps(eval_metrics),
        trained_at=datetime.now(timezone.utc),
    )
    db.add(mv)

    exp = ModelExperiment(
        model_name="dkt_lstm_ednet",
        model_family="dkt",
        model_version="1.0.0",
        dataset_name="ednet_kt1_benchmark",
        sample_size=total_events,
        split_strategy=config["split_strategy"],
        status="trained",
        metrics_json=json.dumps(eval_metrics),
        config_json=json.dumps(config),
        checkpoint_path=str(ckpt_path),
        notes=f"Trained on {len(train_uids)} learners, evaluated on {len(test_uids)} held-out learners.",
        evaluated_at=datetime.now(timezone.utc),
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return exp


def get_dkt_status(db: Session) -> dict:
    latest = (
        db.query(ModelExperiment)
        .filter(ModelExperiment.model_family == "dkt")
        .order_by(ModelExperiment.created_at.desc())
        .first()
    )
    if not latest:
        return {
            "status": "not_run",
            "model_name": "dkt_lstm_ednet",
            "dataset_name": "ednet_kt1_benchmark",
            "checkpoint_available": False,
            "notes": "DKT experiment has not been executed yet. Trigger /api/ml/dkt/run to execute or inspect readiness.",
        }
    return {
        "id": latest.id,
        "status": latest.status,
        "model_name": latest.model_name,
        "model_version": latest.model_version,
        "dataset_name": latest.dataset_name,
        "sample_size": latest.sample_size,
        "split_strategy": latest.split_strategy,
        "metrics": json.loads(latest.metrics_json) if latest.metrics_json else None,
        "config": json.loads(latest.config_json) if latest.config_json else None,
        "checkpoint_available": bool(latest.checkpoint_path and Path(latest.checkpoint_path).exists()),
        "notes": latest.notes,
        "evaluated_at": latest.evaluated_at,
    }
