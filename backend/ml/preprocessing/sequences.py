"""Chronological learner-aware sequence preprocessing for BKT and DKT."""
from __future__ import annotations

import csv
import random
from pathlib import Path
from typing import Dict, List, Tuple


def load_processed_interactions(csv_path: Path) -> Dict[str, List[dict]]:
    """
    Load processed EdNet KT1 interactions grouped by learner_id in chronological order.
    """
    by_learner: Dict[str, List[dict]] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            lid = row["learner_id"]
            by_learner.setdefault(lid, []).append(
                {
                    "learner_id": lid,
                    "timestamp_ms": int(row["timestamp_ms"]),
                    "solving_id": row["solving_id"],
                    "question_id": row["question_id"],
                    "primary_skill_id": row["primary_skill_id"],
                    "part": int(row["part"]) if row.get("part") and row["part"].isdigit() else 0,
                    "is_correct": int(row["is_correct"]),
                    "elapsed_time_ms": int(row["elapsed_time_ms"]),
                }
            )
    for lid in by_learner:
        by_learner[lid].sort(key=lambda r: r["timestamp_ms"])
    return by_learner


def split_learners(
    learner_ids: List[str],
    seed: int = 42,
    train_frac: float = 0.70,
    val_frac: float = 0.15,
) -> Tuple[List[str], List[str], List[str]]:
    """
    Deterministic learner-aware split so no learner appears in more than one split.
    """
    ids = sorted(learner_ids)
    rng = random.Random(seed)
    rng.shuffle(ids)
    n = len(ids)
    n_train = max(1, int(train_frac * n))
    n_val = max(1, int(val_frac * n)) if n >= 3 else 0
    train_ids = ids[:n_train]
    val_ids = ids[n_train : n_train + n_val] if n_val > 0 else ids[:1]
    test_ids = ids[n_train + n_val :] if (n_train + n_val) < n else val_ids
    return train_ids, val_ids, test_ids


def build_skill_vocab(
    by_learner: Dict[str, List[dict]],
    train_ids: List[str],
) -> Dict[str, int]:
    """
    Build skill_id -> integer index (0 reserved for <UNK> unseen skills) using ONLY train_ids.
    """
    skills: set[str] = set()
    for lid in train_ids:
        for ev in by_learner.get(lid, []):
            skills.add(ev["primary_skill_id"])
    vocab: Dict[str, int] = {"<UNK>": 0}
    for idx, skill in enumerate(sorted(skills), start=1):
        vocab[skill] = idx
    return vocab


def encode_and_chunk_sequences(
    by_learner: Dict[str, List[dict]],
    learner_ids: List[str],
    skill_vocab: Dict[str, int],
    max_seq_len: int = 200,
) -> List[List[Tuple[int, int]]]:
    """
    Convert learner interaction lists into chunked sequences of (skill_idx, is_correct).
    Each returned chunk has length >= 2 so next-step prediction has at least 1 target.
    """
    chunks: List[List[Tuple[int, int]]] = []
    for lid in learner_ids:
        seq = [
            (skill_vocab.get(ev["primary_skill_id"], 0), int(ev["is_correct"]))
            for ev in by_learner.get(lid, [])
        ]
        if len(seq) < 2:
            continue
        for start in range(0, len(seq), max_seq_len):
            chunk = seq[start : start + max_seq_len]
            if len(chunk) >= 2:
                chunks.append(chunk)
    return chunks
