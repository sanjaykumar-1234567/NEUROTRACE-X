r"""
NEUROTRACE Synthetic Research Cohort Generator & Isolation Manager.

Generates a deterministic, strictly isolated 20-persona research cohort
(cohort_type='synthetic_research', source_provenance='synthetic_research')
without touching any real learner accounts, attempts, or BKT histories.

CLI Usage (from repo root):
    backend\.venv\Scripts\python.exe -m app.services.synthetic_cohort seed
    backend\.venv\Scripts\python.exe -m app.services.synthetic_cohort reset
"""
from __future__ import annotations

import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

if __name__ == "__main__":
    BACKEND_DIR = Path(__file__).resolve().parents[2]
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

from ..auth import hash_password
from ..database import SessionLocal, init_db
from ..models import (
    AgentExecutionLog,
    CognitiveEvidence,
    CognitiveMission,
    Concept,
    ConceptMapRecord,
    ConfidenceRecord,
    DebuggingAttempt,
    DigitalTwinSnapshot,
    ExperimentRecord,
    InteractionEvent,
    InterventionRecord,
    LearnerConceptMastery,
    LearnerMisconceptionState,
    LearningSession,
    MasterySnapshot,
    MisconceptionTaxonomy,
    ProjectSubmission,
    Question,
    QuestionAttempt,
    RetentionEstimate,
    RevisionActivity,
    ScenarioDecision,
    TeachBackSession,
    User,
)
from .ml_bkt import bkt_step, get_bkt_params_for_concept

SYNTHETIC_COHORT_TAG = "synthetic_research"

PERSONAS = [
    ("Aarav Mehta", "improving", 0.45, 0.88, 3.0, 1.0, 0.1, 0.05, 11000, True),
    ("Diya Nair", "persistent_misconception", 0.35, 0.42, 3.5, 2.0, 0.3, 0.25, 16000, False),
    ("Kabir Rao", "high_initial_poor_retention", 0.85, 0.55, 4.0, 1.0, 0.05, 0.05, 8500, False),
    ("Meera Iyer", "overconfident_poor_calibration", 0.42, 0.48, 4.7, 0.5, 0.1, 0.1, 7000, False),
    ("Rohan Verma", "underconfident_strong_knowledge", 0.78, 0.88, 2.1, 0.6, 0.05, 0.05, 14500, True),
    ("Ananya Das", "prereq_first_beneficiary", 0.40, 0.84, 3.2, 1.2, 0.15, 0.1, 13000, True),
    ("Vikram Joshi", "high_hint_retry_dependency", 0.48, 0.62, 2.8, 1.4, 0.65, 0.55, 22000, False),
    ("Sana Khan", "good_familiar_poor_transfer", 0.82, 0.78, 3.8, 1.0, 0.1, 0.1, 9500, False),
    ("Devansh Kulkarni", "strong_explanation_slow_rt", 0.74, 0.84, 3.6, 0.9, 0.1, 0.05, 28000, True),
    ("Priya Sharma", "improves_after_experiment", 0.42, 0.86, 3.3, 1.1, 0.15, 0.1, 12500, True),
    ("Arjun Pillai", "struggles_prereq_dependencies", 0.38, 0.50, 3.0, 1.3, 0.35, 0.3, 18000, False),
    ("Nisha Kapoor", "irregular_study_patterns", 0.58, 0.66, 3.4, 1.5, 0.25, 0.2, 15000, False),
    ("Siddharth Bose", "fast_careless_responder", 0.60, 0.64, 4.2, 1.1, 0.05, 0.15, 4500, False),
    ("Tanvi Deshmukh", "steady_spaced_reviser", 0.62, 0.90, 3.9, 0.8, 0.05, 0.05, 11500, True),
    ("Ishaan Malhotra", "teach_back_strong", 0.68, 0.85, 3.7, 0.9, 0.1, 0.05, 14000, True),
    ("Kavya Reddy", "debugging_focused", 0.55, 0.80, 3.5, 1.0, 0.2, 0.2, 16500, True),
    ("Nikhil Saxena", "multi_subject_explorer", 0.64, 0.79, 3.6, 1.1, 0.15, 0.1, 13200, True),
    ("Riya Chatterjee", "late_bloomer", 0.32, 0.80, 2.9, 1.2, 0.3, 0.2, 15500, True),
    ("Aditya Menon", "consistent_mid_performer", 0.65, 0.70, 3.5, 1.0, 0.15, 0.15, 12000, False),
    ("Zoya Siddiqui", "transfer_ready_achiever", 0.80, 0.92, 4.1, 0.7, 0.05, 0.05, 10500, True),
]


def seed_synthetic_cohort(db: Session, seed: int = 42) -> dict:
    """
    Idempotently seed 20 isolated synthetic research personas with realistic chronological
    sessions, attempts, confidence records, BKT updates, studio artifacts, and interventions.
    """
    existing_users = db.query(User).filter(User.cohort_type == SYNTHETIC_COHORT_TAG).all()
    if len(existing_users) >= len(PERSONAS):
        syn_ids = [u.id for u in existing_users]
        existing_attempts = db.query(QuestionAttempt).filter(QuestionAttempt.user_id.in_(syn_ids)).count()
        if existing_attempts >= 800:
            return get_synthetic_cohort_summary(db)
        reset_synthetic_cohort(db)

    rng = random.Random(seed)
    concepts = db.query(Concept).order_by(Concept.id.asc()).all()
    questions = db.query(Question).order_by(Question.id.asc()).all()
    if not concepts or not questions:
        raise RuntimeError("Curriculum concepts and questions must be seeded before synthetic cohort.")

    q_by_concept: dict[int, list[Question]] = {}
    for q in questions:
        q_by_concept.setdefault(q.concept_id, []).append(q)
    active_concepts = [c for c in concepts if c.id in q_by_concept]

    base_now = datetime.now(timezone.utc) - timedelta(hours=2)
    pw_hash = hash_password("SyntheticResearch123!")
    tax_rows = db.query(MisconceptionTaxonomy).order_by(MisconceptionTaxonomy.id.asc()).all()

    for idx, (name, archetype, p_start, p_end, conf_mean, conf_sd, hint_p, retry_p, base_rt, does_revise) in enumerate(PERSONAS, start=1):
        email = f"syn_persona_{idx:02d}@synthetic.neurotrace.local"
        user = db.query(User).filter(User.email == email).first()
        if not user:
            user = User(
                email=email,
                full_name=f"{name} [Synthetic]",
                role="learner",
                cohort_type=SYNTHETIC_COHORT_TAG,
                hashed_password=pw_hash,
                is_active=True,
            )
            db.add(user)
            db.flush()

        # 10 chronological sessions spanning last 28 days (44 attempts/persona = 880 attempts, 200 sessions)
        n_sessions = 10
        n_attempts_total = 44
        p_mastery_by_cid: dict[int, float] = {}
        attempt_counter = 0

        for s_idx in range(n_sessions):
            days_ago = max(1, 28 - s_idx * 2 - (rng.randint(0, 2) if archetype == "irregular_study_patterns" else 0))
            sess_start = base_now - timedelta(days=days_ago, hours=rng.randint(1, 6))
            target_c = active_concepts[(idx + s_idx) % len(active_concepts)]
            sess = LearningSession(
                user_id=user.id,
                concept_id=target_c.id,
                mode="practice",
                started_at=sess_start,
                ended_at=sess_start + timedelta(minutes=16),
            )
            db.add(sess)
            db.flush()

            c_qs = q_by_concept[target_c.id]
            n_in_sess = 4 if s_idx < 6 else 5
            for a_i in range(n_in_sess):
                progress = attempt_counter / max(1, n_attempts_total - 1)
                p_corr = p_start + (p_end - p_start) * progress
                is_corr = rng.random() < max(0.05, min(0.98, p_corr))
                q = c_qs[(attempt_counter + a_i) % len(c_qs)]
                conf_val = int(max(1, min(5, round(rng.gauss(conf_mean, conf_sd)))))
                hints = 1 if rng.random() < hint_p else 0
                retries = 1 if rng.random() < retry_p else 0
                rt_ms = int(max(1500, rng.gauss(base_rt, base_rt * 0.25)))
                att_ts = sess_start + timedelta(minutes=a_i * 2 + 1)

                wrong_opts = [opt for opt in ("A", "B", "C", "D") if opt != q.correct_answer]
                sub_ans = q.correct_answer if is_corr else rng.choice(wrong_opts)

                att = QuestionAttempt(
                    user_id=user.id,
                    session_id=sess.id,
                    question_id=q.id,
                    concept_id=target_c.id,
                    submitted_answer=sub_ans,
                    is_correct=is_corr,
                    response_duration_ms=rt_ms,
                    confidence_before=conf_val,
                    hint_used_count=hints,
                    retry_count=retries,
                    answer_changed=(retries > 0),
                    attempt_number=1 + retries,
                    source_provenance=SYNTHETIC_COHORT_TAG,
                    created_at=att_ts,
                )
                db.add(att)
                db.flush()

                db.add(
                    ConfidenceRecord(
                        user_id=user.id,
                        session_id=sess.id,
                        question_id=q.id,
                        concept_id=target_c.id,
                        confidence_rating=conf_val,
                        recorded_before_answer=True,
                        created_at=att_ts,
                    )
                )
                db.add(
                    InteractionEvent(
                        user_id=user.id,
                        session_id=sess.id,
                        question_id=q.id,
                        concept_id=target_c.id,
                        event_type="answer_submitted",
                        timestamp=att_ts,
                        submitted_answer=sub_ans,
                        correctness=is_corr,
                        response_duration_ms=rt_ms,
                        confidence_rating=conf_val,
                        hint_usage=hints,
                        retry_count=retries,
                        attempt_number=1 + retries,
                        source_provenance=SYNTHETIC_COHORT_TAG,
                        metadata_json=json.dumps({"archetype": archetype}),
                    )
                )

                # Update BKT state chronologically
                params = get_bkt_params_for_concept(db, target_c.id)
                p_prev = p_mastery_by_cid.get(target_c.id, params.p_l0)
                p_new, _ = bkt_step(p_prev, is_corr, params.p_t, params.p_g, params.p_s)
                p_mastery_by_cid[target_c.id] = p_new

                lcm = (
                    db.query(LearnerConceptMastery)
                    .filter(LearnerConceptMastery.user_id == user.id, LearnerConceptMastery.concept_id == target_c.id)
                    .first()
                )
                if not lcm:
                    lcm = LearnerConceptMastery(
                        user_id=user.id,
                        concept_id=target_c.id,
                        p_mastery=p_new,
                        attempts_count=1,
                        correct_count=1 if is_corr else 0,
                        estimation_status="insufficient_data",
                        explanation=f"Synthetic cohort BKT posterior {p_new:.4f} after 1 attempt.",
                        updated_at=att_ts,
                    )
                    db.add(lcm)
                else:
                    lcm.p_mastery = p_new
                    lcm.attempts_count += 1
                    lcm.correct_count += 1 if is_corr else 0
                    lcm.estimation_status = "active" if lcm.attempts_count >= 3 else "insufficient_data"
                    lcm.explanation = f"Synthetic cohort BKT posterior {p_new:.4f} after {lcm.attempts_count} attempts."
                    lcm.updated_at = att_ts

                db.add(
                    MasterySnapshot(
                        user_id=user.id,
                        concept_id=target_c.id,
                        mastery_score=round(p_new, 4),
                        accuracy_rate=round(lcm.correct_count / lcm.attempts_count, 4),
                        attempts_count=lcm.attempts_count,
                        estimation_method="bkt_standard",
                        computed_at=att_ts,
                    )
                )
                attempt_counter += 1

        # Revision & delayed retest records (3 per persona = 60)
        for cid_rev, p_m in list(p_mastery_by_cid.items())[:3]:
            rev_ts = base_now - timedelta(days=2 if does_revise else 10)
            db.add(
                RevisionActivity(
                    user_id=user.id,
                    concept_id=cid_rev,
                    activity_type="spaced_revision" if does_revise else "delayed_retest",
                    reason=f"Synthetic persona ({archetype}) revision",
                    priority_score=0.35 if does_revise else 0.78,
                    status="completed",
                    completed_at=rev_ts,
                    created_at=rev_ts,
                )
            )
            db.add(
                RetentionEstimate(
                    user_id=user.id,
                    concept_id=cid_rev,
                    m0=round(p_m, 4),
                    decay_lambda=0.025,
                    estimated_retention=round(max(0.2, min(0.95, p_m * (0.92 if does_revise else 0.65))), 4),
                    elapsed_hours=48.0 if does_revise else 240.0,
                    last_event_at=rev_ts,
                    revision_count=2 if does_revise else 0,
                    is_empirically_validated=False,
                    uncertainty_note="Heuristic exponential decay estimate (synthetic research cohort).",
                    updated_at=base_now,
                )
            )

        first_c = active_concepts[idx % len(active_concepts)]
        second_c = active_concepts[(idx + 1) % len(active_concepts)]
        third_c = active_concepts[(idx + 2) % len(active_concepts)]

        # Studio 1 Experiments (3 per persona = 60)
        for exp_i, exp_c in enumerate([first_c, second_c, third_c]):
            db.add(
                ExperimentRecord(
                    user_id=user.id,
                    concept_id=exp_c.id,
                    template_slug=("ohms-law", "quadratic-transform", "sorting-complexity")[exp_i % 3],
                    hypothesis=f"[{archetype}] Adjusting input parameter changes output monotonically (run {exp_i + 1}).",
                    parameters_json=json.dumps({"voltage": 12.0 + exp_i * 2, "resistance": 4.0}),
                    predicted_outcome_json=json.dumps({"current": 3.0 if p_end >= 0.7 else 48.0}),
                    observed_outcome_json=json.dumps({"current": 3.0}),
                    prediction_accuracy=1.0 if p_end >= 0.7 else 0.25,
                    explanation_text="Parameter-output relationship verified via simulation.",
                    iteration_count=2 + exp_i,
                    conclusion="Hypothesis evaluated.",
                    created_at=base_now - timedelta(days=8 - exp_i),
                )
            )

        # Studio 2 Teach-backs (2 per persona = 40)
        for tb_i, tb_c in enumerate([first_c, second_c]):
            db.add(
                TeachBackSession(
                    user_id=user.id,
                    concept_id=tb_c.id,
                    learner_explanation=f"Persona {archetype} explanation of {tb_c.name} covering core principles.",
                    ai_followup_question="What happens if prerequisites fail?",
                    learner_followup_response="Downstream performance degrades.",
                    concept_coverage_score=round(min(0.95, (p_start + p_end) / 2.0), 3),
                    completeness_score=round(min(0.95, p_end), 3),
                    factual_correctness_score=round(p_end, 3),
                    covered_elements_json=json.dumps(["core_definition"]),
                    missing_elements_json=json.dumps([] if p_end > 0.75 else ["edge_cases"]),
                    created_at=base_now - timedelta(days=6 - tb_i),
                )
            )

        # Studio 3 Concept Maps (2 per persona = 40)
        for cm_i in range(2):
            db.add(
                ConceptMapRecord(
                    user_id=user.id,
                    title=f"{name} Map #{cm_i + 1}",
                    subject_slug="computer-science" if cm_i == 0 else "physics",
                    is_reference_map=False,
                    nodes_json=json.dumps([{"id": "n1", "label": first_c.name, "x": 80, "y": 100}, {"id": "n2", "label": second_c.name, "x": 300, "y": 100}]),
                    edges_json=json.dumps([{"from": "n1", "to": "n2", "label": "prerequisite"}]),
                    coverage_score=round(min(0.95, 0.65 + p_end * 0.25), 2),
                    relationship_correctness_score=round(min(0.95, 0.60 + p_end * 0.30), 2),
                    created_at=base_now - timedelta(days=5 - cm_i),
                )
            )

        # Studio 4 Debugging (3 per persona = 60)
        for dbg_i, dbg_c in enumerate([first_c, second_c, third_c]):
            db.add(
                DebuggingAttempt(
                    user_id=user.id,
                    concept_id=dbg_c.id,
                    case_slug=("binary-search-off-by-one", "recursion-missing-base", "ohms-law-series-bug")[dbg_i % 3],
                    identified_error="Boundary / base case error",
                    error_category=("boundary_condition", "base_case", "formula_inversion")[dbg_i % 3],
                    repair_explanation="Identified loop or formula defect.",
                    repaired_solution="Updated condition.",
                    is_correct_repair=(p_end >= 0.60),
                    hints_used=1 if hint_p > 0.3 else 0,
                    created_at=base_now - timedelta(days=5 - dbg_i),
                )
            )

        # Studio 5 Projects (2 for 16 personas = 32)
        if idx <= 16:
            for pr_i in range(2):
                db.add(
                    ProjectSubmission(
                        user_id=user.id,
                        mission_slug="energy-efficient-building" if pr_i == 0 else "predictive-health-model",
                        concept_id=first_c.id if pr_i == 0 else second_c.id,
                        proposal_text="Analyze system parameters and quantitative trade-offs.",
                        completed_milestones_json=json.dumps(["m1", "m2"]),
                        decisions_justification="Selected design balancing cost, accuracy, and stability.",
                        final_submission="Completed model with sensitivity trade-offs.",
                        rubric_score=round(p_end, 2),
                        educator_feedback="Solid quantitative justification." if p_end >= 0.75 else "Expand assumption bounds.",
                        status="reviewed" if idx <= 10 else "submitted",
                        created_at=base_now - timedelta(days=4 - pr_i),
                    )
                )

        # Studio 6 Scenarios (3 per persona = 60)
        for sc_i, sc_c in enumerate([first_c, second_c, third_c]):
            db.add(
                ScenarioDecision(
                    user_id=user.id,
                    scenario_slug=("algorithm-scaling-tradeoff", "circuit-load-safety", "sampling-bias-audit")[sc_i % 3],
                    concept_id=sc_c.id,
                    path_taken_json=json.dumps(["start", "optimal_branch"]),
                    chosen_option="memoized_dp" if sc_i == 0 else "controlled_validation",
                    justification_text="Avoids exponential recomputation or confounding.",
                    reasoning_quality_score=round(p_end, 2),
                    outcome_summary="Improved outcome stability.",
                    created_at=base_now - timedelta(days=4 - sc_i),
                )
            )

        # Multi-source Cognitive Evidence (16 per persona = 320 across all 9 evidence types)
        ev_specs = [
            ("diagnostic", first_c.id, p_start >= 0.6, "studio_diagnostic", 12),
            ("diagnostic", second_c.id, p_end >= 0.65, "studio_diagnostic", 10),
            ("written_explanation", first_c.id, p_end >= 0.6, "studio_2_teach_back", 9),
            ("written_explanation", second_c.id, p_end >= 0.65, "studio_2_teach_back", 8),
            ("experiment", first_c.id, p_end >= 0.65, "studio_1_experiment", 8),
            ("experiment", third_c.id, p_end >= 0.7, "studio_1_experiment", 7),
            ("teach_back", first_c.id, p_end >= 0.65, "studio_2_teach_back", 6),
            ("teach_back", second_c.id, p_end >= 0.65, "studio_2_teach_back", 5),
            ("debugging", first_c.id, p_end >= 0.6, "studio_4_debugging", 5),
            ("debugging", third_c.id, p_end >= 0.6, "studio_4_debugging", 4),
            ("project", first_c.id, p_end >= 0.65, "studio_5_project", 4),
            ("scenario", second_c.id, p_end >= 0.65, "studio_6_scenario", 3),
            ("delayed_retest", first_c.id, (p_end >= 0.7 and does_revise), "delayed_retest", 2),
            ("delayed_retest", second_c.id, (p_end >= 0.72 and does_revise), "delayed_retest", 1),
            ("transfer", first_c.id, (p_end >= 0.72 and archetype != "good_familiar_poor_transfer"), "near_transfer", 2),
            ("transfer", second_c.id, (p_end >= 0.75 and archetype != "good_familiar_poor_transfer"), "far_transfer", 1),
        ]
        for ev_type, ev_cid, ev_ok, ev_note, ev_days in ev_specs:
            db.add(
                CognitiveEvidence(
                    user_id=user.id,
                    concept_id=ev_cid,
                    evidence_type=ev_type,
                    written_answer=f"[{archetype}] {ev_type} response",
                    explanation_text=f"[{ev_note}] Synthetic evidence for {archetype}.",
                    is_correct=ev_ok,
                    response_duration_ms=base_rt,
                    confidence_before=int(max(1, min(5, round(conf_mean)))),
                    source_provenance=SYNTHETIC_COHORT_TAG,
                    created_at=base_now - timedelta(days=ev_days),
                )
            )

        # Misconception States (only for personas with recurring error patterns, >=2 evidence items)
        if (p_end < 0.72 or archetype in ("persistent_misconception", "struggles_prereq_dependencies", "overconfident_poor_calibration")) and tax_rows:
            for m_i in range(2):
                tax = tax_rows[(idx + m_i) % len(tax_rows)]
                db.add(
                    LearnerMisconceptionState(
                        user_id=user.id,
                        misconception_id=tax.id,
                        concept_id=tax.concept_id,
                        probability=round(0.48 + 0.14 * (1 - p_end), 3),
                        evidence_count=3 + m_i,
                        status="candidate",
                        supporting_evidence_json=json.dumps([
                            f"Synthetic persona {archetype} recurring errors across diagnostic & debugging.",
                            f"Observed in concept #{tax.concept_id}.",
                        ]),
                        updated_at=base_now - timedelta(days=1),
                    )
                )

        # Interventions (3 per persona = 60, chronological recommended < delivered < evaluated)
        for int_i, int_c in enumerate([first_c, second_c, third_c]):
            rec_ts = base_now - timedelta(days=6 - int_i)
            deliv_ts = rec_ts + timedelta(hours=6)
            eval_ts = deliv_ts + timedelta(hours=36)
            t_score = round(p_end * (0.90 if archetype != "good_familiar_poor_transfer" else 0.45), 3)
            d_score = round(p_end * (0.90 if does_revise else 0.65), 3)
            db.add(
                InterventionRecord(
                    user_id=user.id,
                    concept_id=int_c.id,
                    intervention_type=("prerequisite_reinforcement", "spaced_revision", "worked_example")[int_i % 3],
                    reason=f"Synthetic persona ({archetype}) adaptive intervention #{int_i + 1}.",
                    status="evaluated",
                    pre_mastery=round(p_start, 3),
                    post_mastery=round(p_end, 3),
                    followup_score=round(p_end, 3),
                    delayed_retention_score=d_score,
                    transfer_score=t_score,
                    learning_gain=round(p_end - p_start, 3),
                    recommended_at=rec_ts,
                    delivered_at=deliv_ts,
                    evaluated_at=eval_ts,
                )
            )

        # Cognitive Mission (1 per persona = 20)
        db.add(
            CognitiveMission(
                user_id=user.id,
                mission_title=f"Mastery & Transfer Mission: {first_c.name}",
                target_concept_id=first_c.id,
                mission_reason=f"Adaptive sequence for {archetype}.",
                steps_json=json.dumps([
                    {"step": 1, "studio": "experiment", "title": "Run parameter experiment", "completed": True},
                    {"step": 2, "studio": "teach_back", "title": "Explain core mechanism", "completed": True},
                    {"step": 3, "studio": "debugging", "title": "Repair faulty solution", "completed": p_end >= 0.65},
                ]),
                current_step_index=2 if p_end < 0.65 else 3,
                status="completed" if p_end >= 0.65 else "active",
                created_at=base_now - timedelta(days=5),
            )
        )

        # Agent Execution Logs (2 per persona = 40)
        for log_i, ag_name in enumerate(["MisconceptionDiagnosisAgent", "CognitiveIntelligenceOrchestrator"]):
            db.add(
                AgentExecutionLog(
                    user_id=user.id,
                    orchestrator_run_id=f"syn_run_{idx:02d}_{log_i}",
                    agent_name=ag_name,
                    inputs_summary_json=json.dumps({"archetype": archetype, "cohort": SYNTHETIC_COHORT_TAG}),
                    outputs_summary_json=json.dumps({"p_start": p_start, "p_end": p_end, "concept": first_c.name}),
                    confidence=0.82,
                    uncertainty_note="Synthetic research persona trajectory.",
                    decision_reason=f"Evaluated synthetic persona {archetype}.",
                    executed_at=base_now - timedelta(days=1 + log_i),
                )
            )

    db.commit()
    return get_synthetic_cohort_summary(db)


def reset_synthetic_cohort(db: Session) -> dict:
    """Safely delete ONLY synthetic_research users and their dependent records."""
    syn_users = db.query(User).filter(User.cohort_type == SYNTHETIC_COHORT_TAG).all()
    syn_ids = [u.id for u in syn_users]
    if not syn_ids:
        return {"deleted_users": 0, "status": "already_empty"}

    for model in (
        AgentExecutionLog,
        InterventionRecord,
        CognitiveEvidence,
        LearnerMisconceptionState,
        MasterySnapshot,
        LearnerConceptMastery,
        ConfidenceRecord,
        InteractionEvent,
        QuestionAttempt,
        LearningSession,
        RetentionEstimate,
        RevisionActivity,
        ExperimentRecord,
        TeachBackSession,
        ConceptMapRecord,
        DebuggingAttempt,
        ProjectSubmission,
        ScenarioDecision,
        CognitiveMission,
        DigitalTwinSnapshot,
    ):
        db.query(model).filter(model.user_id.in_(syn_ids)).delete(synchronize_session=False)

    deleted_users = db.query(User).filter(User.id.in_(syn_ids)).delete(synchronize_session=False)
    db.commit()
    return {"deleted_users": deleted_users, "status": "reset_complete"}


def get_synthetic_cohort_summary(db: Session) -> dict:
    syn_users = (
        db.query(User)
        .filter(User.cohort_type == SYNTHETIC_COHORT_TAG)
        .order_by(User.id.asc())
        .all()
    )
    syn_ids = [u.id for u in syn_users]
    if not syn_ids:
        return {
            "status": "not_seeded",
            "cohort_type": SYNTHETIC_COHORT_TAG,
            "personas_count": 0,
            "attempts_count": 0,
            "sessions_count": 0,
            "confidence_records_count": 0,
            "personas": [],
            "disclosure": "Synthetic Research Cohort is not currently seeded.",
        }

    attempts_count = db.query(QuestionAttempt).filter(QuestionAttempt.user_id.in_(syn_ids)).count()
    sessions_count = db.query(LearningSession).filter(LearningSession.user_id.in_(syn_ids)).count()
    conf_count = db.query(ConfidenceRecord).filter(ConfidenceRecord.user_id.in_(syn_ids)).count()
    ev_count = db.query(CognitiveEvidence).filter(CognitiveEvidence.user_id.in_(syn_ids)).count()
    intv_count = db.query(InterventionRecord).filter(InterventionRecord.user_id.in_(syn_ids)).count()

    personas_out = []
    for u in syn_users:
        atts = db.query(QuestionAttempt).filter(QuestionAttempt.user_id == u.id).all()
        ms = db.query(LearnerConceptMastery).filter(LearnerConceptMastery.user_id == u.id).all()
        mean_m = round(sum(m.p_mastery for m in ms) / len(ms), 3) if ms else 0.0
        acc = round(sum(1 for a in atts if a.is_correct) / len(atts), 3) if atts else 0.0
        personas_out.append(
            {
                "user_id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "attempts_count": len(atts),
                "accuracy": acc,
                "mean_bkt_mastery": mean_m,
            }
        )

    return {
        "status": "seeded",
        "cohort_type": SYNTHETIC_COHORT_TAG,
        "personas_count": len(syn_users),
        "attempts_count": attempts_count,
        "sessions_count": sessions_count,
        "confidence_records_count": conf_count,
        "cognitive_evidence_count": ev_count,
        "interventions_count": intv_count,
        "personas": personas_out,
        "disclosure": (
            "Synthetic Research Cohort: 20 simulated learner personas generated with explicit "
            "synthetic_research provenance, isolated from real NEUROTRACE user accounts."
        ),
    }


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "seed"
    init_db()
    db = SessionLocal()
    try:
        if cmd == "reset":
            print(json.dumps(reset_synthetic_cohort(db), indent=2))
        else:
            res = seed_synthetic_cohort(db)
            print(json.dumps({k: v for k, v in res.items() if k != "personas"}, indent=2))
    finally:
        db.close()
