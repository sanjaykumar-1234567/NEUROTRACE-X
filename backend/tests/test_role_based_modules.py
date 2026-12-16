def test_educator_cohort_analytics_across_all_modules(client):
    # Register a student and an educator
    stu = client.post(
        "/api/auth/register",
        json={
            "email": "role_stu@test.local",
            "full_name": "Role Student",
            "password": "password123",
            "role": "learner",
        },
    )
    assert stu.status_code == 201
    stu_id = stu.json()["user"]["id"]
    h_stu = {"Authorization": f"Bearer {stu.json()['access_token']}"}

    ed = client.post(
        "/api/auth/register",
        json={
            "email": "role_ed@test.local",
            "full_name": "Role Educator",
            "password": "password123",
            "role": "educator",
        },
    )
    assert ed.status_code == 201
    ed_id = ed.json()["user"]["id"]
    h_ed = {"Authorization": f"Bearer {ed.json()['access_token']}"}

    # Student submits 3 attempts on Programming Fundamentals
    qs = client.get("/api/questions?concept_slug=programming-fundamentals", headers=h_stu).json()
    cid = qs[0]["concept_id"]
    sess = client.post("/api/sessions", json={"concept_id": cid}, headers=h_stu).json()
    for idx, ans in enumerate(["B", "C", "A"]):
        r = client.post(
            "/api/attempts",
            json={
                "session_id": sess["id"],
                "question_id": qs[idx]["id"],
                "submitted_answer": ans,
                "response_duration_ms": 5000,
                "confidence_before": 4,
                "hint_used_count": 1 if idx == 2 else 0,
                "retry_count": 0,
                "answer_changed": False,
            },
            headers=h_stu,
        )
        assert r.status_code == 201

    # Educator intelligence covers all 6 domains and excludes educator's own empty attempts
    intel_res = client.get("/api/educator/intelligence", headers=h_ed)
    assert intel_res.status_code == 200
    intel = intel_res.json()
    assert intel["status"] == "active"
    assert intel["cohort_summary"]["total_attempts"] >= 3
    assert len(intel["recent_activity"]) >= 1
    assert len(intel["concept_mastery_distribution"]) >= 13
    assert "cohort_memory" in intel
    assert len(intel["cohort_memory"]["concept_retention_summary"]) >= 1
    assert "cohort_behaviour" in intel
    assert intel["cohort_behaviour"]["confidence_calibration"]["sample_size"] >= 3
    assert len(intel["cohort_interventions"]) >= 1
    assert all(l["user_id"] != ed_id for l in intel["learner_summaries"])

    # Educator viewing dashboards must not create learner attempts
    ed_attempts = client.get("/api/attempts/history", headers=h_ed).json()
    assert ed_attempts == []

    # Educator can run targeted learner What-If simulation without mutating student's attempts
    sim_res = client.post(
        "/api/adaptive/what-if",
        json={"concept_id": cid, "user_id": stu_id, "daily_practice_minutes": 20, "days_horizon": 5},
        headers=h_ed,
    )
    assert sim_res.status_code == 200
    assert sim_res.json()["status"] == "simulated"
    assert sim_res.json()["is_simulation"] is True
    assert len(client.get("/api/attempts/history", headers=h_stu).json()) == 3

    # Security: Student cannot access educator endpoints or another learner's simulation
    assert client.get("/api/educator/intelligence", headers=h_stu).status_code == 403
    assert client.get("/api/ml/behaviour/clusters?scope=cohort", headers=h_stu).status_code == 403
    assert client.post(
        "/api/adaptive/what-if",
        json={"concept_id": cid, "user_id": 1, "daily_practice_minutes": 20, "days_horizon": 5},
        headers=h_stu,
    ).status_code == 403
