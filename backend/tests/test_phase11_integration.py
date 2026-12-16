"""
Phase 11 ML Integration, Curriculum-Transfer Guard, Digital Twin & Isolation Tests.
"""
from __future__ import annotations


def test_phase11_shadow_predictions_digital_twin_and_isolation(client):
    reg_a = client.post(
        "/api/auth/register",
        json={
            "email": "p11_stu_a@test.local",
            "full_name": "Phase11 Student A",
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
            "email": "p11_stu_b@test.local",
            "full_name": "Phase11 Student B",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg_b.status_code == 201
    uid_b = reg_b.json()["user"]["id"]
    h_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    # 1. With 0 attempts: insufficient history, no fabricated predictions
    empty_pred = client.get("/api/ml/predictions/shadow", headers=h_a)
    assert empty_pred.status_code == 200
    ep = empty_pred.json()
    assert ep["observed_attempts_count"] == 0
    assert ep["concept_predictions"] == []
    assert ep["curriculum_transfer_audit"]["transfer_status"] == "shadow_only_not_validated"
    assert ep["curriculum_transfer_audit"]["replace_live_bkt"] is False

    # 2. Submit 1 real practice attempt for learner A
    concepts = client.get("/api/concepts", headers=h_a).json()
    c_id = concepts[0]["id"]
    sess = client.post("/api/sessions", json={"concept_id": c_id}, headers=h_a)
    assert sess.status_code == 201
    sid = sess.json()["id"]
    qs = client.get(f"/api/questions?concept_id={c_id}", headers=h_a).json()
    q = qs[0]

    bkt_before = client.get("/api/ml/bkt/mastery", headers=h_a).json()
    sub = client.post(
        "/api/attempts",
        json={
            "session_id": sid,
            "question_id": q["id"],
            "submitted_answer": "A",
            "response_duration_ms": 4200,
            "confidence_before": 4,
            "hint_used_count": 0,
            "retry_count": 0,
            "answer_changed": False,
        },
        headers=h_a,
    )
    assert sub.status_code == 201
    bkt_after = client.get("/api/ml/bkt/mastery", headers=h_a).json()

    # 3. Shadow predictions return real artifact outputs & do not alter BKT mastery
    shad = client.get("/api/ml/predictions/shadow", headers=h_a)
    assert shad.status_code == 200
    sdata = shad.json()
    assert sdata["observed_attempts_count"] == 1
    assert len(sdata["concept_predictions"]) == len(concepts)
    first_cp = sdata["concept_predictions"][0]
    assert 0.0 <= first_cp["bkt_next_correct_prob"] <= 1.0
    assert 0.0 <= first_cp["dkt_shadow_prob"] <= 1.0
    assert 0.0 <= first_cp["logreg_shadow_prob"] <= 1.0
    assert 0.0 <= first_cp["xgb_shadow_prob"] <= 1.0
    assert sdata["behaviour_cluster_shadow"]["status"] == "insufficient_data"

    bkt_after_shadow = client.get("/api/ml/bkt/mastery", headers=h_a).json()
    assert bkt_after_shadow == bkt_after
    assert bkt_after != bkt_before

    # 4. Digital Twin v1 and v3 include ml_predictions & state_change_explanation
    dt1 = client.get("/api/ml/digital-twin", headers=h_a)
    assert dt1.status_code == 200
    assert "ml_shadow_predictions" in dt1.json()["predictions"]

    dt3 = client.get("/api/studios/digital-twin/v3", headers=h_a)
    assert dt3.status_code == 200
    assert "ml_predictions" in dt3.json()
    assert "state_change_explanation" in dt3.json()

    # 5. Learner isolation: learner B cannot access learner A's shadow predictions
    iso = client.get(f"/api/ml/predictions/shadow?user_id={uid_a}", headers=h_b)
    assert iso.status_code == 403
    assert uid_b != uid_a
