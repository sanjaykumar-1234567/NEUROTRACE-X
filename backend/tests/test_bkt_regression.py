from unittest.mock import patch


def test_bkt_five_attempts_consistency_and_isolation(client):
    # Register Learner A and Learner B
    reg_a = client.post(
        "/api/auth/register",
        json={
            "email": "bkt_reg_a@test.local",
            "full_name": "BKT Regression A",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    user_a = reg_a.json()["user"]["id"]
    h_a = {"Authorization": f"Bearer {token_a}"}

    reg_b = client.post(
        "/api/auth/register",
        json={
            "email": "bkt_reg_b@test.local",
            "full_name": "BKT Regression B",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg_b.status_code == 201
    h_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    # Fetch Arrays and Strings questions (concept_id 2)
    questions = client.get("/api/questions?concept_slug=arrays-and-strings", headers=h_a).json()
    assert len(questions) >= 3
    concept_id = questions[0]["concept_id"]

    sess = client.post("/api/sessions", json={"concept_id": concept_id, "mode": "practice"}, headers=h_a).json()

    # Submit 5 real attempts: 3 correct (q0->B, q1->C, q2->B), 2 incorrect (q0->A, q1->A)
    submissions = [
        (questions[0]["id"], "B"),  # correct
        (questions[1]["id"], "A"),  # incorrect
        (questions[2]["id"], "A"),  # incorrect
        (questions[1]["id"], "C"),  # correct
        (questions[2]["id"], "B"),  # correct
    ]
    for qid, ans in submissions:
        res = client.post(
            "/api/attempts",
            json={
                "session_id": sess["id"],
                "question_id": qid,
                "submitted_answer": ans,
                "response_duration_ms": 6500,
                "confidence_before": 4,
                "hint_used_count": 0,
                "retry_count": 0,
                "answer_changed": False,
            },
            headers=h_a,
        )
        assert res.status_code == 201

    # 1 & 2. Attempt history has 5 attempts (3 correct, 2 incorrect)
    att_hist = client.get("/api/attempts/history", headers=h_a).json()
    assert len(att_hist) == 5
    assert sum(1 for a in att_hist if a["is_correct"]) == 3
    assert sum(1 for a in att_hist if not a["is_correct"]) == 2

    # 3, 4, 5. BKT mastery reflects 5 attempts, 3 correct, raw_accuracy 0.60, p_mastery != 0.60, other concepts insufficient_data
    bkt = client.get("/api/ml/bkt/mastery", headers=h_a).json()
    assert bkt["user_id"] == user_a
    arrays_node = next(c for c in bkt["concepts"] if c["concept_id"] == concept_id)
    assert arrays_node["attempts_count"] == 5
    assert arrays_node["correct_count"] == 3
    assert arrays_node["raw_accuracy"] == 0.6
    assert arrays_node["estimation_status"] == "active"
    assert arrays_node["p_mastery"] != 0.6  # BKT posterior != raw accuracy

    for other in bkt["concepts"]:
        if other["concept_id"] != concept_id:
            assert other["attempts_count"] == 0
            assert other["estimation_status"] == "insufficient_data"

    # 6. BKT history contains 5 bkt_standard snapshots matching current mastery on final step
    bkt_hist = client.get(f"/api/ml/bkt/history?concept_id={concept_id}", headers=h_a).json()
    assert len(bkt_hist) == 5
    assert all(s["estimation_method"] == "bkt_standard" for s in bkt_hist)
    assert sorted(s["attempts_count"] for s in bkt_hist) == [1, 2, 3, 4, 5]
    latest_snap = bkt_hist[0]  # ordered desc
    assert latest_snap["attempts_count"] == 5
    assert latest_snap["bkt_posterior"] == arrays_node["p_mastery"]
    assert latest_snap["empirical_accuracy"] == 0.6

    # Explicit recompute preserves exact consistency
    recomp = client.post(f"/api/ml/bkt/recompute?concept_id={concept_id}", headers=h_a)
    assert recomp.status_code == 200
    bkt_after = client.get("/api/ml/bkt/mastery", headers=h_a).json()
    arrays_after = next(c for c in bkt_after["concepts"] if c["concept_id"] == concept_id)
    assert arrays_after["p_mastery"] == arrays_node["p_mastery"]
    assert arrays_after["attempts_count"] == 5

    # 7. Learner B cannot access Learner A's mastery, history, or recompute
    assert client.get(f"/api/ml/bkt/mastery?user_id={user_a}", headers=h_b).status_code == 403
    assert client.get(f"/api/ml/bkt/history?user_id={user_a}", headers=h_b).status_code == 403
    assert client.post(f"/api/ml/bkt/recompute?user_id={user_a}", headers=h_b).status_code == 403


def test_bkt_failed_transaction_rolls_back_atomically(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "bkt_rollback@test.local",
            "full_name": "BKT Rollback",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg.status_code == 201
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    q = client.get("/api/questions?concept_slug=recursion", headers=h).json()[0]
    sess = client.post("/api/sessions", json={"concept_id": q["concept_id"]}, headers=h).json()

    with patch("app.routers.practice.recompute_learner_bkt_for_concept", side_effect=RuntimeError("Simulated BKT failure")):
        try:
            client.post(
                "/api/attempts",
                json={
                    "session_id": sess["id"],
                    "question_id": q["id"],
                    "submitted_answer": "B",
                    "response_duration_ms": 4000,
                    "confidence_before": 3,
                    "hint_used_count": 0,
                    "retry_count": 0,
                    "answer_changed": False,
                },
                headers=h,
            )
        except RuntimeError:
            pass

    # Neither question_attempts nor bkt mastery/history should have partial updates
    assert client.get("/api/attempts/history", headers=h).json() == []
    assert client.get("/api/ml/bkt/history", headers=h).json() == []
    bkt = client.get("/api/ml/bkt/mastery", headers=h).json()
    rec_node = next(c for c in bkt["concepts"] if c["concept_id"] == q["concept_id"])
    assert rec_node["attempts_count"] == 0
