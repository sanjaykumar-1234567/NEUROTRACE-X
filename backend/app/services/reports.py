import csv
import io
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..models import User
from .adaptive_revision import generate_adaptive_revision_plan
from .educator_analytics import build_educator_dashboard
from .ml_bkt import get_learner_bkt_profile
from .ml_calibration import compute_confidence_calibration
from .ml_comparison import get_model_comparison
from .ml_retention import get_learner_retention_profile


def build_learner_report(db: Session, user: User) -> dict:
    bkt = get_learner_bkt_profile(db, user.id)
    retention = get_learner_retention_profile(db, user.id)
    calibration = compute_confidence_calibration(db, user.id)
    revision = generate_adaptive_revision_plan(db, user.id)

    total_attempts = sum(c["attempts_count"] for c in bkt["concepts"])
    total_correct = sum(c["correct_count"] for c in bkt["concepts"])

    return {
        "report_type": "learner_intelligence_report",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "learner": {"id": user.id, "full_name": user.full_name, "email": user.email},
        "measured_overview": {
            "total_attempts": total_attempts,
            "total_correct": total_correct,
            "overall_empirical_accuracy": round(total_correct / total_attempts, 4) if total_attempts > 0 else None,
        },
        "concept_mastery_and_accuracy": bkt["concepts"],
        "estimated_retention": retention["estimates"],
        "confidence_calibration": calibration,
        "revision_recommendations": revision["recommendations"],
        "provenance_note": "Measured values (attempts, empirical accuracy) are strictly separated from model estimates (BKT P(L), heuristic R(t)).",
    }


def export_learner_report_csv(report: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Concept",
        "Observed Attempts",
        "Observed Correct",
        "Measured Empirical Accuracy",
        "Model Estimate: BKT P(L)",
        "BKT Status",
        "Model Estimate: Retention R(t)",
        "Revision Priority Score",
        "Revision Category",
    ])
    ret_by_cid = {e["concept_id"]: e for e in report["estimated_retention"]}
    rev_by_cid = {r["concept_id"]: r for r in report["revision_recommendations"]}
    for c in report["concept_mastery_and_accuracy"]:
        cid = c["concept_id"]
        ret = ret_by_cid.get(cid)
        rev = rev_by_cid.get(cid)
        writer.writerow([
            c["name"],
            c["attempts_count"],
            c["correct_count"],
            c["raw_accuracy"] if c["raw_accuracy"] is not None else "N/A",
            c["p_mastery"],
            c["estimation_status"],
            ret["estimated_retention"] if ret else "N/A",
            rev["priority_score"] if rev else "N/A",
            rev["priority_category"] if rev else "N/A",
        ])
    return buf.getvalue()


def build_educator_report(db: Session) -> dict:
    dashboard = build_educator_dashboard(db)
    comparison = get_model_comparison(db)
    return {
        "report_type": "educator_cohort_report",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cohort_summary": dashboard["cohort_summary"],
        "concept_mastery_distribution": dashboard["concept_mastery_distribution"],
        "common_knowledge_gaps": dashboard["common_knowledge_gaps"],
        "learner_summaries": dashboard["learner_summaries"],
        "model_evidence": comparison["models"],
    }


def export_educator_report_csv(report: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Learner ID",
        "Full Name",
        "Email",
        "Sessions",
        "Attempts",
        "Measured Empirical Accuracy",
        "Model Estimate: Mean BKT P(L)",
        "Learning Friction Score",
        "Confidence Bias",
        "Low Retention Concepts",
    ])
    for l in report["learner_summaries"]:
        writer.writerow([
            l["user_id"],
            l["full_name"],
            l["email"],
            l["sessions_count"],
            l["attempts_count"],
            l["empirical_accuracy"] if l["empirical_accuracy"] is not None else "N/A",
            l["mean_bkt_mastery"] if l["mean_bkt_mastery"] is not None else "N/A",
            l["friction_score"] if l["friction_score"] is not None else "N/A",
            l["calibration_bias"],
            l["low_retention_concepts"],
        ])
    return buf.getvalue()
