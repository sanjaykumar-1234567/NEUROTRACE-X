from app.services.ml_bkt import bkt_step
from app.services.ml_metrics import compute_binary_metrics
from app.services.ml_retention import compute_retention_value


def test_bkt_step_unit():
    p_up, p_pred = bkt_step(0.25, is_correct=True, p_t=0.15, p_g=0.20, p_s=0.10)
    assert p_up > 0.25
    assert 0.0 < p_pred < 1.0

    p_down, _ = bkt_step(0.80, is_correct=False, p_t=0.0, p_g=0.20, p_s=0.10)
    assert p_down < 0.80


def test_retention_decay_unit():
    r0 = compute_retention_value(0.8, 0.02, 0.0)
    r24 = compute_retention_value(0.8, 0.02, 24.0)
    assert r0 == 0.8
    assert 0.0 < r24 < r0


def test_binary_metrics_unit():
    m = compute_binary_metrics([1, 0, 1, 0], [0.9, 0.1, 0.8, 0.3])
    assert m["roc_auc"] == 1.0
    assert m["accuracy"] == 1.0
    assert m["brier_score"] < 0.05


def test_ml_endpoints_insufficient_data_and_isolation(client):
    r1 = client.post(
        "/api/auth/register",
        json={
            "email": "ml_learner1@test.local",
            "full_name": "ML Learner 1",
            "password": "password123",
            "role": "learner",
        },
    )
    assert r1.status_code == 201
    t1 = r1.json()["access_token"]
    u1 = r1.json()["user"]["id"]
    h1 = {"Authorization": f"Bearer {t1}"}

    r2 = client.post(
        "/api/auth/register",
        json={
            "email": "ml_learner2@test.local",
            "full_name": "ML Learner 2",
            "password": "password123",
            "role": "learner",
        },
    )
    assert r2.status_code == 201
    t2 = r2.json()["access_token"]
    h2 = {"Authorization": f"Bearer {t2}"}

    # Learner 2 cannot access Learner 1's ML endpoints
    assert client.get(f"/api/ml/bkt/mastery?user_id={u1}", headers=h2).status_code == 403
    assert client.get(f"/api/ml/digital-twin?user_id={u1}", headers=h2).status_code == 403
    assert client.get(f"/api/ml/retention?user_id={u1}", headers=h2).status_code == 403
    assert client.get(f"/api/ml/calibration?user_id={u1}", headers=h2).status_code == 403
    assert client.get(f"/api/ml/friction?user_id={u1}", headers=h2).status_code == 403

    # Insufficient data states
    assert client.get("/api/ml/calibration", headers=h1).json()["status"] == "insufficient_data"
    assert client.get("/api/ml/friction", headers=h1).json()["status"] == "insufficient_data"
    assert client.get("/api/ml/behaviour/clusters", headers=h1).json()["status"] == "insufficient_data"

    # Submit 3 attempts to activate BKT on a concept
    questions = client.get("/api/questions?concept_slug=programming-fundamentals", headers=h1).json()
    sess = client.post("/api/sessions", json={"concept_id": questions[0]["concept_id"]}, headers=h1).json()
    for idx, q in enumerate(questions[:3]):
        res = client.post(
            "/api/attempts",
            json={
                "session_id": sess["id"],
                "question_id": q["id"],
                "submitted_answer": "B" if idx < 2 else "A",
                "response_duration_ms": 5000 + idx * 1000,
                "confidence_before": 4,
                "hint_used_count": 1 if idx == 2 else 0,
                "retry_count": 0,
                "answer_changed": False,
            },
            headers=h1,
        )
        assert res.status_code == 201

    bkt = client.get("/api/ml/bkt/mastery", headers=h1).json()
    pf = next(c for c in bkt["concepts"] if c["slug"] == "programming-fundamentals")
    assert pf["attempts_count"] == 3
    assert pf["estimation_status"] == "active"

    # Digital twin + snapshot
    twin = client.get("/api/ml/digital-twin?save_snapshot=true", headers=h1).json()
    assert twin["observed_facts"]["total_attempts"] == 3
    assert twin["model_estimates"]["bkt_active_concepts_count"] >= 1
    snaps = client.get("/api/ml/digital-twin/snapshots", headers=h1).json()
    assert len(snaps) >= 1


def test_difficulty_and_kmeans_and_dkt_status(client):
    ed_login = client.post(
        "/api/auth/login",
        json={"email": "educator@neurotrace.local", "password": "neurotrace123"},
    )
    assert ed_login.status_code == 200
    ed_h = {"Authorization": f"Bearer {ed_login.json()['access_token']}"}

    # DKT without sufficient EdNet KT1 sequences must report blocked_missing_data honestly
    dkt_res = client.post("/api/ml/dkt/run", headers=ed_h)
    assert dkt_res.status_code == 200
    assert dkt_res.json()["status"] in ("blocked_missing_data", "blocked_environment")

    # Create 6 sessions with 5 attempts each (= 30 attempts) to verify Difficulty + KMeans end-to-end
    l_res = client.post(
        "/api/auth/register",
        json={
            "email": "ml_bulk@test.local",
            "full_name": "ML Bulk Learner",
            "password": "password123",
            "role": "learner",
        },
    )
    lh = {"Authorization": f"Bearer {l_res.json()['access_token']}"}
    questions = client.get("/api/questions", headers=lh).json()

    for s_idx in range(6):
        sess = client.post("/api/sessions", json={"mode": "practice"}, headers=lh).json()
        for q_idx in range(5):
            q = questions[(s_idx * 5 + q_idx) % len(questions)]
            ans = ["A", "B", "C", "D"][(s_idx + q_idx) % 4]
            att = client.post(
                "/api/attempts",
                json={
                    "session_id": sess["id"],
                    "question_id": q["id"],
                    "submitted_answer": ans,
                    "response_duration_ms": 3000 + s_idx * 2500,
                    "confidence_before": ((s_idx + q_idx) % 5) + 1,
                    "hint_used_count": s_idx % 2,
                    "retry_count": q_idx % 2,
                    "answer_changed": (q_idx % 2 == 1),
                },
                headers=lh,
            )
            assert att.status_code == 201

    diff = client.get("/api/ml/difficulty", headers=lh).json()
    assert diff["status"] == "trained"
    assert len(diff["models"]) == 2
    assert diff["models"][0]["metrics"]["sample_size"] > 0

    clusters = client.get("/api/ml/behaviour/clusters", headers=lh).json()
    assert clusters["status"] == "trained"
    assert clusters["selected_k"] in (2, 3)
    assert clusters["silhouette_score"] is not None

    cmp_res = client.get("/api/ml/comparison", headers=lh).json()
    assert cmp_res["models"][0]["status"] == "evaluated"
