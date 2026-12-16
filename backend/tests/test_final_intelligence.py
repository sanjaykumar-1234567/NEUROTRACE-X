"""
Final Intelligence Expansion Tests:
- source_activity_key idempotency
- Evidence-to-Intelligence Lineage
- Explainable AI Investigator
- Treatment-vs-Control Learning Experiment Engine + Report Export (JSON/CSV/HTML)
- Signature End-to-End Recursion Demonstration
- Adaptive Cognitive Tutor (context, explain, hint, contradiction check, practice_verify)
"""
from __future__ import annotations

from app.database import SessionLocal
from app.models import CognitiveEvidence, Concept, User
from app.services.cognitive_integration import add_evidence_idempotent
from app.services.synthetic_cohort import SYNTHETIC_COHORT_TAG


def test_final_intelligence_end_to_end(client):
    reg_stu = client.post(
        "/api/auth/register",
        json={
            "email": "fi_stu@test.local",
            "full_name": "FI Student",
            "password": "password123",
            "role": "learner",
        },
    )
    assert reg_stu.status_code == 201
    stu_id = reg_stu.json()["user"]["id"]
    h_stu = {"Authorization": f"Bearer {reg_stu.json()['access_token']}"}

    reg_edu = client.post(
        "/api/auth/register",
        json={
            "email": "fi_edu@test.local",
            "full_name": "FI Educator",
            "password": "password123",
            "role": "educator",
        },
    )
    assert reg_edu.status_code == 201
    h_edu = {"Authorization": f"Bearer {reg_edu.json()['access_token']}"}

    # Ensure synthetic cohort is seeded
    seed_res = client.post("/api/research/synthetic-cohort/seed", headers=h_edu)
    assert seed_res.status_code == 200
    syn_id = seed_res.json()["personas"][0]["user_id"]

    db = SessionLocal()
    try:
        concept = db.query(Concept).order_by(Concept.id.asc()).first()
        assert concept is not None
        concept_id = concept.id

        # 1. source_activity_key idempotency
        before_cnt = (
            db.query(CognitiveEvidence)
            .filter(CognitiveEvidence.user_id == stu_id)
            .count()
        )
        ev1, created1 = add_evidence_idempotent(
            db,
            user_id=stu_id,
            concept_id=concept_id,
            evidence_type="practice_attempt",
            written_answer="Answer A",
            explanation_text="First idempotent test evidence",
            is_correct=True,
            source_provenance="neurotrace_learn",
            source_activity_key="test_idem_key_9901",
        )
        ev2, created2 = add_evidence_idempotent(
            db,
            user_id=stu_id,
            concept_id=concept_id,
            evidence_type="practice_attempt",
            written_answer="Answer A",
            explanation_text="Duplicate idempotent test evidence",
            is_correct=True,
            source_provenance="neurotrace_learn",
            source_activity_key="test_idem_key_9901",
        )
        db.commit()
        after_cnt = (
            db.query(CognitiveEvidence)
            .filter(CognitiveEvidence.user_id == stu_id)
            .count()
        )
        assert created1 is True
        assert created2 is False
        assert ev1.id == ev2.id
        assert after_cnt == before_cnt + 1
    finally:
        db.close()

    # 2. Evidence-to-Intelligence Lineage
    lin_res = client.get(f"/api/research/evidence-lineage?user_id={syn_id}", headers=h_stu)
    assert lin_res.status_code == 200
    lin = lin_res.json()
    assert lin["user_id"] == syn_id
    assert isinstance(lin["stages"], list)
    assert len(lin["stages"]) == 6

    # 3. Explainable AI Investigator
    xai_res = client.get(f"/api/research/explain?user_id={syn_id}", headers=h_stu)
    assert xai_res.status_code == 200
    xai = xai_res.json()
    assert xai["user_id"] == syn_id
    assert "individual_factors" in xai
    assert "weak_prerequisites" in xai
    assert "missing_evidence_warnings" in xai
    assert "alternative_hypotheses" in xai

    # 4. Learning Experiment Engine + Report Export
    exp_create = client.post(
        "/api/research/learning-experiments",
        json={
            "title": "Recursion Scaffolding Trial",
            "research_question": "Does adaptive scaffolding improve delayed retention?",
            "hypothesis": "Treatment cohort achieves higher post-test mastery.",
            "treatment_strategy": "adaptive_scaffolding",
            "control_strategy": "standard_practice",
            "random_seed": 42,
        },
        headers=h_stu,
    )
    assert exp_create.status_code == 200
    exp = exp_create.json()
    exp_id = exp["id"]
    assert "effect_size_cohens_d" in exp
    assert "ci_95_low" in exp
    assert "ci_95_high" in exp
    assert exp["limitations"]

    exp_list = client.get("/api/research/learning-experiments", headers=h_stu)
    assert exp_list.status_code == 200
    assert any(item["id"] == exp_id for item in exp_list.json())

    for fmt, ctype in [("json", "application/json"), ("csv", "text/csv"), ("html", "text/html")]:
        rep = client.get(
            f"/api/research/learning-experiments/{exp_id}/report?format={fmt}",
            headers=h_stu,
        )
        assert rep.status_code == 200
        assert ctype in rep.headers.get("content-type", "")

    # 5. Signature End-to-End Recursion Demonstration
    sig_res = client.get("/api/research/signature-demo", headers=h_stu)
    assert sig_res.status_code == 200
    sig = sig_res.json()
    assert "steps" in sig
    assert len(sig["steps"]) == 14

    # 6. Adaptive Cognitive Tutor
    ctx_res = client.get(f"/api/studios/tutor/context?concept_id={concept_id}", headers=h_stu)
    assert ctx_res.status_code == 200
    ctx = ctx_res.json()
    assert ctx["concept_id"] == concept_id
    assert "prerequisites" in ctx

    t_explain = client.post(
        "/api/studios/tutor/turn",
        json={
            "concept_id": concept_id,
            "turn_type": "explain",
            "learner_input": "Explain how this concept works.",
            "hint_level": 1,
        },
        headers=h_stu,
    )
    assert t_explain.status_code == 200
    assert t_explain.json()["tutor_response"]

    t_hint = client.post(
        "/api/studios/tutor/turn",
        json={
            "concept_id": concept_id,
            "turn_type": "hint",
            "learner_input": "Need a hint",
            "hint_level": 2,
        },
        headers=h_stu,
    )
    assert t_hint.status_code == 200
    assert t_hint.json()["tutor_response"]

    t_contra = client.post(
        "/api/studios/tutor/turn",
        json={
            "concept_id": concept_id,
            "turn_type": "reasoning_check",
            "learner_input": "A loop always never needs a base case and is always O(1).",
            "hint_level": 1,
        },
        headers=h_stu,
    )
    assert t_contra.status_code == 200
    assert t_contra.json()["contradiction_detected"] is True

    db2 = SessionLocal()
    try:
        ev_before_verify = (
            db2.query(CognitiveEvidence)
            .filter(CognitiveEvidence.user_id == stu_id)
            .count()
        )
    finally:
        db2.close()

    t_verify = client.post(
        "/api/studios/tutor/turn",
        json={
            "concept_id": concept_id,
            "turn_type": "practice_verify",
            "learner_input": "A",
            "hint_level": 1,
            "confidence_before": 4,
        },
        headers=h_stu,
    )
    assert t_verify.status_code == 200
    assert t_verify.json()["is_correct"] is not None

    db3 = SessionLocal()
    try:
        ev_after_verify = (
            db3.query(CognitiveEvidence)
            .filter(CognitiveEvidence.user_id == stu_id)
            .count()
        )
        assert ev_after_verify == ev_before_verify + 1
    finally:
        db3.close()
