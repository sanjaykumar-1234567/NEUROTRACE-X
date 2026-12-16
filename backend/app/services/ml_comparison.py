import json
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..models import BenchmarkEvent, ModelExperiment, QuestionAttempt
from .ml_bkt import bkt_step
from .ml_dkt import get_dkt_status
from .ml_metrics import compute_binary_metrics


def evaluate_bkt_on_held_out_data(db: Session) -> dict:
    """
    Evaluate BKT next-step correctness predictions on held-out sequences.
    Prefers EdNet KT1 benchmark sequences if >= 50 events exist; otherwise evaluates on NEUROTRACE learner sequences if >= 10 events exist.
    """
    bench_rows = (
        db.query(BenchmarkEvent)
        .filter(BenchmarkEvent.source_provenance == "ednet_kt1", BenchmarkEvent.correctness.isnot(None))
        .order_by(BenchmarkEvent.external_user_id.asc(), BenchmarkEvent.timestamp.asc())
        .all()
    )

    if len(bench_rows) >= 50:
        dataset_name = "ednet_kt1_benchmark"
        by_user: dict[str, list[tuple[str, bool]]] = {}
        for r in bench_rows:
            skill = (r.external_concept_id or r.external_question_id).split(";")[0]
            by_user.setdefault(r.external_user_id, []).append((skill, bool(r.correctness)))
        user_ids = sorted(by_user.keys())
        held_out_uids = user_ids[int(0.85 * len(user_ids)):] or user_ids
        eval_seqs = {u: by_user[u] for u in held_out_uids}
        split_strategy = "learner_aware_last_15pct_held_out"
    else:
        attempts = (
            db.query(QuestionAttempt)
            .order_by(QuestionAttempt.user_id.asc(), QuestionAttempt.created_at.asc(), QuestionAttempt.id.asc())
            .all()
        )
        if len(attempts) < 10:
            return {
                "model_name": "bkt_standard",
                "model_family": "bkt",
                "model_version": "1.0.0",
                "dataset_name": "neurotrace_learn",
                "sample_size": len(attempts),
                "split_strategy": "chronological_next_step",
                "status": "insufficient_data",
                "metrics": None,
                "notes": f"Only {len(attempts)} NEUROTRACE attempts and {len(bench_rows)} EdNet events available; need >=10 attempts or >=50 benchmark events for held-out evaluation.",
            }
        dataset_name = "neurotrace_learn"
        eval_seqs = {}
        for a in attempts:
            eval_seqs.setdefault(str(a.user_id), []).append((str(a.concept_id), bool(a.is_correct)))
        split_strategy = "chronological_next_step_walk_forward"

    y_true: list[int] = []
    y_prob: list[float] = []
    prediction_vs_actual: list[dict] = []
    p_l0, p_t, p_g, p_s = 0.25, 0.15, 0.20, 0.10

    for uid, seq in eval_seqs.items():
        p_by_skill: dict[str, float] = {}
        for idx, (skill, is_correct) in enumerate(seq):
            p_prev = p_by_skill.get(skill, p_l0)
            p_new, p_pred = bkt_step(p_prev, is_correct, p_t, p_g, p_s)
            p_by_skill[skill] = p_new
            # Evaluate on step >= 1 (walk-forward after at least 1 prior observation)
            if idx >= 1:
                y_true.append(1 if is_correct else 0)
                y_prob.append(p_pred)
                if len(prediction_vs_actual) < 50:
                    prediction_vs_actual.append({
                        "step": idx,
                        "skill": skill,
                        "predicted_correct_prob": round(p_pred, 4),
                        "actual_correct": 1 if is_correct else 0,
                        "posterior_mastery_after": round(p_new, 4),
                    })

    metrics = compute_binary_metrics(y_true, y_prob)
    return {
        "model_name": "bkt_standard",
        "model_family": "bkt",
        "model_version": "1.0.0",
        "dataset_name": dataset_name,
        "sample_size": len(y_true),
        "split_strategy": split_strategy,
        "status": "evaluated",
        "metrics": metrics,
        "prediction_vs_actual": prediction_vs_actual,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "notes": "Walk-forward next-step correctness evaluation using 4-parameter BKT (strictly causal, no future leakage).",
    }


def get_model_comparison(db: Session) -> dict:
    """Return honest side-by-side comparison of BKT vs LSTM DKT."""
    bkt_eval = evaluate_bkt_on_held_out_data(db)
    dkt_status = get_dkt_status(db)

    if bkt_eval["status"] == "evaluated":
        db.add(
            ModelExperiment(
                model_name=bkt_eval["model_name"],
                model_family="bkt",
                model_version=bkt_eval["model_version"],
                dataset_name=bkt_eval["dataset_name"],
                sample_size=bkt_eval["sample_size"],
                split_strategy=bkt_eval["split_strategy"],
                status="trained",
                metrics_json=json.dumps(bkt_eval["metrics"]),
                notes=bkt_eval["notes"],
                evaluated_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    return {
        "comparison_summary": (
            "BKT is an interpretable 4-parameter probabilistic latent-state model per concept/skill, "
            "requiring minimal data and offering transparent parameter semantics (P(L0), P(T), P(G), P(S)). "
            "LSTM-based DKT learns sequential cross-skill representations from large chronological interaction corpora "
            "such as EdNet KT1, but requires substantial sequence volume and PyTorch runtime support."
        ),
        "models": [
            bkt_eval,
            dkt_status,
        ],
    }
