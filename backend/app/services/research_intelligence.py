"""
NEUROTRACE X Part D: Research-Oriented Cognitive Intelligence Capabilities
D1: Cognitive Dependency & Failure Propagation Engine
D2: Counterfactual Learning Laboratory
D3: Knowledge Evolution & Concept Stability Observatory
D5: Independent Knowledge Transfer Challenges (Near vs Far Transfer)
D6: Intervention Effectiveness Observatory
"""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ..models import (
    CognitiveEvidence,
    Concept,
    ConceptPrerequisite,
    InterventionRecord,
    LearnerConceptMastery,
    MasterySnapshot,
    RetentionEstimate,
    User,
)
from .ml_bkt import bkt_step, get_bkt_params_for_concept, get_learner_bkt_profile
from .ml_retention import get_learner_retention_profile


TRANSFER_CHALLENGES = [
    {
        "slug": "near-transfer-sorting-warehouse",
        "concept_slug": "searching-and-sorting",
        "transfer_type": "near_transfer",
        "title": "Warehouse Parcel Priority Sorting (Near Transfer)",
        "prompt": (
            "A fulfillment center must sort 100,000 parcels by urgency tier (1-5) while preserving "
            "the original arrival order of parcels within the same tier. Which sorting property is essential?"
        ),
        "options": [
            {"id": "A", "text": "Stability (e.g., Merge Sort or Counting/Timsort)"},
            {"id": "B", "text": "In-place unstable partitioning (standard Quicksort)"},
            {"id": "C", "text": "O(n^2) worst-case swaps regardless of order"},
            {"id": "D", "text": "Random pivot selection without tie-breaking"},
        ],
        "correct_option": "A",
        "explanation": "Preserving relative order among equal keys requires a stable sorting algorithm.",
    },
    {
        "slug": "far-transfer-graph-supply-chain",
        "concept_slug": "trees-and-graphs",
        "transfer_type": "far_transfer",
        "title": "Hospital Supply Dependency Deadlock (Far Transfer)",
        "prompt": (
            "In a regional hospital supply network, clinic shipments form directed dependencies. "
            "Before scheduling deliveries, how can planners detect an impossible circular dependency?"
        ),
        "options": [
            {"id": "A", "text": "Run cycle detection / topological sort (Kahn's or DFS 3-color) on the directed graph"},
            {"id": "B", "text": "Sort clinics alphabetically by name"},
            {"id": "C", "text": "Compute the arithmetic mean of shipment weights"},
            {"id": "D", "text": "Use binary search on the clinic IDs"},
        ],
        "correct_option": "A",
        "explanation": "A valid linear schedule exists if and only if the directed dependency graph is a DAG (acyclic).",
    },
    {
        "slug": "far-transfer-ohm-solar-microgrid",
        "concept_slug": "ohms-law-circuits",
        "transfer_type": "far_transfer",
        "title": "Solar Microgrid Cable Drop Diagnosis (Far Transfer)",
        "prompt": (
            "A 24V DC microgrid line delivers current to a sensor array over a long corroded cable whose "
            "resistance doubles from 2 Ohm to 4 Ohm while load voltage remains regulated. What happens to cable current?"
        ),
        "options": [
            {"id": "A", "text": "Current halves because I = V / R"},
            {"id": "B", "text": "Current doubles because I = V * R"},
            {"id": "C", "text": "Current stays unchanged regardless of resistance"},
            {"id": "D", "text": "Voltage automatically quadruples"},
        ],
        "correct_option": "A",
        "explanation": "By Ohm's Law (I = V / R), doubling resistance at constant voltage halves current.",
    },
]


def analyze_dependency_propagation(
    db: Session,
    concept_id: int,
    user_id: int,
    simulated_prereq_gain: float = 0.25,
) -> dict:
    """D1: Trace upstream prerequisites, downstream dependents, bottlenecks, and simulated propagation."""
    concepts = db.query(Concept).all()
    c_map = {c.id: c for c in concepts}
    if concept_id not in c_map:
        return {"status": "not_found", "concept_id": concept_id}

    prereqs = db.query(ConceptPrerequisite).all()
    parents_of: dict[int, list[int]] = defaultdict(list)
    children_of: dict[int, list[int]] = defaultdict(list)
    for edge in prereqs:
        parents_of[edge.concept_id].append(edge.prerequisite_concept_id)
        children_of[edge.prerequisite_concept_id].append(edge.concept_id)

    bkt = get_learner_bkt_profile(db, user_id)
    m_map = {c["concept_id"]: c["p_mastery"] for c in bkt["concepts"]}
    att_map = {c["concept_id"]: c["attempts_count"] for c in bkt["concepts"]}

    # BFS upstream
    upstream_ids: list[int] = []
    q = deque(parents_of.get(concept_id, []))
    seen_up = {concept_id}
    while q:
        nid = q.popleft()
        if nid in seen_up or nid not in c_map:
            continue
        seen_up.add(nid)
        upstream_ids.append(nid)
        for p in parents_of.get(nid, []):
            q.append(p)

    # BFS downstream
    downstream_ids: list[int] = []
    q_d = deque(children_of.get(concept_id, []))
    seen_dn = {concept_id}
    while q_d:
        nid = q_d.popleft()
        if nid in seen_dn or nid not in c_map:
            continue
        seen_dn.add(nid)
        downstream_ids.append(nid)
        for ch in children_of.get(nid, []):
            q_d.append(ch)

    weak_upstream = [uid for uid in upstream_ids if m_map.get(uid, 0.25) < 0.65]
    exposure = round(len(weak_upstream) / max(1, len(upstream_ids)), 3) if upstream_ids else 0.0
    is_bottleneck = len(downstream_ids) >= 2 and m_map.get(concept_id, 0.25) < 0.65

    # Simulated propagation (explicitly hypothetical!)
    downstream_sim = []
    for did in downstream_ids:
        base_m = m_map.get(did, 0.25)
        sim_gain = round(simulated_prereq_gain * 0.45 * (1.0 - base_m), 4)
        downstream_sim.append(
            {
                "concept_id": did,
                "concept_name": c_map[did].name,
                "observed_bkt_mastery": round(base_m, 4),
                "simulated_mastery_after_prereq_boost": round(min(0.98, base_m + sim_gain), 4),
                "simulated_delta": sim_gain,
            }
        )

    return {
        "concept_id": concept_id,
        "concept_name": c_map[concept_id].name,
        "observed_mastery": round(m_map.get(concept_id, 0.25), 4),
        "attempts_count": att_map.get(concept_id, 0),
        "dependency_exposure_score": exposure,
        "is_bottleneck": is_bottleneck,
        "upstream_prerequisites": [
            {
                "concept_id": uid,
                "concept_name": c_map[uid].name,
                "observed_bkt_mastery": round(m_map.get(uid, 0.25), 4),
                "is_weak": uid in weak_upstream,
            }
            for uid in upstream_ids
        ],
        "downstream_dependents": downstream_sim,
        "epistemic_note": (
            "Observed BKT mastery values are measured estimates; downstream mastery boosts are "
            "hypothetical graph-propagation simulations and do not imply deterministic causal transfer."
        ),
    }


def compare_counterfactual_strategies(db: Session, user_id: int, concept_id: int) -> dict:
    """D2: Compare 4 hypothetical learning strategies anchored on real learner BKT state."""
    bkt = get_learner_bkt_profile(db, user_id)
    target = next((c for c in bkt["concepts"] if c["concept_id"] == concept_id), None)
    base_m = target["p_mastery"] if target else 0.25
    params = get_bkt_params_for_concept(db, concept_id)

    strategies = [
        ("direct_practice", "Direct MCQ Practice", 0.70, 1.0, "Practices target concept directly without prerequisite review."),
        ("prereq_first", "Prerequisite-First Reinforcement", 0.80, 1.15, "Strengthens weak upstream prerequisites before target drills."),
        ("spaced_revision", "Spaced Revision Before Assessment", 0.78, 1.10, "Interleaves spaced recall checks to stabilize retention."),
        ("experiment_teachback", "Experimentation + Teach-Back", 0.84, 1.22, "Combines Studio 1 parameter experiments with Studio 2 explanation."),
    ]

    scenarios = []
    for key, label, assumed_acc, eff_mult, desc in strategies:
        p = base_m
        traj = [{"step": 0, "projected_mastery": round(p, 4)}]
        for day in range(1, 8):
            is_corr = (day / 7.0) <= assumed_acc
            p, _ = bkt_step(p, is_corr, min(0.4, params.p_t * eff_mult), params.p_g, params.p_s)
            traj.append({"step": day, "projected_mastery": round(p, 4)})
        scenarios.append(
            {
                "strategy_key": key,
                "label": label,
                "description": desc,
                "assumed_accuracy": assumed_acc,
                "baseline_mastery": round(base_m, 4),
                "projected_day7_mastery": round(p, 4),
                "projected_gain": round(p - base_m, 4),
                "trajectory": traj,
                "status": "hypothetical_simulation",
            }
        )

    return {
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": (target.get("concept_name") or target.get("name")) if target else f"Concept {concept_id}",
        "baseline_observed_mastery": round(base_m, 4),
        "scenarios": scenarios,
        "disclaimer": "All counterfactual strategy curves are hypothetical simulations, not measured learning gains.",
    }


def build_concept_stability_observatory(db: Session, user_id: int) -> dict:
    """D3: Track initial vs peak vs latest mastery, retention, regression, and transfer evidence."""
    concepts = db.query(Concept).order_by(Concept.id.asc()).all()
    ret_map = {r["concept_id"]: r for r in get_learner_retention_profile(db, user_id)["estimates"]}

    rows = []
    for c in concepts:
        snaps = (
            db.query(MasterySnapshot)
            .filter(
                MasterySnapshot.user_id == user_id,
                MasterySnapshot.concept_id == c.id,
                MasterySnapshot.estimation_method == "bkt_standard",
            )
            .order_by(MasterySnapshot.computed_at.asc(), MasterySnapshot.id.asc())
            .all()
        )
        lcm = (
            db.query(LearnerConceptMastery)
            .filter(LearnerConceptMastery.user_id == user_id, LearnerConceptMastery.concept_id == c.id)
            .first()
        )
        transfer_evs = (
            db.query(CognitiveEvidence)
            .filter(
                CognitiveEvidence.user_id == user_id,
                CognitiveEvidence.concept_id == c.id,
                CognitiveEvidence.evidence_type == "transfer",
            )
            .all()
        )
        delayed_intv = (
            db.query(InterventionRecord)
            .filter(
                InterventionRecord.user_id == user_id,
                InterventionRecord.concept_id == c.id,
                InterventionRecord.delayed_retention_score.isnot(None),
            )
            .all()
        )

        init_m = snaps[0].mastery_score if snaps else None
        peak_m = max((s.mastery_score for s in snaps), default=None)
        latest_m = lcm.p_mastery if lcm else (snaps[-1].mastery_score if snaps else None)
        regression = round(peak_m - latest_m, 4) if (peak_m is not None and latest_m is not None) else 0.0
        ret_info = ret_map.get(c.id, {})
        est_ret = ret_info.get("estimated_retention")
        has_transfer = len(transfer_evs) > 0
        has_delayed = len(delayed_intv) > 0

        if not snaps and (not lcm or lcm.attempts_count < 3):
            stability = "insufficient_data"
        elif regression > 0.08:
            stability = "regressing"
        elif (latest_m or 0) >= 0.70 and (has_transfer or has_delayed):
            stability = "stable_verified"
        elif (latest_m or 0) >= 0.70:
            stability = "provisional_unverified"
        else:
            stability = "developing"

        rows.append(
            {
                "concept_id": c.id,
                "concept_name": c.name,
                "attempts_count": lcm.attempts_count if lcm else 0,
                "initial_mastery": round(init_m, 4) if init_m is not None else None,
                "peak_mastery": round(peak_m, 4) if peak_m is not None else None,
                "latest_mastery": round(latest_m, 4) if latest_m is not None else None,
                "regression_from_peak": regression,
                "estimated_retention": est_ret,
                "transfer_evidence_count": len(transfer_evs),
                "delayed_retest_count": len(delayed_intv),
                "stability_classification": stability,
            }
        )

    return {
        "user_id": user_id,
        "concepts": rows,
        "note": "Distinguishes provisional high mastery from stable learning backed by delayed retest or transfer evidence.",
    }


def submit_transfer_challenge(
    db: Session,
    user_id: int,
    challenge_slug: str,
    chosen_option: str,
    explanation_text: str,
) -> dict:
    """D5: Evaluate and persist independent near/far transfer challenge evidence."""
    ch = next((item for item in TRANSFER_CHALLENGES if item["slug"] == challenge_slug), None)
    if not ch:
        raise ValueError(f"Unknown transfer challenge: {challenge_slug}")
    concept = db.query(Concept).filter(Concept.slug == ch["concept_slug"]).first()
    is_correct = chosen_option.strip().upper() == ch["correct_option"]

    ev = CognitiveEvidence(
        user_id=user_id,
        concept_id=concept.id if concept else None,
        evidence_type="transfer",
        written_answer=chosen_option.strip().upper(),
        explanation_text=f"[{ch['transfer_type']}] {explanation_text.strip()}",
        is_correct=is_correct,
        source_provenance="neurotrace_transfer_studio",
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)

    return {
        "evidence_id": ev.id,
        "challenge_slug": ch["slug"],
        "transfer_type": ch["transfer_type"],
        "is_correct": is_correct,
        "correct_option": ch["correct_option"],
        "explanation": ch["explanation"],
        "note": "Near and far transfer are tracked separately from familiar practice question scores.",
    }


def build_intervention_observatory(db: Session, user_id: Optional[int] = None, cohort: str = "real") -> dict:
    """D6: Intervention Effectiveness Observatory with pre/post, delayed, and transfer outcomes."""
    q = db.query(InterventionRecord, User, Concept).join(User, InterventionRecord.user_id == User.id).outerjoin(
        Concept, InterventionRecord.concept_id == Concept.id
    )
    if user_id is not None:
        q = q.filter(InterventionRecord.user_id == user_id)
    elif cohort == "synthetic":
        q = q.filter(User.cohort_type == "synthetic_research")
    elif cohort != "all":
        q = q.filter(User.cohort_type == "real")

    rows = q.order_by(InterventionRecord.recommended_at.desc()).limit(50).all()
    items = []
    gains = []
    for rec, usr, con in rows:
        if rec.learning_gain is not None:
            gains.append(rec.learning_gain)
        items.append(
            {
                "id": rec.id,
                "user_id": rec.user_id,
                "learner_name": usr.full_name,
                "cohort_type": usr.cohort_type,
                "concept_name": con.name if con else "General",
                "intervention_type": rec.intervention_type,
                "status": rec.status,
                "pre_mastery": rec.pre_mastery,
                "post_mastery": rec.post_mastery,
                "followup_score": rec.followup_score,
                "delayed_retention_score": rec.delayed_retention_score,
                "transfer_score": rec.transfer_score,
                "learning_gain": rec.learning_gain,
            }
        )

    return {
        "total_interventions": len(items),
        "mean_observed_gain": round(sum(gains) / len(gains), 4) if gains else None,
        "items": items,
        "epistemic_note": (
            "Observational pre/post intervention records do not establish causal effectiveness "
            "without controlled assignment and delayed/transfer follow-ups."
        ),
    }


def build_learning_path_intelligence(db: Session, user_id: Optional[int] = None, cohort: str = "real") -> dict:
    """Module 17: Topological prerequisite sequencing, bottlenecks, and estimated study effort."""
    concepts = db.query(Concept).order_by(Concept.difficulty_level.asc(), Concept.id.asc()).all()
    c_map = {c.id: c for c in concepts}
    prereqs = db.query(ConceptPrerequisite).all()

    indegree = {c.id: 0 for c in concepts}
    children: dict[int, list[int]] = defaultdict(list)
    parents: dict[int, list[int]] = defaultdict(list)
    for e in prereqs:
        if e.concept_id in c_map and e.prerequisite_concept_id in c_map:
            indegree[e.concept_id] += 1
            children[e.prerequisite_concept_id].append(e.concept_id)
            parents[e.concept_id].append(e.prerequisite_concept_id)

    mastery_by_cid: dict[int, float] = {}
    if user_id is not None:
        bkt = get_learner_bkt_profile(db, user_id)
        mastery_by_cid = {c["concept_id"]: c["p_mastery"] for c in bkt["concepts"]}
    elif cohort == "synthetic":
        syn_ids = [u.id for u in db.query(User).filter(User.cohort_type == "synthetic_research").all()]
        if syn_ids:
            for cid in c_map:
                rows = db.query(LearnerConceptMastery).filter(
                    LearnerConceptMastery.user_id.in_(syn_ids),
                    LearnerConceptMastery.concept_id == cid,
                ).all()
                mastery_by_cid[cid] = round(sum(r.p_mastery for r in rows) / len(rows), 4) if rows else 0.25

    q = deque([cid for cid, deg in indegree.items() if deg == 0])
    topo_order: list[int] = []
    while q:
        curr = q.popleft()
        topo_order.append(curr)
        for ch in children.get(curr, []):
            indegree[ch] -= 1
            if indegree[ch] == 0:
                q.append(ch)
    for cid in c_map:
        if cid not in topo_order:
            topo_order.append(cid)

    recommended_path = []
    for step_idx, cid in enumerate(topo_order, start=1):
        c = c_map[cid]
        m = mastery_by_cid.get(cid, 0.25)
        gap = max(0.0, 0.85 - m)
        est_minutes = int(round(15 + gap * 60 + c.difficulty_level * 5))
        recommended_path.append(
            {
                "order": step_idx,
                "concept_id": cid,
                "concept_name": c.name,
                "difficulty_level": c.difficulty_level,
                "current_mastery": round(m, 4),
                "downstream_count": len(children.get(cid, [])),
                "prerequisite_names": [c_map[p].name for p in parents.get(cid, [])],
                "is_bottleneck": len(children.get(cid, [])) >= 2 and m < 0.65,
                "estimated_study_minutes": est_minutes,
            }
        )

    return {
        "scope": "persona" if user_id else cohort,
        "recommended_path": recommended_path,
        "total_estimated_minutes": sum(s["estimated_study_minutes"] for s in recommended_path),
        "bottleneck_count": sum(1 for s in recommended_path if s["is_bottleneck"]),
    }


def build_synthetic_cohort_aggregate(db: Session) -> dict:
    """Fast aggregated analytics across the entire 20-persona Synthetic Research Cohort."""
    from ..models import (
        ConceptMapRecord,
        DebuggingAttempt,
        ExperimentRecord,
        LearningSession,
        ProjectSubmission,
        QuestionAttempt,
        ScenarioDecision,
        TeachBackSession,
    )

    syn_users = db.query(User).filter(User.cohort_type == "synthetic_research").order_by(User.id.asc()).all()
    syn_ids = [u.id for u in syn_users]
    if not syn_ids:
        return {"status": "not_seeded", "personas_count": 0}

    concepts = db.query(Concept).order_by(Concept.id.asc()).all()
    c_map = {c.id: c for c in concepts}

    attempts = db.query(QuestionAttempt).filter(QuestionAttempt.user_id.in_(syn_ids)).all()
    masteries = db.query(LearnerConceptMastery).filter(LearnerConceptMastery.user_id.in_(syn_ids)).all()
    evidences = db.query(CognitiveEvidence).filter(CognitiveEvidence.user_id.in_(syn_ids)).all()
    interventions = db.query(InterventionRecord).filter(InterventionRecord.user_id.in_(syn_ids)).all()

    by_concept_m: dict[int, list[float]] = defaultdict(list)
    for m in masteries:
        by_concept_m[m.concept_id].append(m.p_mastery)
    by_concept_att: dict[int, list[int]] = defaultdict(list)
    by_date: dict[str, dict[str, int]] = defaultdict(lambda: {"attempts": 0, "correct": 0})
    conf_bins: dict[int, dict[str, int]] = {i: {"total": 0, "correct": 0} for i in range(1, 6)}

    for a in attempts:
        by_concept_att[a.concept_id].append(1 if a.is_correct else 0)
        day_str = a.created_at.strftime("%Y-%m-%d")
        by_date[day_str]["attempts"] += 1
        if a.is_correct:
            by_date[day_str]["correct"] += 1
        if a.confidence_before and 1 <= a.confidence_before <= 5:
            conf_bins[a.confidence_before]["total"] += 1
            if a.is_correct:
                conf_bins[a.confidence_before]["correct"] += 1

    concept_overview = []
    for c in concepts:
        ms = by_concept_m.get(c.id, [])
        atts = by_concept_att.get(c.id, [])
        if not ms and not atts:
            continue
        concept_overview.append(
            {
                "concept_id": c.id,
                "concept_name": c.name,
                "mean_bkt_mastery": round(sum(ms) / len(ms), 4) if ms else None,
                "empirical_accuracy": round(sum(atts) / len(atts), 4) if atts else None,
                "attempts_count": len(atts),
            }
        )

    ev_by_type: dict[str, int] = defaultdict(int)
    transfer_near = []
    transfer_far = []
    for ev in evidences:
        ev_by_type[ev.evidence_type] += 1
        if ev.evidence_type == "transfer" and ev.is_correct is not None:
            if "far_transfer" in (ev.explanation_text or ""):
                transfer_far.append(1 if ev.is_correct else 0)
            else:
                transfer_near.append(1 if ev.is_correct else 0)

    studio_counts = {
        "experiments": db.query(ExperimentRecord).filter(ExperimentRecord.user_id.in_(syn_ids)).count(),
        "teach_backs": db.query(TeachBackSession).filter(TeachBackSession.user_id.in_(syn_ids)).count(),
        "concept_maps": db.query(ConceptMapRecord).filter(ConceptMapRecord.user_id.in_(syn_ids)).count(),
        "debugging": db.query(DebuggingAttempt).filter(DebuggingAttempt.user_id.in_(syn_ids)).count(),
        "projects": db.query(ProjectSubmission).filter(ProjectSubmission.user_id.in_(syn_ids)).count(),
        "scenarios": db.query(ScenarioDecision).filter(ScenarioDecision.user_id.in_(syn_ids)).count(),
    }

    return {
        "status": "seeded",
        "cohort_type": "synthetic_research",
        "personas_count": len(syn_users),
        "attempts_count": len(attempts),
        "sessions_count": db.query(LearningSession).filter(LearningSession.user_id.in_(syn_ids)).count(),
        "overall_accuracy": round(sum(1 for a in attempts if a.is_correct) / len(attempts), 4) if attempts else 0.0,
        "concept_overview": concept_overview,
        "activity_calendar": [{"date": d, **vals} for d, vals in sorted(by_date.items())],
        "confidence_vs_accuracy": [
            {
                "confidence": lvl,
                "expected_pct": lvl * 20,
                "observed_pct": round(100.0 * conf_bins[lvl]["correct"] / conf_bins[lvl]["total"], 1)
                if conf_bins[lvl]["total"] > 0
                else 0.0,
                "count": conf_bins[lvl]["total"],
            }
            for lvl in range(1, 6)
        ],
        "evidence_distribution": [{"source": k, "count": v} for k, v in sorted(ev_by_type.items())],
        "studio_counts": studio_counts,
        "transfer_summary": {
            "near_transfer_count": len(transfer_near),
            "near_transfer_accuracy": round(sum(transfer_near) / len(transfer_near), 4) if transfer_near else None,
            "far_transfer_count": len(transfer_far),
            "far_transfer_accuracy": round(sum(transfer_far) / len(transfer_far), 4) if transfer_far else None,
        },
        "interventions_count": len(interventions),
        "mean_intervention_gain": round(
            sum(i.learning_gain for i in interventions if i.learning_gain is not None)
            / max(1, sum(1 for i in interventions if i.learning_gain is not None)),
            4,
        )
        if interventions
        else None,
    }
