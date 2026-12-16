"""
NEUROTRACE X Tests: Agent-Log 500 Regression, Synthetic Cohort Isolation/Idempotency/Reset,
and Part D Research Intelligence Endpoints (D1-D6).
"""
from __future__ import annotations

from app.database import SessionLocal
from app.models import AgentExecutionLog, User
from app.services.synthetic_cohort import SYNTHETIC_COHORT_TAG


def test_neurotrace_x_agent_log_truncation_safety_and_part_d(client):
    reg_stu = client.post(
        "/api/auth/register",
        json={
            "email": "nx_stu@test.local",
            "full_name": "NX Real Student",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg_stu.status_code == 201
    stu_id = reg_stu.json()["user"]["id"]
    h_stu = {"Authorization": f"Bearer {reg_stu.json()['access_token']}"}

    reg_edu = client.post(
        "/api/auth/register",
        json={
            "email": "nx_edu@test.local",
            "full_name": "NX Educator",
            "password": "password123",
            "role": "educator",
        },
    )
    assert reg_edu.status_code == 201
    h_edu = {"Authorization": f"Bearer {reg_edu.json()['access_token']}"}

    # 1. Regression: truncated invalid JSON in agent_execution_logs must never 500
    db_session = SessionLocal()
    try:
        db_session.add(
            AgentExecutionLog(
                user_id=stu_id,
                orchestrator_run_id="trunc_test",
                agent_name="MisconceptionDiagnosisAgent",
                inputs_summary_json='{"trigger":"test"}',
                outputs_summary_json='{"incomplete": "truncated_json',
                confidence=0.7,
            )
        )
        db_session.commit()
    finally:
        db_session.close()
    logs_res = client.get("/api/cognitive/agent-logs?limit=12", headers=h_stu)
    assert logs_res.status_code == 200
    assert logs_res.json()[0]["outputs_summary"]["truncated_preview"] is not None

    # 2. Synthetic Cohort Seed + Idempotency + Isolation
    s1 = client.post("/api/research/synthetic-cohort/seed", headers=h_edu)
    assert s1.status_code == 200
    assert s1.json()["personas_count"] == 20
    assert s1.json()["attempts_count"] == 880
    assert s1.json()["sessions_count"] == 200
    assert s1.json()["cognitive_evidence_count"] == 320

    s2 = client.post("/api/research/synthetic-cohort/seed", headers=h_edu)
    assert s2.status_code == 200
    assert s2.json()["personas_count"] == 20
    assert s2.json()["attempts_count"] == 880

    # Real educator cohort excludes synthetic personas
    edu_real = client.get("/api/educator/intelligence?cohort=real", headers=h_edu).json()
    assert all("@synthetic.neurotrace.local" not in l["email"] for l in edu_real["learner_summaries"])
    edu_syn = client.get("/api/educator/intelligence?cohort=synthetic", headers=h_edu).json()
    assert edu_syn["cohort_summary"]["registered_learners"] == 20

    # Student can inspect synthetic persona overview, but NOT another real student
    first_syn_id = s1.json()["personas"][0]["user_id"]
    syn_ov = client.get(f"/api/research/synthetic-cohort/persona/{first_syn_id}/overview", headers=h_stu)
    assert syn_ov.status_code == 200
    assert syn_ov.json()["persona"]["cohort_type"] == SYNTHETIC_COHORT_TAG
    assert client.get(f"/api/research/synthetic-cohort/persona/{stu_id}/overview", headers=h_stu).status_code == 404

    # 3. Part D & Overhaul Module endpoints (D1-D6, synthetic scope auth, aggregate, learning paths, experiments)
    concepts = client.get("/api/concepts", headers=h_stu).json()
    cid = concepts[0]["id"]
    assert client.get(f"/api/ml/bkt/mastery?user_id={first_syn_id}", headers=h_stu).status_code == 200
    assert client.get(f"/api/studios/cognitive/debugger?user_id={first_syn_id}", headers=h_stu).status_code == 200
    assert client.get(f"/api/studios/cognitive/mastery-integrity?user_id={first_syn_id}", headers=h_stu).status_code == 200
    assert client.post("/api/adaptive/what-if", json={"concept_id": cid, "user_id": first_syn_id, "daily_practice_minutes": 20, "days_horizon": 7, "assumed_accuracy": 0.75, "revise_after_days": 2, "strengthen_prerequisite_first": False}, headers=h_stu).status_code == 200
    beh_syn = client.get("/api/ml/behaviour/clusters?scope=cohort&cohort=synthetic", headers=h_stu)
    assert beh_syn.status_code == 200
    assert beh_syn.json()["sample_size"] == 200

    agg = client.get("/api/research/synthetic-cohort/aggregate", headers=h_stu)
    assert agg.status_code == 200
    assert agg.json()["attempts_count"] == 880

    ev_syn = client.get("/api/cognitive/evidence?cohort=synthetic&limit=50", headers=h_stu)
    assert ev_syn.status_code == 200
    assert len(ev_syn.json()) == 50

    assert client.get(f"/api/research/learning-paths?cohort=synthetic", headers=h_stu).status_code == 200
    assert client.post("/api/research/experiments", json={"experiment_name": "Test Compare", "dataset_scope": "synthetic_research_cohort", "strategy_a": "bkt", "strategy_b": "dkt"}, headers=h_stu).status_code == 200

    assert client.get(f"/api/research/dependency-propagation?concept_id={cid}&user_id={first_syn_id}", headers=h_stu).status_code == 200
    assert client.get(f"/api/research/counterfactuals?concept_id={cid}&user_id={first_syn_id}", headers=h_stu).status_code == 200
    assert client.get(f"/api/research/concept-stability?user_id={first_syn_id}", headers=h_stu).status_code == 200

    t_list = client.get("/api/research/transfer-challenges", headers=h_stu).json()
    assert len(t_list) >= 3
    t_sub = client.post(
        "/api/research/transfer-challenges/submit",
        json={"challenge_slug": t_list[0]["slug"], "chosen_option": "A", "explanation_text": "Stability preserves equal-key order."},
        headers=h_stu,
    )
    assert t_sub.status_code == 201 or t_sub.status_code == 200
    assert t_sub.json()["is_correct"] is True

    obs = client.get("/api/research/intervention-observatory?cohort=synthetic", headers=h_stu)
    assert obs.status_code == 200
    assert obs.json()["total_interventions"] >= 50

    # 4. Reset deletes ONLY synthetic cohort; real user remains intact
    rst = client.delete("/api/research/synthetic-cohort/reset", headers=h_edu)
    assert rst.status_code == 200
    assert rst.json()["deleted_users"] == 20
    db2 = SessionLocal()
    try:
        assert db2.query(User).filter(User.id == stu_id).first() is not None
    finally:
        db2.close()
