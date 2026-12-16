import json
from collections import defaultdict, deque
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..models import (
    CognitiveEvidence,
    Concept,
    ConceptPrerequisite,
    LearnerMisconceptionState,
    MisconceptionTaxonomy,
    QuestionAttempt,
    QuestionDistractorMisconception,
)
from ..services.ml_bkt import get_learner_bkt_profile
from ..services.ml_calibration import compute_confidence_calibration
from ..services.ml_retention import get_learner_retention_profile
from .base import AgentResult


class KnowledgeStateAgent:
    """Agent 1: Evaluates BKT posterior mastery, empirical accuracy, and evidence sufficiency."""

    name = "KnowledgeStateAgent"

    def run(self, db: Session, user_id: int) -> AgentResult:
        bkt = get_learner_bkt_profile(db, user_id)
        active = [c for c in bkt["concepts"] if c["estimation_status"] == "active"]
        total_attempts = sum(c["attempts_count"] for c in bkt["concepts"])
        conf = min(0.95, 0.25 + 0.1 * len(active))
        return AgentResult(
            agent_name=self.name,
            inputs_summary={"user_id": user_id, "total_attempts": total_attempts},
            outputs={"concepts": bkt["concepts"], "active_concepts_count": len(active)},
            confidence=conf,
            uncertainty_note=(
                f"{len(bkt['concepts']) - len(active)} concept(s) have insufficient observations (<3 attempts)."
            ),
            decision_reason="Aggregated chronological BKT posteriors separately from empirical accuracy.",
            allowed_actions=["read_bkt_mastery", "flag_insufficient_data"],
        )


class MisconceptionDiagnosisAgent:
    """
    Agent 2: Diagnoses candidate vs confirmed misconceptions from distractor selections,
    written explanations, diagnostic responses, retries, and answer changes.
    Never treats a single wrong MCQ as proof of a misconception.
    """

    name = "MisconceptionDiagnosisAgent"

    def run(self, db: Session, user_id: int, persist: bool = True) -> AgentResult:
        taxonomy = db.query(MisconceptionTaxonomy).all()
        mc_by_id = {m.id: m for m in taxonomy}
        concepts = {c.id: c for c in db.query(Concept).all()}

        attempts = (
            db.query(QuestionAttempt)
            .filter(QuestionAttempt.user_id == user_id)
            .order_by(QuestionAttempt.created_at.asc())
            .all()
        )
        evidences = (
            db.query(CognitiveEvidence)
            .filter(CognitiveEvidence.user_id == user_id)
            .order_by(CognitiveEvidence.created_at.asc())
            .all()
        )
        distractor_map: dict[tuple[int, str], list[QuestionDistractorMisconception]] = defaultdict(list)
        for d in db.query(QuestionDistractorMisconception).all():
            distractor_map[(d.question_id, d.option_id.upper())].append(d)

        # Accumulate evidence per misconception_id
        ev_by_mc: dict[int, list[dict]] = defaultdict(list)
        score_by_mc: dict[int, float] = defaultdict(float)

        for att in attempts:
            if not att.is_correct:
                links = distractor_map.get((att.question_id, att.submitted_answer.strip().upper()), [])
                for link in links:
                    weight = link.diagnostic_weight + (0.10 if att.retry_count > 0 else 0.0)
                    score_by_mc[link.misconception_id] += weight
                    ev_by_mc[link.misconception_id].append({
                        "source": "mcq_distractor",
                        "record_id": f"att_{att.id}",
                        "question_id": att.question_id,
                        "option": att.submitted_answer,
                        "weight": round(weight, 2),
                    })

        # Consume ALL studio & follow-up CognitiveEvidence types (deduplicated by evidence.id)
        seen_ev_ids: set[int] = set()
        for ev in evidences:
            if ev.id in seen_ev_ids:
                continue
            seen_ev_ids.add(ev.id)

            matching_mcs = [mc for mc in taxonomy if mc.concept_id == ev.concept_id]
            if not matching_mcs:
                continue

            if ev.evidence_type in (
                "diagnostic",
                "written_explanation",
                "experiment",
                "teach_back",
                "concept_map",
                "debugging",
                "project",
                "scenario",
            ):
                if ev.is_correct is False:
                    weight = 0.45 if ev.evidence_type in ("diagnostic", "written_explanation", "debugging") else 0.30
                    for mc in matching_mcs:
                        score_by_mc[mc.id] += weight
                        ev_by_mc[mc.id].append({
                            "source": ev.evidence_type,
                            "record_id": f"ev_{ev.id}",
                            "evidence_id": ev.id,
                            "weight": weight,
                        })
                elif ev.is_correct is True:
                    # Positive studio evidence attenuates unconfirmed misconception score
                    for mc in matching_mcs:
                        if score_by_mc[mc.id] > 0:
                            score_by_mc[mc.id] = max(0.05, score_by_mc[mc.id] - 0.15)
                            ev_by_mc[mc.id].append({
                                "source": f"{ev.evidence_type}_positive",
                                "record_id": f"ev_{ev.id}",
                                "evidence_id": ev.id,
                                "weight": -0.15,
                            })
            elif ev.evidence_type in ("independent_followup", "delayed_retest", "transfer"):
                if ev.is_correct is True:
                    for mc in matching_mcs:
                        if score_by_mc[mc.id] > 0:
                            score_by_mc[mc.id] = max(0.0, score_by_mc[mc.id] - 0.25)
                            ev_by_mc[mc.id].append({
                                "source": f"{ev.evidence_type}_passed",
                                "record_id": f"ev_{ev.id}",
                                "evidence_id": ev.id,
                                "weight": -0.25,
                            })
                elif ev.is_correct is False:
                    for mc in matching_mcs:
                        score_by_mc[mc.id] += 0.35
                        ev_by_mc[mc.id].append({
                            "source": ev.evidence_type,
                            "record_id": f"ev_{ev.id}",
                            "evidence_id": ev.id,
                            "weight": 0.35,
                        })

        diagnoses = []
        for mc_id, mc in mc_by_id.items():
            ev_list = ev_by_mc.get(mc_id, [])
            negative_ev_count = sum(1 for e in ev_list if e["weight"] > 0)
            ev_count = len(ev_list)
            raw_prob = min(0.95, max(0.0, score_by_mc.get(mc_id, 0.0)))

            # Single wrong MCQ or single weak signal is NEVER proof -> candidate only
            has_strong_corroboration = negative_ev_count >= 2 or any(
                e["source"] in ("diagnostic", "written_explanation", "debugging") for e in ev_list if e["weight"] > 0
            )
            if negative_ev_count == 0:
                status = "insufficient_evidence"
                prob = 0.0
            elif negative_ev_count == 1 and not has_strong_corroboration:
                status = "candidate"
                prob = min(0.45, raw_prob)
            elif negative_ev_count == 1 and has_strong_corroboration:
                # Even 1 diagnostic signal stays candidate unless >=2 total negative signals or >=0.65
                status = "confirmed" if raw_prob >= 0.65 else "candidate"
                prob = round(raw_prob, 4)
            else:
                status = "confirmed" if raw_prob >= 0.65 else "candidate"
                prob = round(raw_prob, 4)

            if persist and ev_count > 0:
                row = (
                    db.query(LearnerMisconceptionState)
                    .filter(
                        LearnerMisconceptionState.user_id == user_id,
                        LearnerMisconceptionState.misconception_id == mc_id,
                    )
                    .first()
                )
                if not row:
                    row = LearnerMisconceptionState(
                        user_id=user_id,
                        misconception_id=mc_id,
                        concept_id=mc.concept_id,
                        probability=prob,
                        evidence_count=ev_count,
                        status=status,
                        supporting_evidence_json=json.dumps(ev_list),
                    )
                    db.add(row)
                else:
                    row.probability = prob
                    row.evidence_count = ev_count
                    row.status = status
                    row.supporting_evidence_json = json.dumps(ev_list)
                    row.updated_at = datetime.now(timezone.utc)

            if ev_count > 0:
                diagnoses.append({
                    "misconception_id": mc_id,
                    "code": mc.code,
                    "name": mc.name,
                    "concept_id": mc.concept_id,
                    "concept_name": concepts[mc.concept_id].name if mc.concept_id in concepts else "",
                    "prerequisite_concept_id": mc.prerequisite_concept_id,
                    "probability": round(prob, 4),
                    "evidence_count": ev_count,
                    "status": status,
                    "supporting_evidence": ev_list,
                    "note": (
                        "Single wrong MCQ is candidate evidence only; additional diagnostic evidence needed."
                        if status == "candidate" and ev_count == 1
                        else "Multiple corroborating error/diagnostic signals observed."
                    ),
                })

        if persist:
            db.commit()

        diagnoses.sort(key=lambda x: x["probability"], reverse=True)
        return AgentResult(
            agent_name=self.name,
            inputs_summary={"attempts": len(attempts), "cognitive_evidences": len(evidences)},
            outputs={"diagnoses": diagnoses, "confirmed_count": sum(1 for d in diagnoses if d["status"] == "confirmed")},
            confidence=0.75 if diagnoses else 0.25,
            uncertainty_note="Candidate misconceptions from single distractors require follow-up diagnostic questions.",
            decision_reason="Evaluated distractor patterns and diagnostic/written evidence without treating 1 wrong MCQ as proof.",
            allowed_actions=["flag_candidate_misconception", "request_diagnostic_question"],
        )


class MetacognitiveAgent:
    """Agent 3: Analyzes confidence vs correctness, confidence vs BKT mastery, false mastery, and confidence trends."""

    name = "MetacognitiveAgent"

    def run(self, db: Session, user_id: int) -> AgentResult:
        cal = compute_confidence_calibration(db, user_id)
        bkt = get_learner_bkt_profile(db, user_id)
        bkt_by_cid = {c["concept_id"]: c for c in bkt["concepts"]}

        rated = (
            db.query(QuestionAttempt)
            .filter(QuestionAttempt.user_id == user_id, QuestionAttempt.confidence_before.isnot(None))
            .order_by(QuestionAttempt.created_at.asc())
            .all()
        )
        false_mastery_concepts = []
        for cid, info in bkt_by_cid.items():
            c_rated = [a for a in rated if a.concept_id == cid]
            if c_rated:
                mean_conf = sum(a.confidence_before for a in c_rated) / (5.0 * len(c_rated))
                if mean_conf >= 0.70 and info["p_mastery"] < 0.55:
                    false_mastery_concepts.append({
                        "concept_id": cid,
                        "concept_name": info["name"],
                        "mean_confidence_prob": round(mean_conf, 2),
                        "bkt_mastery": info["p_mastery"],
                    })

        conf_trend = [
            {"step": idx + 1, "confidence": a.confidence_before, "is_correct": a.is_correct}
            for idx, a in enumerate(rated[-20:])
        ]

        return AgentResult(
            agent_name=self.name,
            inputs_summary={"rated_attempts": len(rated)},
            outputs={
                "calibration": cal,
                "false_mastery_concepts": false_mastery_concepts,
                "confidence_trend": conf_trend,
            },
            confidence=0.80 if len(rated) >= 3 else 0.30,
            uncertainty_note="Self-reported confidence reflects metacognitive judgment, not objective intelligence.",
            decision_reason="Compared pre-answer confidence ratings against observed correctness and BKT mastery.",
            allowed_actions=["detect_false_mastery", "flag_calibration_gap"],
        )


class MemoryRetentionAgent:
    """Agent 4: Evaluates retention R(t), urgency, and delayed-retest evidence."""

    name = "MemoryRetentionAgent"

    def run(self, db: Session, user_id: int) -> AgentResult:
        ret = get_learner_retention_profile(db, user_id)
        high_urgency = [e for e in ret["estimates"] if e["revision_urgency"] == "high"]
        return AgentResult(
            agent_name=self.name,
            inputs_summary={"practiced_concepts": len(ret["estimates"])},
            outputs={"retention": ret, "high_urgency_count": len(high_urgency)},
            confidence=0.55 if ret["estimates"] else 0.20,
            uncertainty_note="Decay lambda is a heuristic prior until longitudinal delayed re-tests are collected.",
            decision_reason="Computed exponential decay R(t) = M0 * exp(-lambda * t) from latest practice/revision timestamps.",
            allowed_actions=["recommend_spaced_revision"],
        )


class CognitiveGraphReasoningAgent:
    """
    Agent 5: Subject-independent graph traversal over concept_prerequisites to find
    root-cause upstream prerequisites, weak prerequisite paths, and critical bottlenecks.
    """

    name = "CognitiveGraphReasoningAgent"

    def run(self, db: Session, user_id: int) -> AgentResult:
        concepts = db.query(Concept).all()
        c_by_id = {c.id: c for c in concepts}
        prereqs = db.query(ConceptPrerequisite).all()
        upstream: dict[int, list[int]] = defaultdict(list)
        downstream: dict[int, list[int]] = defaultdict(list)
        for p in prereqs:
            upstream[p.concept_id].append(p.prerequisite_concept_id)
            downstream[p.prerequisite_concept_id].append(p.concept_id)

        bkt = get_learner_bkt_profile(db, user_id)
        bkt_by_cid = {c["concept_id"]: c for c in bkt["concepts"]}

        # Find root causes for struggling concepts (p_mastery < 0.65 and practiced)
        root_causes = []
        for cid, info in bkt_by_cid.items():
            if info["attempts_count"] > 0 and info["p_mastery"] < 0.65:
                # BFS upstream
                visited = set()
                queue = deque(upstream.get(cid, []))
                weak_ancestors = []
                while queue:
                    anc = queue.popleft()
                    if anc in visited:
                        continue
                    visited.add(anc)
                    anc_info = bkt_by_cid.get(anc)
                    if anc_info and (anc_info["p_mastery"] < 0.65 or anc_info["attempts_count"] == 0):
                        weak_ancestors.append({
                            "concept_id": anc,
                            "concept_name": c_by_id[anc].name if anc in c_by_id else f"Concept {anc}",
                            "p_mastery": anc_info["p_mastery"],
                            "attempts_count": anc_info["attempts_count"],
                        })
                    for nxt in upstream.get(anc, []):
                        queue.append(nxt)
                if weak_ancestors:
                    root_causes.append({
                        "target_concept_id": cid,
                        "target_concept_name": info["name"],
                        "weak_upstream_prerequisites": weak_ancestors,
                        "explanation": (
                            f"Difficulty in {info['name']} may stem from unmastered/unpracticed upstream "
                            f"prerequisite(s): {', '.join(w['concept_name'] for w in weak_ancestors)}."
                        ),
                    })

        # Critical bottlenecks: concepts with most downstream dependents and low mastery
        bottlenecks = []
        for cid, deps in downstream.items():
            info = bkt_by_cid.get(cid)
            if info and info["p_mastery"] < 0.75:
                bottlenecks.append({
                    "concept_id": cid,
                    "concept_name": c_by_id[cid].name if cid in c_by_id else "",
                    "downstream_dependents_count": len(deps),
                    "p_mastery": info["p_mastery"],
                })
        bottlenecks.sort(key=lambda x: (x["downstream_dependents_count"], 1.0 - x["p_mastery"]), reverse=True)

        return AgentResult(
            agent_name=self.name,
            inputs_summary={"concepts": len(concepts), "edges": len(prereqs)},
            outputs={"root_causes": root_causes, "critical_bottlenecks": bottlenecks[:5]},
            confidence=0.80 if prereqs else 0.30,
            uncertainty_note="Graph traversal uses curriculum-authored prerequisite edges.",
            decision_reason="Executed upstream BFS traversal and downstream impact ranking over prerequisite DAG.",
            allowed_actions=["trace_root_cause", "identify_bottleneck"],
        )


class FutureDifficultyPredictionAgent:
    """Agent 6: Forecasts concepts the learner is likely to struggle with next using BKT, prerequisites, and retention."""

    name = "FutureDifficultyPredictionAgent"

    def run(self, db: Session, user_id: int) -> AgentResult:
        bkt = get_learner_bkt_profile(db, user_id)
        bkt_by_cid = {c["concept_id"]: c for c in bkt["concepts"]}
        prereqs = db.query(ConceptPrerequisite).all()
        upstream: dict[int, list[int]] = defaultdict(list)
        for p in prereqs:
            upstream[p.concept_id].append(p.prerequisite_concept_id)

        total_attempts = sum(c["attempts_count"] for c in bkt["concepts"])
        forecasts = []
        for c in bkt["concepts"]:
            cid = c["concept_id"]
            prereq_ids = upstream.get(cid, [])
            prereq_masteries = [bkt_by_cid[pid]["p_mastery"] for pid in prereq_ids if pid in bkt_by_cid]
            min_prereq = min(prereq_masteries) if prereq_masteries else 1.0

            # Predicted struggle risk (0..1)
            risk = round(
                0.55 * (1.0 - c["p_mastery"]) + 0.45 * (1.0 - min_prereq),
                4,
            )
            forecasts.append({
                "concept_id": cid,
                "concept_name": c["name"],
                "predicted_struggle_risk": risk,
                "current_bkt_mastery": c["p_mastery"],
                "min_prerequisite_mastery": round(min_prereq, 4),
                "data_sufficiency": "sufficient" if c["attempts_count"] >= 3 else "low_data",
            })

        forecasts.sort(key=lambda x: x["predicted_struggle_risk"], reverse=True)
        return AgentResult(
            agent_name=self.name,
            inputs_summary={"total_attempts": total_attempts},
            outputs={"forecasts": forecasts[:5], "training_data_sufficiency": "sufficient" if total_attempts >= 10 else "insufficient_for_ml_forecast"},
            confidence=0.65 if total_attempts >= 10 else 0.30,
            uncertainty_note="Forecast combines BKT mastery and prerequisite readiness; not yet validated on multi-week longitudinal outcomes.",
            decision_reason="Ranked upcoming concepts by combined mastery gap and weakest upstream prerequisite.",
            allowed_actions=["forecast_struggle_risk"],
        )
