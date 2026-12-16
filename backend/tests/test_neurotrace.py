from pathlib import Path


def _register_and_login(client, email: str, full_name: str, role: str = "learner") -> tuple[str, int]:
    res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": "password123",
            "role": role,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return data["access_token"], data["user"]["id"]


def test_health_and_seeded_curriculum(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["database"] == "connected"

    token, _ = _register_and_login(client, "learner_a@test.local", "Learner A", "learner")
    headers = {"Authorization": f"Bearer {token}"}

    concepts_res = client.get("/api/concepts", headers=headers)
    assert concepts_res.status_code == 200
    concepts = concepts_res.json()
    slugs = {c["slug"] for c in concepts}
    expected_slugs = {
        "programming-fundamentals",
        "arrays-and-strings",
        "searching-and-sorting",
        "recursion",
        "memoization",
        "trees-and-graphs",
        "dynamic-programming",
    }
    assert expected_slugs.issubset(slugs)

    questions_res = client.get("/api/questions", headers=headers)
    assert questions_res.status_code == 200
    questions = questions_res.json()
    assert len(questions) >= 21
    assert "correct_answer" not in questions[0]


def test_full_practice_workflow_and_events(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "learner_a@test.local", "password": "password123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    questions = client.get("/api/questions?concept_slug=recursion", headers=headers).json()
    assert len(questions) >= 1
    q = questions[0]

    # 1. Create practice session
    sess_res = client.post(
        "/api/sessions",
        json={"concept_id": q["concept_id"], "mode": "practice"},
        headers=headers,
    )
    assert sess_res.status_code == 201
    session_id = sess_res.json()["id"]

    # 2. Record confidence before answering
    conf_res = client.post(
        "/api/confidence",
        json={
            "session_id": session_id,
            "question_id": q["id"],
            "confidence_rating": 4,
            "recorded_before_answer": True,
        },
        headers=headers,
    )
    assert conf_res.status_code == 201
    assert conf_res.json()["confidence_rating"] == 4

    # 3. Request hint
    hint_res = client.post(
        "/api/events/hint",
        json={"session_id": session_id, "question_id": q["id"], "attempt_number": 1},
        headers=headers,
    )
    assert hint_res.status_code == 200
    assert len(hint_res.json()["hint_text"]) > 0

    # 4. Record answer change / retry event
    retry_res = client.post(
        "/api/events/retry",
        json={
            "session_id": session_id,
            "question_id": q["id"],
            "previous_answer": "A",
            "new_answer": "B",
            "event_type": "answer_changed",
            "retry_count": 1,
            "attempt_number": 1,
        },
        headers=headers,
    )
    assert retry_res.status_code == 200

    # 5. Submit attempt
    attempt_res = client.post(
        "/api/attempts",
        json={
            "session_id": session_id,
            "question_id": q["id"],
            "submitted_answer": "B",
            "response_duration_ms": 14250,
            "confidence_before": 4,
            "hint_used_count": 1,
            "retry_count": 1,
            "answer_changed": True,
        },
        headers=headers,
    )
    assert attempt_res.status_code == 201
    attempt = attempt_res.json()
    assert attempt["response_duration_ms"] == 14250
    assert attempt["confidence_before"] == 4
    assert attempt["hint_used_count"] == 1
    assert attempt["retry_count"] == 1
    assert attempt["source_provenance"] == "neurotrace_learn"
    assert len(attempt["explanation"]) > 0

    # 6. Check attempt history and common event schema
    history = client.get("/api/attempts/history", headers=headers).json()
    assert len(history) >= 1
    assert history[0]["question_id"] == q["id"]

    common_events = client.get("/api/events/common", headers=headers).json()
    event_types = {e["source_provenance"] for e in common_events}
    assert "neurotrace_learn" in event_types
    assert len(common_events) >= 4


def test_learner_isolation_and_educator_access(client):
    token_a, id_a = _register_and_login(client, "learner_iso_a@test.local", "Learner Iso A", "learner")
    token_b, id_b = _register_and_login(client, "learner_iso_b@test.local", "Learner Iso B", "learner")
    token_ed, _ = _register_and_login(client, "educator_iso@test.local", "Educator Iso", "educator")

    # Learner B cannot read Learner A's profile or attempt history
    r_prof = client.get(f"/api/learners/{id_a}/profile", headers={"Authorization": f"Bearer {token_b}"})
    assert r_prof.status_code == 403

    r_hist = client.get(f"/api/attempts/history?user_id={id_a}", headers={"Authorization": f"Bearer {token_b}"})
    assert r_hist.status_code == 403

    # Learner cannot access educator-only /api/users
    r_users = client.get("/api/users", headers={"Authorization": f"Bearer {token_a}"})
    assert r_users.status_code == 403

    # Educator can access /api/users and Learner A's profile
    assert client.get("/api/users", headers={"Authorization": f"Bearer {token_ed}"}).status_code == 200
    assert client.get(f"/api/learners/{id_a}/profile", headers={"Authorization": f"Bearer {token_ed}"}).status_code == 200


def test_ednet_kt1_subset_ingestion(client, tmp_path: Path):
    # Create a schema-faithful EdNet KT1 subset CSV referencing real question IDs from questions.csv
    kt1_dir = tmp_path / "ednet_kt1"
    kt1_dir.mkdir(parents=True, exist_ok=True)
    user_csv = kt1_dir / "u999999.csv"
    # Intentionally out-of-order timestamps to verify temporal sorting
    user_csv.write_text(
        "timestamp,solving_id,question_id,user_answer,elapsed_time\n"
        "1558093300000,2,q2,a,22000\n"
        "1558093250000,1,q1,b,15000\n"
        "1558093260000,1,q3,c,18000\n",
        encoding="utf-8",
    )

    login = client.post(
        "/api/auth/login",
        json={"email": "educator_iso@test.local", "password": "password123"},
    )
    ed_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    ingest_res = client.post(
        "/api/datasets/ingest",
        json={"dataset_name": "ednet_kt1", "max_records": 100, "raw_path": str(kt1_dir)},
        headers=ed_headers,
    )
    assert ingest_res.status_code == 201, ingest_res.text
    run = ingest_res.json()
    assert run["status"] == "completed"
    assert run["records_inserted"] == 3

    events_res = client.get("/api/datasets/events?source_provenance=ednet_kt1", headers=ed_headers)
    assert events_res.status_code == 200
    events = events_res.json()
    assert len(events) == 3

    # Verify temporal ordering (q1 -> q3 -> q2)
    assert [e["external_question_id"] for e in events] == ["q1", "q3", "q2"]
    # Verify correctness joined from real EdNet questions.csv (q1=b -> True, q3=b vs c -> False, q2=a -> True)
    assert [e["correctness"] for e in events] == [True, False, True]
    # Verify missing fields are strictly NULL (never fabricated)
    for e in events:
        assert e["confidence_rating"] is None
        assert e["hint_usage"] is None
        assert e["retry_count"] is None
        assert e["attempt_number"] is None
        assert e["source_provenance"] == "ednet_kt1"
