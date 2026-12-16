from datetime import datetime, timedelta, timezone
from app.database import SessionLocal
from app.models import BenchmarkEvent, DatasetIngestionRun, QuestionAttempt


def test_phase4_unified_audit_bkt_eval_and_retention_validation(client):
    ed_login = client.post(
        "/api/auth/login",
        json={"email": "educator@neurotrace.local", "password": "neurotrace123"},
    )
    assert ed_login.status_code == 200
    h_ed = {"Authorization": f"Bearer {ed_login.json()['access_token']}"}

    # 1. Unified ML Audit returns all 11 components
    audit_res = client.get("/api/ml/audit", headers=h_ed)
    assert audit_res.status_code == 200
    audit = audit_res.json()
    assert len(audit["components"]) == 11
    names = {c["component"] for c in audit["components"]}
    assert "BKT Knowledge Tracing" in names
    assert "DKT LSTM Pipeline" in names
    assert "Retention & Forgetting Curve" in names
    assert "What-If Learning Simulator" in names

    # 2. BKT scientific evaluation returns chart-ready contracts
    bkt_eval = client.get("/api/ml/bkt/evaluate", headers=h_ed)
    assert bkt_eval.status_code == 200
    ev = bkt_eval.json()
    assert ev["status"] == "evaluated"
    assert "confusion_matrix" in ev["metrics"]
    assert "f1_score" in ev["metrics"]
    assert "roc_curve" in ev["metrics"]
    assert "reliability_bins" in ev["metrics"]
    assert len(ev["prediction_vs_actual"]) > 0

    # 3. Retention delayed-retest validation with a real delayed attempt (>= 2h gap)
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "p4_ret@test.local",
            "full_name": "P4 Retention",
            "password": "password123",
            "role": "learner",
        },
    )
    h_stu = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    q = client.get("/api/questions?concept_slug=memoization", headers=h_stu).json()[0]
    sess = client.post("/api/sessions", json={"concept_id": q["concept_id"]}, headers=h_stu).json()
    a1 = client.post(
        "/api/attempts",
        json={
            "session_id": sess["id"],
            "question_id": q["id"],
            "submitted_answer": "B",
            "response_duration_ms": 4000,
            "confidence_before": 4,
            "hint_used_count": 0,
            "retry_count": 0,
            "answer_changed": False,
        },
        headers=h_stu,
    ).json()

    # Backdate first attempt by 6 hours in isolated test DB to simulate a genuine delayed retest
    db = SessionLocal()
    try:
        att_row = db.query(QuestionAttempt).filter(QuestionAttempt.id == a1["id"]).first()
        att_row.created_at = datetime.now(timezone.utc) - timedelta(hours=6)
        db.commit()
    finally:
        db.close()

    client.post(
        "/api/attempts",
        json={
            "session_id": sess["id"],
            "question_id": q["id"],
            "submitted_answer": "B",
            "response_duration_ms": 3500,
            "confidence_before": 4,
            "hint_used_count": 0,
            "retry_count": 0,
            "answer_changed": False,
        },
        headers=h_stu,
    )

    ret_val = client.get("/api/ml/retention/validate", headers=h_ed).json()
    assert ret_val["sample_size"] >= 1
    assert ret_val["parameters_fitted"] is False
    assert ret_val["mae"] is not None
    assert len(ret_val["observations_vs_predictions"]) >= 1


def test_phase4_dkt_pytorch_pipeline_on_isolated_benchmark_fixture(client):
    """Verify PyTorch LSTM DKT training & evaluation pipeline end-to-end when >=10 benchmark learners exist."""
    db = SessionLocal()
    try:
        run = DatasetIngestionRun(
            dataset_name="ednet_kt1",
            source_url="https://github.com/riiid/ednet",
            records_processed=120,
            records_inserted=120,
            status="completed",
        )
        db.add(run)
        db.flush()
        base_ts = datetime(2025, 1, 1, tzinfo=timezone.utc)
        for u_idx in range(12):
            for step in range(10):
                db.add(
                    BenchmarkEvent(
                        ingestion_run_id=run.id,
                        source_provenance="ednet_kt1",
                        external_user_id=f"dkt_fixture_u{u_idx}",
                        external_question_id=f"q{(step % 4) + 1}",
                        external_concept_id=str((step % 4) + 1),
                        timestamp=base_ts + timedelta(minutes=step),
                        submitted_answer="a",
                        correctness=((u_idx + step) % 2 == 0),
                        response_duration_ms=10000,
                    )
                )
        db.commit()
    finally:
        db.close()

    ed_login = client.post(
        "/api/auth/login",
        json={"email": "educator@neurotrace.local", "password": "neurotrace123"},
    )
    h_ed = {"Authorization": f"Bearer {ed_login.json()['access_token']}"}
    res = client.post("/api/ml/dkt/run?epochs=3", headers=h_ed)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "trained"
    assert data["metrics"]["sample_size"] > 0
    assert "brier_score" in data["metrics"]
