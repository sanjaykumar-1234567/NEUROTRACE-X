def test_phase3_empty_and_insufficient_states(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "p3_empty@test.local",
            "full_name": "Phase3 Empty",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg.status_code == 201
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    rev = client.get("/api/adaptive/revision-plan", headers=h)
    assert rev.status_code == 200
    assert rev.json()["status"] == "insufficient_data"
    assert rev.json()["recommendations"] == []

    sim = client.post(
        "/api/adaptive/what-if",
        json={"concept_id": 1, "daily_practice_minutes": 20, "days_horizon": 5},
        headers=h,
    )
    assert sim.status_code == 200
    assert sim.json()["status"] == "insufficient_data"
    assert sim.json()["is_simulation"] is True


def test_phase3_adaptive_revision_practice_simulator_and_reports(client):
    reg_a = client.post(
        "/api/auth/register",
        json={
            "email": "p3_learner_a@test.local",
            "full_name": "Phase3 Learner A",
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
            "email": "p3_learner_b@test.local",
            "full_name": "Phase3 Learner B",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg_b.status_code == 201
    h_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    # Submit 3 attempts on Recursion (1 correct, 2 incorrect)
    questions = client.get("/api/questions?concept_slug=recursion", headers=h_a).json()
    cid = questions[0]["concept_id"]
    sess = client.post("/api/sessions", json={"concept_id": cid}, headers=h_a).json()
    for idx, ans in enumerate(["B", "A", "A"]):
        res = client.post(
            "/api/attempts",
            json={
                "session_id": sess["id"],
                "question_id": questions[idx]["id"],
                "submitted_answer": ans,
                "response_duration_ms": 8000,
                "confidence_before": 4,
                "hint_used_count": 1 if idx > 0 else 0,
                "retry_count": 0,
                "answer_changed": False,
            },
            headers=h_a,
        )
        assert res.status_code == 201

    # 1. Adaptive Revision Plan
    rev = client.get("/api/adaptive/revision-plan", headers=h_a).json()
    assert rev["status"] == "active"
    assert len(rev["recommendations"]) >= 1
    rec_top = rev["recommendations"][0]
    assert rec_top["priority_score"] > 0
    assert "measured" in rec_top["supporting_evidence"]
    assert "model_estimates" in rec_top["supporting_evidence"]

    # 2. All 5 Adaptive Practice Modes
    for mode in (
        "weak_concept_reinforcement",
        "prerequisite_strengthening",
        "mixed_practice",
        "revision_practice",
        "challenge_practice",
    ):
        pr = client.get(f"/api/adaptive/practice-recommendations?mode={mode}&limit=3", headers=h_a)
        assert pr.status_code == 200
        assert pr.json()["mode"] == mode
        assert len(pr.json()["recommendations"]) == 3
        assert len(pr.json()["recommendations"][0]["selection_reason"]) > 0

    # 3. What-If Simulator must NOT mutate attempts or BKT mastery
    bkt_before = client.get("/api/ml/bkt/mastery", headers=h_a).json()
    sim = client.post(
        "/api/adaptive/what-if",
        json={
            "concept_id": cid,
            "daily_practice_minutes": 20,
            "days_horizon": 7,
            "assumed_accuracy": 0.8,
            "revise_after_days": 2,
            "strengthen_prerequisite_first": True,
        },
        headers=h_a,
    )
    assert sim.status_code == 200
    sim_data = sim.json()
    assert sim_data["status"] == "simulated"
    assert sim_data["is_simulation"] is True
    assert len(sim_data["trajectory"]) == 8  # Day 0..7
    bkt_after = client.get("/api/ml/bkt/mastery", headers=h_a).json()
    assert bkt_before == bkt_after

    # 4. Retention includes urgency & suggested next revision date
    ret = client.get("/api/ml/retention", headers=h_a).json()
    assert len(ret["estimates"]) >= 1
    assert ret["estimates"][0]["revision_urgency"] in ("high", "moderate", "low")
    assert "suggested_next_revision_at" in ret["estimates"][0]

    # 5. Learner Report JSON + CSV export + Isolation
    rep_json = client.get("/api/reports/learner", headers=h_a)
    assert rep_json.status_code == 200
    assert rep_json.json()["measured_overview"]["total_attempts"] == 3

    rep_csv = client.get("/api/reports/learner/export?format=csv", headers=h_a)
    assert rep_csv.status_code == 200
    assert "text/csv" in rep_csv.headers["content-type"]
    assert "Measured Empirical Accuracy" in rep_csv.text

    assert client.get(f"/api/reports/learner?user_id={uid_a}", headers=h_b).status_code == 403
    assert client.get(f"/api/adaptive/revision-plan?user_id={uid_a}", headers=h_b).status_code == 403

    # 6. Educator Intelligence & Educator Report Authorization
    assert client.get("/api/educator/intelligence", headers=h_a).status_code == 403
    assert client.get("/api/reports/educator", headers=h_a).status_code == 403

    ed_login = client.post(
        "/api/auth/login",
        json={"email": "educator@neurotrace.local", "password": "neurotrace123"},
    )
    h_ed = {"Authorization": f"Bearer {ed_login.json()['access_token']}"}
    intel = client.get("/api/educator/intelligence", headers=h_ed)
    assert intel.status_code == 200
    intel_json = intel.json()
    assert intel_json["cohort_summary"]["registered_learners"] >= 2
    assert "hashed_password" not in str(intel_json)

    ed_csv = client.get("/api/reports/educator/export?format=csv", headers=h_ed)
    assert ed_csv.status_code == 200
    assert "text/csv" in ed_csv.headers["content-type"]
