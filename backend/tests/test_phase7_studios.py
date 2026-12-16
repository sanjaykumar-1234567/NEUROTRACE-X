def test_phase7_all_studios_multisubject_and_digital_twin_v3(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "p7_explorer@test.local",
            "full_name": "Phase7 Explorer",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg.status_code == 201
    h_stu = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    ed_login = client.post(
        "/api/auth/login",
        json={"email": "educator@neurotrace.local", "password": "neurotrace123"},
    )
    h_ed = {"Authorization": f"Bearer {ed_login.json()['access_token']}"}

    # 1. Multi-subject packs
    subjects = client.get("/api/subjects", headers=h_stu).json()
    slugs = {s["slug"] for s in subjects}
    assert {"computer-science", "mathematics", "physics"}.issubset(slugs)

    concepts = client.get("/api/concepts", headers=h_stu).json()
    ohm_c = next(c for c in concepts if c["slug"] == "ohms-law-circuits")

    # 2. Studio 1: Discovery & Experimentation (all 3 templates)
    for tpl, params, pred in [
        ("physics_ohms_law", {"voltage": 12, "resistance": 6}, 2.0),
        ("math_quadratic", {"a": 1, "h": 2, "k": 3}, 3.0),
        ("cs_sorting_complexity", {"n": 64, "sorted_pct": 0}, 384),
    ]:
        prev = client.post("/api/studios/experiments/preview", json={"template_slug": tpl, "parameters": params}, headers=h_stu)
        assert prev.status_code == 200
        sub = client.post(
            "/api/studios/experiments",
            json={
                "concept_id": ohm_c["id"],
                "template_slug": tpl,
                "hypothesis": "Testing physical/mathematical relationship",
                "parameters": params,
                "predicted_value": pred,
                "explanation_text": "Verified against formula",
                "conclusion": "Matches model",
            },
            headers=h_stu,
        )
        assert sub.status_code == 201
        assert sub.json()["prediction_accuracy"] >= 0.9

    # 3. Studio 2: Reasoning & Teach-Back
    tb = client.post(
        "/api/studios/teach-back",
        json={
            "concept_id": ohm_c["id"],
            "learner_explanation": "Current is proportional to voltage and inverse to resistance via I = V/R.",
        },
        headers=h_stu,
    )
    assert tb.status_code == 201
    assert tb.json()["concept_coverage_score"] >= 0.66

    # 4. Studio 3: Knowledge Construction (Concept Maps + educator reference guard)
    cm_res = client.post(
        "/api/studios/concept-maps",
        json={
            "title": "CS Foundations Map",
            "subject_slug": "computer-science",
            "nodes": [
                {"id": "1", "label": "Programming Fundamentals"},
                {"id": "2", "label": "Arrays and Strings"},
            ],
            "edges": [{"from": "Programming Fundamentals", "to": "Arrays and Strings", "label": "prerequisite"}],
        },
        headers=h_stu,
    )
    assert cm_res.status_code == 201
    assert cm_res.json()["relationship_correctness_score"] == 1.0
    assert client.post(
        "/api/studios/concept-maps",
        json={"title": "Ref", "subject_slug": "computer-science", "nodes": [], "edges": [], "is_reference_map": True},
        headers=h_stu,
    ).status_code == 403

    # 5. Studio 4: Debugging Lab
    dbg = client.post(
        "/api/studios/debugging",
        json={
            "case_slug": "debug_ohms_law",
            "identified_error": "Multiplied V by R instead of dividing V / R",
            "repair_explanation": "Ohm's Law is V = I*R so I = V / R",
            "repaired_solution": "I = 12 / 4 = 3 A",
            "hints_used": 0,
        },
        headers=h_stu,
    )
    assert dbg.status_code == 201
    assert dbg.json()["is_correct_repair"] is True

    # 6. Studio 5: Project & Mission + educator review
    proj = client.post(
        "/api/studios/projects",
        json={
            "mission_slug": "energy-efficient-building",
            "proposal_text": "Minimize I^2*R losses",
            "completed_milestones": ["Define load budget"],
            "decisions_justification": "Lower line resistance reduces thermal loss.",
            "final_submission": "Completed load model.",
            "status": "submitted",
        },
        headers=h_stu,
    )
    assert proj.status_code == 201
    pid = proj.json()["id"]
    assert client.patch(
        f"/api/studios/projects/{pid}/review",
        json={"educator_feedback": "Good", "rubric_score": 0.9},
        headers=h_stu,
    ).status_code == 403
    assert client.patch(
        f"/api/studios/projects/{pid}/review",
        json={"educator_feedback": "Solid quantitative reasoning", "rubric_score": 0.9},
        headers=h_ed,
    ).status_code == 200

    # 7. Studio 6: Scenario & Decision Arena
    scen = client.post(
        "/api/studios/scenarios",
        json={
            "scenario_slug": "server-scaling-tradeoff",
            "chosen_option": "A",
            "justification_text": "Because memoization removes O(2^n) latency with an acceptable cache invalidation tradeoff.",
        },
        headers=h_stu,
    )
    assert scen.status_code == 201
    assert scen.json()["reasoning_quality_score"] >= 0.6

    # 8. Studio 7 & Digital Twin v3
    dbg_active = client.get("/api/studios/cognitive/debugger", headers=h_stu)
    assert dbg_active.status_code == 200
    assert len(dbg_active.json()["hypotheses"]) >= 1

    integrity = client.get("/api/studios/cognitive/mastery-integrity", headers=h_stu)
    assert integrity.status_code == 200
    assert integrity.json()["tested_dimensions_count"] >= 4
    assert integrity.json()["status"] == "verified"

    mission = client.post("/api/studios/cognitive/missions/assemble", headers=h_stu)
    assert mission.status_code == 201
    assert len(mission.json()["steps"]) == 4

    twin_v3 = client.get("/api/studios/digital-twin/v3", headers=h_stu)
    assert twin_v3.status_code == 200
    assert twin_v3.json()["studio_activity_counts"]["experiments"] == 3
    assert twin_v3.json()["studio_activity_counts"]["teach_backs"] == 1
    assert twin_v3.json()["studio_activity_counts"]["concept_maps"] == 1
    assert twin_v3.json()["studio_activity_counts"]["debugging_attempts"] == 1
    assert twin_v3.json()["studio_activity_counts"]["projects"] == 1
    assert twin_v3.json()["studio_activity_counts"]["scenario_decisions"] == 1
