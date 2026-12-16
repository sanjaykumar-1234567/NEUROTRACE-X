def test_phase9_end_to_end_ohms_law_cognitive_loop_and_isolation(client):
    reg_a = client.post(
        "/api/auth/register",
        json={
            "email": "p9_stu_a@test.local",
            "full_name": "Phase9 Student A",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg_a.status_code == 201
    uid_a = reg_a.json()["user"]["id"]
    h_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

    reg_b = client.post(
        "/api/auth/register",
        json={
            "email": "p9_stu_b@test.local",
            "full_name": "Phase9 Student B",
            "password": "password123",
            "role": "learner",
        },
    )
    h_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    concepts = client.get("/api/concepts", headers=h_a).json()
    ohm_c = next(c for c in concepts if c["slug"] == "ohms-law-circuits")

    # 1. Assemble adaptive mission first (so we can verify automatic mission step progression)
    mission = client.post("/api/studios/cognitive/missions/assemble", headers=h_a).json()
    mid = mission["mission_id"]

    # 2. Learner completes Ohm's Law experiment with wrong prediction (predicted 72 instead of 2.0 A -> V*R confusion)
    exp_payload = {
        "concept_id": ohm_c["id"],
        "template_slug": "physics_ohms_law",
        "hypothesis": "I think current equals V * R",
        "parameters": {"voltage": 12, "resistance": 6},
        "predicted_value": 72.0,
        "explanation_text": "Multiplied V and R",
        "conclusion": "Observed 2A instead of 72A",
    }
    exp1 = client.post("/api/studios/experiments", json=exp_payload, headers=h_a)
    assert exp1.status_code == 201
    exp1_data = exp1.json()
    assert exp1_data["prediction_accuracy"] < 0.5
    assert exp1_data["cognitive_update"] is not None
    assert exp1_data["cognitive_update"]["diagnoses_count"] >= 1
    assert "Ohm" in exp1_data["cognitive_update"]["change_explanation"] or len(exp1_data["cognitive_update"]["change_explanation"]) > 10

    # 3. Duplicate rapid evidence submission must be deduplicated
    ev_dup_payload = {
        "concept_id": ohm_c["id"],
        "evidence_type": "independent_followup",
        "written_answer": "I = 12 / 6 = 2 A",
        "explanation_text": "Dividing voltage by resistance",
        "is_correct": True,
    }
    ev1 = client.post("/api/cognitive/evidence", json=ev_dup_payload, headers=h_a)
    assert ev1.status_code == 201
    assert ev1.json()["deduplicated"] is False
    ev2 = client.post("/api/cognitive/evidence", json=ev_dup_payload, headers=h_a)
    assert ev2.status_code == 201
    assert ev2.json()["deduplicated"] is True

    # 4. MisconceptionDiagnosisAgent consumed the experiment evidence (candidate, not confirmed by 1 wrong experiment)
    mc = client.get("/api/cognitive/misconceptions", headers=h_a).json()
    assert any(d["code"] == "MC-PHYS-OHM" for d in mc["diagnoses"])
    ohm_mc = next(d for d in mc["diagnoses"] if d["code"] == "MC-PHYS-OHM")
    assert ohm_mc["status"] == "candidate"  # Never confirmed from 1 weak signal

    # 5. Agent execution logs persisted automatically
    logs = client.get("/api/cognitive/agent-logs", headers=h_a).json()
    assert len(logs) >= 2
    assert any("studio1_experiment" in (l["decision_reason"] or "") for l in logs)

    # 6. Mission progression persists across re-fetch and advances via /advance
    adv = client.post(f"/api/studios/cognitive/missions/{mid}/advance", headers=h_a)
    assert adv.status_code == 200
    assert adv.json()["current_step_index"] >= 1
    missions_refetch = client.get("/api/studios/cognitive/missions", headers=h_a).json()
    assert missions_refetch[0]["current_step_index"] == adv.json()["current_step_index"]

    # 7. Intervention delivery & independent follow-up outcome evaluation
    interventions = client.get("/api/cognitive/interventions", headers=h_a).json()["interventions"]
    assert len(interventions) >= 1
    iv_id = interventions[0]["id"]
    assert client.post(f"/api/cognitive/interventions/{iv_id}/deliver", headers=h_a).json()["status"] == "delivered"
    eval_res = client.post(
        f"/api/cognitive/interventions/{iv_id}/evaluate",
        json={"followup_score": 0.9},
        headers=h_a,
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["status"] == "evaluated"

    # 8. Digital Twin v3 reflects updated studio counts & outcomes
    twin3 = client.get("/api/studios/digital-twin/v3", headers=h_a).json()
    assert twin3["studio_activity_counts"]["experiments"] == 1
    assert twin3["studio_activity_counts"]["interventions"] >= 1

    # 9. Educator project review & revision_requested + Learner isolation
    proj = client.post(
        "/api/studios/projects",
        json={
            "mission_slug": "energy-efficient-building",
            "proposal_text": "Reduce I^2*R",
            "completed_milestones": ["Define load budget"],
            "final_submission": "Initial draft",
            "status": "submitted",
        },
        headers=h_a,
    )
    pid = proj.json()["id"]
    ed_login = client.post(
        "/api/auth/login",
        json={"email": "educator@neurotrace.local", "password": "neurotrace123"},
    )
    h_ed = {"Authorization": f"Bearer {ed_login.json()['access_token']}"}
    rev_req = client.patch(
        f"/api/studios/projects/{pid}/review",
        json={"educator_feedback": "Add voltage drop table", "rubric_score": 0.6, "status": "revision_requested"},
        headers=h_ed,
    )
    assert rev_req.status_code == 200
    assert rev_req.json()["status"] == "revision_requested"

    # Learner B cannot access Learner A's mission, logs, or interventions
    assert client.post(f"/api/studios/cognitive/missions/{mid}/advance", headers=h_b).status_code == 403
    assert client.get(f"/api/cognitive/agent-logs?user_id={uid_a}", headers=h_b).status_code == 403
    assert client.get(f"/api/cognitive/interventions?user_id={uid_a}", headers=h_b).status_code == 403
