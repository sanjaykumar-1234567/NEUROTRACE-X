def test_phase6_end_to_end_cognitive_loop_and_isolation(client):
    reg_a = client.post(
        "/api/auth/register",
        json={
            "email": "p6_stu_a@test.local",
            "full_name": "Phase6 Student A",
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
            "email": "p6_stu_b@test.local",
            "full_name": "Phase6 Student B",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg_b.status_code == 201
    h_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    # 1. Submit 1 wrong MCQ with distractor 'A' on NT-PF-002 (Value vs Reference Confusion)
    qs = client.get("/api/questions?concept_slug=programming-fundamentals", headers=h_a).json()
    q_valref = next(q for q in qs if any("mutable list" in q["prompt"] for _ in [1]))
    sess = client.post("/api/sessions", json={"concept_id": q_valref["concept_id"]}, headers=h_a).json()

    att = client.post(
        "/api/attempts",
        json={
            "session_id": sess["id"],
            "question_id": q_valref["id"],
            "submitted_answer": "A",  # Mapped to MC-PF-VALREF
            "response_duration_ms": 7000,
            "confidence_before": 5,  # High confidence + wrong -> false mastery signal
            "hint_used_count": 0,
            "retry_count": 0,
            "answer_changed": False,
        },
        headers=h_a,
    )
    assert att.status_code == 201

    # Single wrong MCQ must be 'candidate', NEVER 'confirmed'
    mc1 = client.get("/api/cognitive/misconceptions", headers=h_a).json()
    assert len(mc1["diagnoses"]) >= 1
    valref_diag = next(d for d in mc1["diagnoses"] if d["code"] == "MC-PF-VALREF")
    assert valref_diag["status"] == "candidate"
    assert valref_diag["evidence_count"] == 1

    # 2. Submit corroborating written_explanation / diagnostic evidence -> promotes to 'confirmed'
    ev_res = client.post(
        "/api/cognitive/evidence",
        json={
            "concept_id": q_valref["concept_id"],
            "session_id": sess["id"],
            "question_id": q_valref["id"],
            "evidence_type": "diagnostic",
            "explanation_text": "I thought Python copies lists on function calls.",
            "is_correct": False,
            "confidence_before": 4,
        },
        headers=h_a,
    )
    assert ev_res.status_code == 201

    mc2 = client.get("/api/cognitive/misconceptions", headers=h_a).json()
    valref_diag2 = next(d for d in mc2["diagnoses"] if d["code"] == "MC-PF-VALREF")
    assert valref_diag2["status"] == "confirmed"
    assert valref_diag2["evidence_count"] >= 2

    # 3. Run full Cognitive Intelligence Orchestrator loop
    orch = client.post("/api/cognitive/orchestrate", headers=h_a)
    assert orch.status_code == 200
    orch_data = orch.json()
    assert len(orch_data["agent_trace"]) == 7
    assert orch_data["recommended_intervention"]["intervention_id"] is not None
    int_id = orch_data["recommended_intervention"]["intervention_id"]

    # Verify agent execution logs persisted
    logs = client.get("/api/cognitive/agent-logs", headers=h_a).json()
    assert len(logs) >= 7

    # 4. Deliver intervention & evaluate independent follow-up outcome
    deliv = client.post(f"/api/cognitive/interventions/{int_id}/deliver", headers=h_a)
    assert deliv.status_code == 200
    assert deliv.json()["status"] == "delivered"

    eval_res = client.post(
        f"/api/cognitive/interventions/{int_id}/evaluate",
        json={"followup_score": 0.85, "transfer_score": 0.75},
        headers=h_a,
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["status"] == "evaluated"

    # 5. Graph Reasoning & Difficulty Forecast
    gr = client.get("/api/cognitive/graph-reasoning", headers=h_a).json()
    assert len(gr["critical_bottlenecks"]) >= 1
    fc = client.get("/api/cognitive/forecast", headers=h_a).json()
    assert len(fc["forecasts"]) >= 1

    # 6. Challenge generation & educator-only review
    ch_res = client.post(
        "/api/cognitive/challenges/generate",
        json={"concept_id": q_valref["concept_id"], "challenge_type": "explanation"},
        headers=h_a,
    )
    assert ch_res.status_code == 201
    ch_id = ch_res.json()["id"]
    assert ch_res.json()["validation_status"] == "pending_review"

    # Learner cannot approve challenge
    assert client.patch(
        f"/api/cognitive/challenges/{ch_id}/review",
        json={"validation_status": "approved"},
        headers=h_a,
    ).status_code == 403

    # Educator can approve challenge
    ed_login = client.post(
        "/api/auth/login",
        json={"email": "educator@neurotrace.local", "password": "neurotrace123"},
    )
    h_ed = {"Authorization": f"Bearer {ed_login.json()['access_token']}"}
    rev = client.patch(
        f"/api/cognitive/challenges/{ch_id}/review",
        json={"validation_status": "approved"},
        headers=h_ed,
    )
    assert rev.status_code == 200
    assert rev.json()["validation_status"] == "approved"

    # 7. Learner B isolation
    assert client.get(f"/api/cognitive/misconceptions?user_id={uid_a}", headers=h_b).status_code == 403
    assert client.post(f"/api/cognitive/orchestrate?user_id={uid_a}", headers=h_b).status_code == 403
    assert client.get(f"/api/cognitive/agent-logs?user_id={uid_a}", headers=h_b).status_code == 403
