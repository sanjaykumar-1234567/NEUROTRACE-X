def test_phase8_concept_map_persistence_update_and_semantic_contradiction(client):
    reg_a = client.post(
        "/api/auth/register",
        json={
            "email": "p8_stu_a@test.local",
            "full_name": "Phase8 Student A",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg_a.status_code == 201
    h_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

    reg_b = client.post(
        "/api/auth/register",
        json={
            "email": "p8_stu_b@test.local",
            "full_name": "Phase8 Student B",
            "password": "password123",
            "role": "learner",
        },
    )
    h_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    # 1. Create concept map and verify returned payload includes nodes, edges, and evaluation
    create_res = client.post(
        "/api/studios/concept-maps",
        json={
            "title": "Physics Circuit Map",
            "subject_slug": "physics",
            "nodes": [
                {"id": "n1", "label": "Ohm's Law & DC Circuits", "x": 120, "y": 100},
                {"id": "n2", "label": "Series & Parallel Networks", "x": 360, "y": 100},
            ],
            "edges": [
                {"from": "Ohm's Law & DC Circuits", "to": "Series & Parallel Networks", "label": "prerequisite"}
            ],
        },
        headers=h_a,
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["id"] is not None
    assert len(created["nodes"]) == 2
    assert len(created["edges"]) == 1
    assert created["relationship_correctness_score"] == 1.0

    # 2. Retrieve via subject filter & update node coordinates
    list_res = client.get("/api/studios/concept-maps?subject_slug=physics", headers=h_a)
    assert list_res.status_code == 200
    assert any(m["id"] == created["id"] for m in list_res.json())

    upd_res = client.put(
        f"/api/studios/concept-maps/{created['id']}",
        json={
            "title": "Physics Circuit Map v2",
            "subject_slug": "physics",
            "nodes": [
                {"id": "n1", "label": "Ohm's Law & DC Circuits", "x": 150, "y": 130},
                {"id": "n2", "label": "Series & Parallel Networks", "x": 400, "y": 130},
            ],
            "edges": created["edges"],
        },
        headers=h_a,
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["nodes"][0]["x"] == 150

    # Learner B cannot update Learner A's concept map
    assert client.put(
        f"/api/studios/concept-maps/{created['id']}",
        json={"title": "Hijack", "subject_slug": "physics", "nodes": [], "edges": []},
        headers=h_b,
    ).status_code == 403

    # 3. Semantic contradiction detection in Teach-Back Lab
    concepts = client.get("/api/concepts", headers=h_a).json()
    ohm_c = next(c for c in concepts if c["slug"] == "ohms-law-circuits")
    tb = client.post(
        "/api/studios/teach-back",
        json={
            "concept_id": ohm_c["id"],
            "learner_explanation": "Voltage is proportional and I = V * R in DC circuits.",
        },
        headers=h_a,
    )
    assert tb.status_code == 201
    tb_data = tb.json()
    assert len(tb_data["contradictions"]) >= 1
    assert tb_data["evaluation_mode"] == "deterministic_rubric_semantic_fallback"
