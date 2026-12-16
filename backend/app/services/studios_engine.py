import json
import math
from collections import defaultdict
from sqlalchemy.orm import Session

from ..models import (
    CognitiveEvidence,
    Concept,
    ConceptMapRecord,
    ConceptPrerequisite,
    DebuggingAttempt,
    ExperimentRecord,
    ProjectSubmission,
    ScenarioDecision,
    TeachBackSession,
)
from .cognitive_integration import add_evidence_idempotent, run_automatic_cognitive_update

# --- Studio 1: Discovery & Experimentation Templates ---

EXPERIMENT_TEMPLATES = [
    {
        "slug": "physics_ohms_law",
        "title": "Ohm's Law & DC Circuit Explorer",
        "subject": "Physics",
        "concept_slug": "ohms-law-circuits",
        "description": "Manipulate source voltage (V) and load resistance (R) to observe current I = V/R and power P = V²/R.",
        "parameters": [
            {"key": "voltage", "label": "Voltage (V)", "min": 1, "max": 24, "default": 12, "unit": "V"},
            {"key": "resistance", "label": "Resistance (Ω)", "min": 2, "max": 50, "default": 6, "unit": "Ω"},
        ],
        "prediction_label": "Predicted Current I (Amps)",
    },
    {
        "slug": "math_quadratic",
        "title": "Quadratic Transformation Lab",
        "subject": "Mathematics",
        "concept_slug": "quadratic-transformations",
        "description": "Adjust a, h, and k in f(x) = a(x - h)² + k to observe vertex shift, orientation, and curvature.",
        "parameters": [
            {"key": "a", "label": "Scale (a)", "min": -3, "max": 3, "default": 1, "unit": ""},
            {"key": "h", "label": "Horizontal Shift (h)", "min": -5, "max": 5, "default": 2, "unit": ""},
            {"key": "k", "label": "Vertical Shift (k)", "min": -5, "max": 5, "default": 1, "unit": ""},
        ],
        "prediction_label": "Predicted Vertex y-value f(h)",
    },
    {
        "slug": "cs_sorting_complexity",
        "title": "Algorithm Scaling & Complexity Lab",
        "subject": "Computer Science",
        "concept_slug": "searching-and-sorting",
        "description": "Compare Merge Sort O(n log n) vs Insertion Sort O(n²) operation counts across input sizes.",
        "parameters": [
            {"key": "n", "label": "Array Size (n)", "min": 10, "max": 200, "default": 64, "unit": "items"},
            {"key": "sorted_pct", "label": "Initial Order (0=reversed, 100=sorted)", "min": 0, "max": 100, "default": 0, "unit": "%"},
        ],
        "prediction_label": "Predicted Merge Sort Comparisons (~n*log2(n))",
    },
]


def run_experiment_simulation(template_slug: str, params: dict) -> dict:
    if template_slug == "physics_ohms_law":
        v = float(params.get("voltage", 12))
        r = max(0.5, float(params.get("resistance", 6)))
        current = round(v / r, 3)
        power = round((v ** 2) / r, 3)
        series = [{"x": rv, "y": round(v / rv, 3)} for rv in range(2, 52, 4)]
        return {
            "primary_value": current,
            "primary_unit": "A",
            "metrics": {"current_amps": current, "power_watts": power, "voltage": v, "resistance": r},
            "series": series,
            "x_label": "Resistance (Ω)",
            "y_label": "Current (A)",
        }
    if template_slug == "math_quadratic":
        a = float(params.get("a", 1))
        if a == 0:
            a = 0.5
        h = float(params.get("h", 2))
        k = float(params.get("k", 1))
        series = [{"x": x, "y": round(a * ((x - h) ** 2) + k, 2)} for x in range(-6, 7)]
        return {
            "primary_value": k,
            "primary_unit": "",
            "metrics": {"vertex_x": h, "vertex_y": k, "opens": "upward" if a > 0 else "downward"},
            "series": series,
            "x_label": "x",
            "y_label": "f(x)",
        }
    # cs_sorting_complexity
    n = max(2, int(params.get("n", 64)))
    sorted_pct = max(0, min(100, int(params.get("sorted_pct", 0))))
    merge_ops = round(n * math.log2(n))
    worst_ins = (n * (n - 1)) // 2
    ins_ops = round(worst_ins * (1.0 - 0.85 * (sorted_pct / 100.0)))
    series = [
        {"x": sz, "y": round(sz * math.log2(sz)), "y2": round(((sz * (sz - 1)) // 2) * (1.0 - 0.85 * (sorted_pct / 100.0)))}
        for sz in range(10, min(210, n + 30), 20)
    ]
    return {
        "primary_value": merge_ops,
        "primary_unit": "ops",
        "metrics": {"merge_sort_ops": merge_ops, "insertion_sort_ops": ins_ops, "speedup_ratio": round(ins_ops / max(1, merge_ops), 2)},
        "series": series,
        "x_label": "Input Size (n)",
        "y_label": "Operations",
    }


def record_experiment(
    db: Session,
    user_id: int,
    concept_id: int,
    template_slug: str,
    hypothesis: str,
    parameters: dict,
    predicted_value: float,
    explanation_text: str,
    conclusion: str,
) -> dict:
    sim = run_experiment_simulation(template_slug, parameters)
    observed = sim["primary_value"]
    denom = max(1.0, abs(observed))
    pred_acc = round(max(0.0, 1.0 - abs(predicted_value - observed) / denom), 4)

    prior_iters = (
        db.query(ExperimentRecord)
        .filter(ExperimentRecord.user_id == user_id, ExperimentRecord.template_slug == template_slug)
        .count()
    )
    rec = ExperimentRecord(
        user_id=user_id,
        concept_id=concept_id,
        template_slug=template_slug,
        hypothesis=hypothesis,
        parameters_json=json.dumps(parameters),
        predicted_outcome_json=json.dumps({"predicted_value": predicted_value}),
        observed_outcome_json=json.dumps(sim),
        prediction_accuracy=pred_acc,
        explanation_text=explanation_text,
        iteration_count=prior_iters + 1,
        conclusion=conclusion,
    )
    db.add(rec)
    _, created_ev = add_evidence_idempotent(
        db=db,
        user_id=user_id,
        concept_id=concept_id,
        evidence_type="experiment",
        written_answer=f"Predicted {predicted_value}, Observed {observed}",
        explanation_text=f"{hypothesis} | {explanation_text}",
        is_correct=(pred_acc >= 0.75),
        source_provenance="neurotrace_x_studio1",
    )
    cog_update = (
        run_automatic_cognitive_update(
            db=db,
            user_id=user_id,
            trigger_activity="studio1_experiment",
            studio_key="discovery",
            concept_id=concept_id,
            persist_recommendation=True,
        )
        if created_ev
        else None
    )
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "observed": sim,
        "prediction_accuracy": pred_acc,
        "iteration_count": rec.iteration_count,
        "cognitive_update": cog_update,
    }


# --- Studio 2: Reasoning & Teach-Back Rubrics ---

CONCEPT_RUBRICS: dict[str, list[dict]] = {
    "ohms-law-circuits": [
        {"element": "proportional_voltage", "keywords": ["voltage", "proportional", "increase"], "prompt": "How does changing voltage affect current when resistance stays constant?"},
        {"element": "inverse_resistance", "keywords": ["resistance", "inverse", "decrease", "divide"], "prompt": "What happens to current if resistance doubles while voltage is fixed?"},
        {"element": "equation_v_ir", "keywords": ["v = i", "v=ir", "i = v/r", "i=v/r", "ohm"], "prompt": "Can you state the mathematical relationship linking V, I, and R?"},
    ],
    "recursion": [
        {"element": "base_case", "keywords": ["base case", "terminat", "stop"], "prompt": "What prevents a recursive function from running forever?"},
        {"element": "subproblem", "keywords": ["smaller", "subproblem", "itself", "self"], "prompt": "How does each recursive call move toward the solution?"},
        {"element": "call_stack", "keywords": ["stack", "frame", "memory", "overflow"], "prompt": "Where are active recursive calls stored in memory?"},
    ],
    "binary_search_default": [
        {"element": "invariant", "keywords": ["invariant", "condition", "always", "guarantee"], "prompt": "What core invariant or precondition must hold?"},
        {"element": "complexity", "keywords": ["complexity", "time", "space", "o(", "rate"], "prompt": "What is the time or space complexity tradeoff?"},
        {"element": "edge_case", "keywords": ["edge", "empty", "boundary", "base"], "prompt": "Name one edge case that must be handled carefully."},
    ],
}


def evaluate_teach_back(
    db: Session,
    user_id: int,
    concept_id: int,
    learner_explanation: str,
    learner_followup_response: str | None = None,
) -> dict:
    concept = db.query(Concept).filter(Concept.id == concept_id).first()
    if not concept:
        raise ValueError("Concept not found")

    rubric = CONCEPT_RUBRICS.get(concept.slug, CONCEPT_RUBRICS["binary_search_default"])
    combined = f"{learner_explanation} {learner_followup_response or ''}".lower()

    covered = []
    missing = []
    for item in rubric:
        if any(kw in combined for kw in item["keywords"]):
            covered.append(item["element"])
        else:
            missing.append(item)

    coverage = round(len(covered) / len(rubric), 4)
    completeness = round(min(1.0, coverage * (1.0 if learner_followup_response else 0.9)), 4)

    # Grounded semantic contradiction & logical consistency check (deterministic fallback, no external LLM dependency)
    contradictions = []
    if "proportional" in combined and "inverse" in combined and "voltage" in combined and "resistance" in combined:
        pass  # valid distinction
    if "i = v * r" in combined or "i=v*r" in combined or "v = r / i" in combined:
        contradictions.append("Contradicts Ohm's Law: current I = V / R (inversely proportional to R).")
    if "no base case" in combined and "terminates" in combined:
        contradictions.append("Contradiction: recursion without a base case cannot terminate.")
    if "shifts left" in combined and "(x - h)" in combined and "positive h" in combined:
        contradictions.append("Contradicts vertex form: (x - h)^2 shifts right for positive h.")

    factual = coverage
    if contradictions:
        factual = max(0.1, round(factual - 0.35 * len(contradictions), 4))

    ai_question = (
        f"Wait — I noticed a potential contradiction: {contradictions[0]} Can you resolve that?"
        if contradictions
        else (
            missing[0]["prompt"]
            if missing
            else f"Great coverage! Now give one concrete counterexample or edge case where {concept.name} behaves unexpectedly."
        )
    )

    rec = TeachBackSession(
        user_id=user_id,
        concept_id=concept_id,
        learner_explanation=learner_explanation,
        ai_followup_question=ai_question,
        learner_followup_response=learner_followup_response,
        concept_coverage_score=coverage,
        completeness_score=completeness,
        factual_correctness_score=factual,
        covered_elements_json=json.dumps(covered),
        missing_elements_json=json.dumps([m["element"] for m in missing]),
    )
    db.add(rec)
    _, created_ev = add_evidence_idempotent(
        db=db,
        user_id=user_id,
        concept_id=concept_id,
        evidence_type="teach_back",
        written_answer=learner_explanation[:200],
        explanation_text=combined[:1000],
        is_correct=(coverage >= 0.66 and not contradictions),
        source_provenance="neurotrace_x_studio2",
    )
    cog_update = (
        run_automatic_cognitive_update(
            db=db,
            user_id=user_id,
            trigger_activity="studio2_teach_back",
            studio_key="teach-back",
            concept_id=concept_id,
        )
        if created_ev
        else None
    )
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "concept_name": concept.name,
        "ai_followup_question": ai_question,
        "concept_coverage_score": coverage,
        "completeness_score": completeness,
        "factual_correctness_score": factual,
        "covered_elements": covered,
        "missing_elements": [m["element"] for m in missing],
        "contradictions": contradictions,
        "evaluation_mode": "deterministic_rubric_semantic_fallback",
        "cognitive_update": cog_update,
    }


# --- Studio 3: Knowledge Construction Studio (Concept Map Evaluation) ---

def evaluate_and_save_concept_map(
    db: Session,
    user_id: int,
    title: str,
    subject_slug: str,
    nodes: list[dict],
    edges: list[dict],
    is_reference_map: bool = False,
) -> dict:
    concepts = db.query(Concept).all()
    c_by_name = {c.name.lower(): c for c in concepts}
    c_by_id = {c.id: c for c in concepts}

    # Reference edges from ConceptPrerequisite
    ref_edges = {
        (c_by_id[p.prerequisite_concept_id].name, c_by_id[p.concept_id].name)
        for p in db.query(ConceptPrerequisite).all()
        if p.prerequisite_concept_id in c_by_id and p.concept_id in c_by_id
    }

    node_labels = {n["label"] for n in nodes}
    learner_edges = {(e["from"], e["to"]) for e in edges}

    # Detect cycles via DFS
    adj: dict[str, list[str]] = defaultdict(list)
    for src, dst in learner_edges:
        adj[src].append(dst)
    visiting, visited = set(), set()
    circular = []

    def dfs(u: str):
        visiting.add(u)
        for v in adj.get(u, []):
            if v in visiting:
                circular.append({"from": u, "to": v})
            elif v not in visited:
                dfs(v)
        visiting.remove(u)
        visited.add(u)

    for nl in node_labels:
        if nl not in visited:
            dfs(nl)

    relevant_ref = {(s, t) for (s, t) in ref_edges if s in node_labels and t in node_labels}
    missing = [{"from": s, "to": t, "reason": f"Missing prerequisite link {s} -> {t}."} for (s, t) in relevant_ref - learner_edges]
    incorrect = []
    for s, t in learner_edges:
        if (t, s) in relevant_ref:
            incorrect.append({"from": s, "to": t, "reason": f"Reversed dependency: {t} is a prerequisite of {s}."})

    rel_correctness = (
        round(len(relevant_ref & learner_edges) / max(1, len(learner_edges)), 4)
        if learner_edges
        else 0.0
    )
    coverage = round(len(relevant_ref & learner_edges) / max(1, len(relevant_ref)), 4) if relevant_ref else 1.0

    rec = ConceptMapRecord(
        user_id=user_id,
        title=title,
        subject_slug=subject_slug,
        is_reference_map=is_reference_map,
        nodes_json=json.dumps(nodes),
        edges_json=json.dumps(edges),
        coverage_score=coverage,
        relationship_correctness_score=rel_correctness,
        missing_links_json=json.dumps(missing),
        incorrect_links_json=json.dumps(incorrect),
        circular_links_json=json.dumps(circular),
    )
    db.add(rec)
    # Log cognitive evidence for the first matched concept
    matched_c = next((c_by_name[nl.lower()] for nl in node_labels if nl.lower() in c_by_name), concepts[0] if concepts else None)
    if matched_c and not is_reference_map:
        _, created_ev = add_evidence_idempotent(
            db=db,
            user_id=user_id,
            concept_id=matched_c.id,
            evidence_type="concept_map",
            written_answer=title,
            explanation_text=f"Map '{title}': coverage={coverage}, correctness={rel_correctness}",
            is_correct=(rel_correctness >= 0.6 and len(circular) == 0),
            source_provenance="neurotrace_x_studio3",
        )
        if created_ev:
            run_automatic_cognitive_update(
                db=db,
                user_id=user_id,
                trigger_activity="studio3_concept_map",
                studio_key="knowledge-map",
                concept_id=matched_c.id,
            )
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "title": rec.title,
        "subject_slug": rec.subject_slug,
        "is_reference_map": rec.is_reference_map,
        "nodes": nodes,
        "edges": edges,
        "coverage_score": coverage,
        "relationship_correctness_score": rel_correctness,
        "missing_links": missing,
        "incorrect_links": incorrect,
        "circular_links": circular,
        "created_at": rec.created_at,
    }


# --- Studio 4: Debugging & Error Investigation Cases ---

DEBUGGING_CASES = [
    {
        "slug": "debug_binary_search",
        "title": "Faulty Binary Search Loop",
        "subject": "Computer Science",
        "concept_slug": "searching-and-sorting",
        "difficulty": "medium",
        "faulty_artifact": "while low < high:\n    mid = (low + high) // 2\n    if arr[mid] == target: return mid\n    elif arr[mid] < target: low = mid\n    else: high = mid - 1",
        "error_category": "infinite_loop_boundary",
        "expected_keywords": ["low = mid + 1", "low < high", "infinite", "mid + 1"],
        "hints": [
            "Trace what happens when low=0, high=1, and arr[0] < target.",
            "When mid == low and low = mid, the search range never shrinks!",
        ],
        "reference_fix": "Use `low = mid + 1` (and `low <= high`) so the interval strictly shrinks on every iteration.",
    },
    {
        "slug": "debug_ohms_law",
        "title": "Faulty Circuit Current Calculation",
        "subject": "Physics",
        "concept_slug": "ohms-law-circuits",
        "difficulty": "easy",
        "faulty_artifact": "Given V = 12V and R = 4Ω:\nCurrent I = V * R = 12 * 4 = 48 A",
        "error_category": "inverse_relationship_error",
        "expected_keywords": ["divide", "v / r", "v/r", "12 / 4", "3 a", "3a"],
        "hints": [
            "Check Ohm's Law: V = I * R.",
            "Solving for I requires dividing V by R, not multiplying.",
        ],
        "reference_fix": "I = V / R = 12V / 4Ω = 3 A.",
    },
    {
        "slug": "debug_quadratic_shift",
        "title": "Faulty Parabola Vertex Shift",
        "subject": "Mathematics",
        "concept_slug": "quadratic-transformations",
        "difficulty": "medium",
        "faulty_artifact": "For f(x) = (x - 3)² + 5:\nStudent wrote vertex is (-3, 5) because of -3.",
        "error_category": "sign_reversal",
        "expected_keywords": ["+3", "(3, 5)", "right", "x - h", "h = 3"],
        "hints": [
            "Compare with vertex form a(x - h)² + k.",
            "Set x - 3 = 0 to find the x-coordinate of the minimum.",
        ],
        "reference_fix": "In a(x - h)² + k, h = +3, so the vertex is (3, 5) (shifted 3 units right).",
    },
]


def submit_debugging_attempt(
    db: Session,
    user_id: int,
    case_slug: str,
    identified_error: str,
    repair_explanation: str,
    repaired_solution: str,
    hints_used: int,
) -> dict:
    case = next((c for c in DEBUGGING_CASES if c["slug"] == case_slug), None)
    if not case:
        raise ValueError("Debugging case not found")
    concept = db.query(Concept).filter(Concept.slug == case["concept_slug"]).first()
    cid = concept.id if concept else 1

    combined = f"{identified_error} {repair_explanation} {repaired_solution}".lower()
    is_correct = any(kw in combined for kw in case["expected_keywords"])

    rec = DebuggingAttempt(
        user_id=user_id,
        concept_id=cid,
        case_slug=case_slug,
        identified_error=identified_error,
        error_category=case["error_category"],
        repair_explanation=repair_explanation,
        repaired_solution=repaired_solution,
        is_correct_repair=is_correct,
        hints_used=hints_used,
    )
    db.add(rec)
    _, created_ev = add_evidence_idempotent(
        db=db,
        user_id=user_id,
        concept_id=cid,
        evidence_type="debugging",
        written_answer=repaired_solution,
        explanation_text=repair_explanation,
        is_correct=is_correct,
        source_provenance="neurotrace_x_studio4",
    )
    cog_update = (
        run_automatic_cognitive_update(
            db=db,
            user_id=user_id,
            trigger_activity="studio4_debugging",
            studio_key="debugging",
            concept_id=cid,
        )
        if created_ev
        else None
    )
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "is_correct_repair": is_correct,
        "reference_fix": case["reference_fix"],
        "cognitive_update": cog_update,
    }


# --- Studio 5: Project & Mission Templates ---

PROJECT_MISSIONS = [
    {
        "slug": "energy-efficient-building",
        "title": "Design an Energy-Efficient Building",
        "subjects": ["Physics", "Mathematics"],
        "concept_slug": "ohms-law-circuits",
        "problem_statement": "Reduce peak electrical & thermal load in a 2-story campus lab by modeling circuit power losses P = V²/R and insulation trade-offs.",
        "milestones": ["Define load budget", "Model resistive losses", "Compare 2 insulation/voltage options", "Submit final recommendation"],
        "rubric": "Evaluates quantitative load calculations, physical reasoning, and explicit tradeoff justification.",
    },
    {
        "slug": "water-quality-investigation",
        "title": "Investigate a Water-Quality Anomaly",
        "subjects": ["Mathematics", "Computer Science"],
        "concept_slug": "probability-distributions",
        "problem_statement": "Analyze sensor readings from 3 river stations to separate measurement noise from genuine contamination spikes.",
        "milestones": ["Inspect baseline distribution", "Design anomaly filter", "Validate false-positive rate", "Write policy brief"],
        "rubric": "Evaluates statistical reasoning, edge-case handling, and evidence-backed conclusions.",
    },
    {
        "slug": "predictive-route-optimizer",
        "title": "Build a Predictive Campus Shuttle Optimizer",
        "subjects": ["Computer Science", "Mathematics"],
        "concept_slug": "trees-and-graphs",
        "problem_statement": "Model campus stops as a weighted graph and compare BFS/shortest-path routing under peak congestion.",
        "milestones": ["Construct stop graph", "Analyze traversal complexity", "Test peak-hour bottleneck", "Submit architecture"],
        "rubric": "Evaluates graph representation, asymptotic complexity reasoning, and bottleneck mitigation.",
    },
]


# --- Studio 6: Branching Decision Scenarios ---

DECISION_SCENARIOS = [
    {
        "slug": "server-scaling-tradeoff",
        "title": "API Latency Spike Under Exam Load",
        "concept_slug": "memoization",
        "context": "Your platform's recursive mastery endpoint latency jumped from 80ms to 4.2s as 500 students logged in simultaneously.",
        "options": [
            {
                "id": "A",
                "label": "Add pure-function memoization/caching for repeated subproblem calls",
                "consequence": "Reduces redundant O(2^n) recomputation to O(n), cutting CPU load by ~78% while preserving exact outputs.",
                "tradeoff": "Requires cache invalidation when new attempts arrive.",
            },
            {
                "id": "B",
                "label": "Double server RAM without changing the algorithm",
                "consequence": "Temporarily delays OOM but exponential CPU time remains 4.2s+ under concurrency.",
                "tradeoff": "High cost, does not fix algorithmic bottleneck.",
            },
            {
                "id": "C",
                "label": "Disable mastery updates during peak hours",
                "consequence": "Fast responses, but learner Digital Twins become stale.",
                "tradeoff": "Degrades adaptive intelligence accuracy.",
            },
        ],
    },
    {
        "slug": "grid-energy-management",
        "title": "Microgrid Voltage & Load Balancing",
        "concept_slug": "ohms-law-circuits",
        "context": "A solar microgrid experiences voltage sag when heavy lab equipment connects in parallel.",
        "options": [
            {
                "id": "A",
                "label": "Stagger high-draw loads and increase feeder cable cross-section (lower line R)",
                "consequence": "Lower line resistance reduces I*R voltage drop and I²R thermal loss.",
                "tradeoff": "Requires scheduling coordination and upfront cable upgrade.",
            },
            {
                "id": "B",
                "label": "Add more parallel loads on the same thin feeder",
                "consequence": "Total parallel resistance drops, total current rises, worsening I*R voltage sag.",
                "tradeoff": "Risk of breaker trip and equipment brownout.",
            },
        ],
    },
]


def submit_scenario_decision(
    db: Session,
    user_id: int,
    scenario_slug: str,
    chosen_option: str,
    justification_text: str,
) -> dict:
    sc = next((s for s in DECISION_SCENARIOS if s["slug"] == scenario_slug), None)
    if not sc:
        raise ValueError("Scenario not found")
    opt = next((o for o in sc["options"] if o["id"] == chosen_option), sc["options"][0])
    concept = db.query(Concept).filter(Concept.slug == sc["concept_slug"]).first()
    cid = concept.id if concept else None

    # Evaluate reasoning quality based on causal/tradeoff indicators (not just option choice)
    text_l = justification_text.lower()
    reasoning_markers = ["because", "tradeoff", "trade-off", "complex", "resist", "cache", "drop", "cost", "latency", "current"]
    hits = sum(1 for m in reasoning_markers if m in text_l)
    quality = round(min(1.0, 0.35 + 0.15 * hits), 4)

    rec = ScenarioDecision(
        user_id=user_id,
        scenario_slug=scenario_slug,
        concept_id=cid,
        path_taken_json=json.dumps([chosen_option]),
        chosen_option=chosen_option,
        justification_text=justification_text,
        reasoning_quality_score=quality,
        outcome_summary=f"{opt['consequence']} Tradeoff: {opt['tradeoff']}",
    )
    db.add(rec)
    cog_update = None
    if cid:
        _, created_ev = add_evidence_idempotent(
            db=db,
            user_id=user_id,
            concept_id=cid,
            evidence_type="scenario",
            written_answer=chosen_option,
            explanation_text=justification_text,
            is_correct=(quality >= 0.6),
            source_provenance="neurotrace_x_studio6",
        )
        if created_ev:
            cog_update = run_automatic_cognitive_update(
                db=db,
                user_id=user_id,
                trigger_activity="studio6_scenario",
                studio_key="scenarios",
                concept_id=cid,
            )
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "chosen_option": chosen_option,
        "outcome_summary": rec.outcome_summary,
        "reasoning_quality_score": quality,
        "counterfactuals": [o for o in sc["options"] if o["id"] != chosen_option],
        "cognitive_update": cog_update,
    }
