from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..models import BenchmarkEvent, QuestionAttempt
from .ml_behaviour import run_behaviour_clustering
from .ml_calibration import compute_confidence_calibration
from .ml_comparison import evaluate_bkt_on_held_out_data
from .ml_difficulty import run_difficulty_prediction
from .ml_dkt import get_dkt_status
from .ml_retention import validate_retention_against_delayed_attempts
from ml.evaluation.evaluate_all import load_latest_benchmark_report


def build_unified_model_reliability_audit(db: Session, user_id: int | None = None) -> dict:
    """
    Scientific audit across all 11 ML and analytical components in NEUROTRACE.
    Strictly distinguishes implementation, training, evaluation, and output epistemic status
    (Observed, Estimated, Predicted, Hypothetical). Never marks an unevaluated model as validated.
    """
    total_attempts = db.query(QuestionAttempt).count()
    ednet_events = db.query(BenchmarkEvent).filter(BenchmarkEvent.source_provenance == "ednet_kt1").count()
    rated_attempts = db.query(QuestionAttempt).filter(QuestionAttempt.confidence_before.isnot(None)).count()

    bkt_eval = evaluate_bkt_on_held_out_data(db)
    dkt_status = get_dkt_status(db)
    ret_val = validate_retention_against_delayed_attempts(db)
    diff_eval = run_difficulty_prediction(db)
    kmeans_eval = run_behaviour_clustering(db, user_id=None)
    cal_eval = compute_confidence_calibration(db, user_id) if user_id is not None else None
    bench_report = load_latest_benchmark_report()
    bench_dkt = bench_report.get("knowledge_tracing", {}).get("dkt") if bench_report else None
    bench_resp = bench_report.get("response_prediction") if bench_report else None
    bench_cl = bench_report.get("behaviour_clustering") if bench_report else None

    components = [
        {
            "component": "BKT Knowledge Tracing",
            "implementation_status": "Implemented",
            "training_status": "Configured Priors (4-param BKT)",
            "validation_status": "Evaluated" if bkt_eval["status"] == "evaluated" else "Insufficient Data",
            "output_type": "Estimated (Posterior P(L)) / Predicted (Next-step P(C))",
            "dataset_provenance": bkt_eval["dataset_name"],
            "sample_size": bkt_eval["sample_size"],
            "evaluation_methodology": bkt_eval["split_strategy"],
            "metrics": bkt_eval.get("metrics"),
            "last_evaluated_at": bkt_eval.get("evaluated_at"),
            "limitations": "Uses configured priors P(L0)=0.25, P(T)=0.15, P(G)=0.20, P(S)=0.10 rather than EM-fitted parameters.",
        },
        {
            "component": "DKT LSTM Pipeline",
            "implementation_status": "Implemented",
            "training_status": "Trained" if (bench_dkt or dkt_status["status"] == "trained") else "Blocked",
            "validation_status": "Validated for benchmark use" if bench_dkt else ("Evaluated" if dkt_status["status"] == "trained" else "Blocked"),
            "output_type": "Predicted (Sequence Next-Step)",
            "dataset_provenance": "ednet_kt1_benchmark_subset" if bench_dkt else dkt_status.get("dataset_name", "ednet_kt1_benchmark"),
            "sample_size": bench_dkt["metrics"]["sample_size"] if bench_dkt else dkt_status.get("sample_size", ednet_events),
            "evaluation_methodology": "learner_aware_70_15_15_chronological" if bench_dkt else dkt_status.get("split_strategy", "learner_aware_70_15_15_chronological"),
            "metrics": bench_dkt["metrics"] if bench_dkt else dkt_status.get("metrics"),
            "last_evaluated_at": bench_dkt["saved_at"] if bench_dkt else dkt_status.get("evaluated_at"),
            "limitations": (
                "Trained on isolated EdNet KT1 TOEIC benchmark subset; not directly transferable to live CS curriculum without domain adaptation."
                if bench_dkt
                else (dkt_status.get("notes") or "Requires >=10 learners and >=100 EdNet KT1 sequence events.")
            ),
        },
        {
            "component": "Retention & Forgetting Curve",
            "implementation_status": "Implemented",
            "training_status": "Heuristic Prior (Not Fitted)",
            "validation_status": (
                "Experimental (Preliminary)"
                if ret_val["status"] == "preliminary_evaluation"
                else "Insufficient Data"
            ),
            "output_type": "Estimated",
            "dataset_provenance": "neurotrace_learn",
            "sample_size": ret_val["sample_size"],
            "evaluation_methodology": f"Delayed attempt pairs (>={ret_val['min_delay_hours']}h gap)",
            "metrics": {
                "mae": ret_val["mae"],
                "brier_score": ret_val["brier_score"],
                "time_intervals_hours": ret_val["time_intervals_hours"],
            } if ret_val["sample_size"] > 0 else None,
            "last_evaluated_at": datetime.now(timezone.utc).isoformat(),
            "limitations": ret_val["notes"],
        },
        {
            "component": "Logistic Regression Difficulty Baseline",
            "implementation_status": "Implemented",
            "training_status": "Trained" if (bench_resp or diff_eval["status"] == "trained") else "Insufficient Data",
            "validation_status": "Validated for benchmark use" if bench_resp else ("Evaluated" if diff_eval["status"] == "trained" else "Insufficient Data"),
            "output_type": "Predicted (P(Correct) Benchmark / P(Incorrect) Live)",
            "dataset_provenance": "ednet_kt1_benchmark_subset" if bench_resp else "neurotrace_learn",
            "sample_size": bench_resp["test_samples"] if bench_resp else diff_eval["sample_size"],
            "evaluation_methodology": "learner_aware_70_15_15_causal_features" if bench_resp else diff_eval.get("split_strategy", "chronological_75_25_causal_features"),
            "metrics": bench_resp["logistic_regression"]["metrics"] if bench_resp else (diff_eval["models"][0]["metrics"] if diff_eval["status"] == "trained" else None),
            "last_evaluated_at": bench_resp["saved_at"] if bench_resp else (datetime.now(timezone.utc).isoformat() if diff_eval["status"] == "trained" else None),
            "limitations": "Benchmark-trained on EdNet KT1 causal features; live NEUROTRACE corpus remains insufficient." if bench_resp else (diff_eval.get("notes") or "Trained on small causal attempt corpus; monitor class balance."),
        },
        {
            "component": "XGBoost Difficulty Classifier",
            "implementation_status": "Implemented",
            "training_status": "Trained" if (bench_resp or diff_eval["status"] == "trained") else "Insufficient Data",
            "validation_status": "Validated for benchmark use" if bench_resp else ("Evaluated" if diff_eval["status"] == "trained" else "Insufficient Data"),
            "output_type": "Predicted (P(Correct) Benchmark / P(Incorrect) Live)",
            "dataset_provenance": "ednet_kt1_benchmark_subset" if bench_resp else "neurotrace_learn",
            "sample_size": bench_resp["test_samples"] if bench_resp else diff_eval["sample_size"],
            "evaluation_methodology": "learner_aware_70_15_15_causal_features" if bench_resp else diff_eval.get("split_strategy", "chronological_75_25_causal_features"),
            "metrics": bench_resp["xgboost"]["metrics"] if bench_resp else (diff_eval["models"][1]["metrics"] if diff_eval["status"] == "trained" else None),
            "last_evaluated_at": bench_resp["saved_at"] if bench_resp else (datetime.now(timezone.utc).isoformat() if diff_eval["status"] == "trained" else None),
            "limitations": "Benchmark-trained on EdNet KT1 causal features; live NEUROTRACE corpus remains insufficient." if bench_resp else (diff_eval.get("notes") or "Requires larger multi-learner sample for stable generalization."),
        },
        {
            "component": "K-Means Behavioural Clustering",
            "implementation_status": "Implemented",
            "training_status": "Trained" if (bench_cl and bench_cl.get("status") == "trained") or kmeans_eval["status"] == "trained" else "Insufficient Data",
            "validation_status": "Validated for benchmark use" if (bench_cl and bench_cl.get("status") == "trained") else ("Evaluated" if kmeans_eval["status"] == "trained" else "Insufficient Data"),
            "output_type": "Estimated (Observed Pattern Groups)",
            "dataset_provenance": "ednet_kt1_benchmark_subset" if (bench_cl and bench_cl.get("status") == "trained") else "neurotrace_learn",
            "sample_size": bench_cl["train_learners"] if (bench_cl and bench_cl.get("status") == "trained") else kmeans_eval["sample_size"],
            "evaluation_methodology": "Euclidean Silhouette Score + Seed Stability on z-normalized features",
            "metrics": (
                {"selected_k": bench_cl["selected_k"], "silhouette_score": bench_cl["train_silhouette_score"], "stability": bench_cl["seed_stability_agreement"]}
                if (bench_cl and bench_cl.get("status") == "trained")
                else ({"selected_k": kmeans_eval["selected_k"], "silhouette_score": kmeans_eval["silhouette_score"]} if kmeans_eval["status"] == "trained" else None)
            ),
            "last_evaluated_at": bench_cl["saved_at"] if (bench_cl and bench_cl.get("status") == "trained") else (datetime.now(timezone.utc).isoformat() if kmeans_eval["status"] == "trained" else None),
            "limitations": bench_cl.get("disclaimer") if (bench_cl and bench_cl.get("status") == "trained") else (kmeans_eval.get("notes") or kmeans_eval["disclaimer"]),
        },
        {
            "component": "Confidence Calibration",
            "implementation_status": "Implemented",
            "training_status": "Empirical Aggregation",
            "validation_status": (
                "Evaluated"
                if (cal_eval and cal_eval["sample_size"] >= 3) or rated_attempts >= 3
                else "Insufficient Data"
            ),
            "output_type": "Observed (Self-Reported vs Correctness)",
            "dataset_provenance": "neurotrace_learn",
            "sample_size": cal_eval["sample_size"] if cal_eval else rated_attempts,
            "evaluation_methodology": "Brier Score & 5-level reliability diagram",
            "metrics": {"brier_score": cal_eval["brier_score"], "bias_label": cal_eval["bias_label"]}
            if cal_eval and cal_eval["sample_size"] > 0
            else None,
            "last_evaluated_at": datetime.now(timezone.utc).isoformat(),
            "limitations": "Self-reported pre-answer confidence does not measure intelligence or objective mastery.",
        },
        {
            "component": "Learning Friction Analysis",
            "implementation_status": "Implemented",
            "training_status": "Rule-Based Event Scoring",
            "validation_status": "Observed" if total_attempts > 0 else "Insufficient Data",
            "output_type": "Observed / Estimated",
            "dataset_provenance": "neurotrace_learn",
            "sample_size": total_attempts,
            "evaluation_methodology": "Weighted sum of observed errors, hints, retries, answer changes, slow latencies",
            "metrics": None,
            "last_evaluated_at": None,
            "limitations": "Heuristic weights (0.40 error, 0.25 hint, 0.20 retry, 0.15 slow); not empirically fitted.",
        },
        {
            "component": "Adaptive Revision Ranking",
            "implementation_status": "Implemented",
            "training_status": "Rule-Based Multi-Signal Scoring",
            "validation_status": "Experimental",
            "output_type": "Estimated",
            "dataset_provenance": "neurotrace_learn",
            "sample_size": total_attempts,
            "evaluation_methodology": "Weighted combination of BKT gap, retention urgency, recent errors, friction, prerequisites",
            "metrics": None,
            "last_evaluated_at": None,
            "limitations": "Recommendation uplift has not yet been evaluated in an A/B controlled trial.",
        },
        {
            "component": "What-If Learning Simulator",
            "implementation_status": "Implemented",
            "training_status": "Stateless Projection",
            "validation_status": "Experimental (Hypothetical)",
            "output_type": "Hypothetical",
            "dataset_provenance": "neurotrace_learn",
            "sample_size": total_attempts,
            "evaluation_methodology": "Forward BKT + exponential decay simulation under user-specified assumptions",
            "metrics": None,
            "last_evaluated_at": None,
            "limitations": "Hypothetical projections only; not causal guarantees and never persisted as observed data.",
        },
        {
            "component": "Learning Digital Twin",
            "implementation_status": "Implemented",
            "training_status": "Composite Aggregation",
            "validation_status": "Observed + Estimated",
            "output_type": "Observed + Estimated + Predicted",
            "dataset_provenance": "neurotrace_learn",
            "sample_size": total_attempts,
            "evaluation_methodology": "Combines observed attempt facts with BKT, retention, calibration, and friction",
            "metrics": None,
            "last_evaluated_at": None,
            "limitations": "Inherits uncertainty of component models; explicitly flags insufficient-data concepts.",
        },
    ]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_neurotrace_attempts": total_attempts,
        "total_ednet_benchmark_events": ednet_events,
        "components": components,
        "retention_validation": ret_val,
        "bkt_evaluation": bkt_eval,
        "difficulty_evaluation": diff_eval,
        "clustering_evaluation": kmeans_eval,
    }
