import json
import uuid
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..models import AgentExecutionLog, DigitalTwinSnapshot, User
from .autonomous_agents import InterventionStrategyAgent, OutcomeEvaluationAgent
from .cognitive_agents import (
    CognitiveGraphReasoningAgent,
    FutureDifficultyPredictionAgent,
    KnowledgeStateAgent,
    MemoryRetentionAgent,
    MetacognitiveAgent,
    MisconceptionDiagnosisAgent,
)


class CognitiveIntelligenceOrchestrator:
    """
    Central orchestrator coordinating all specialized agents, resolving conflicting signals,
    logging execution trace, selecting autonomous interventions, and updating the Digital Twin.
    """

    def run_cycle(self, db: Session, user: User, persist: bool = True) -> dict:
        run_id = f"orch_{uuid.uuid4().hex[:12]}"

        # 1. Execute specialized diagnostic & predictive agents
        r_knowledge = KnowledgeStateAgent().run(db, user.id)
        r_misconception = MisconceptionDiagnosisAgent().run(db, user.id, persist=persist)
        r_metacog = MetacognitiveAgent().run(db, user.id)
        r_memory = MemoryRetentionAgent().run(db, user.id)
        r_graph = CognitiveGraphReasoningAgent().run(db, user.id)
        r_forecast = FutureDifficultyPredictionAgent().run(db, user.id)

        # 2. Autonomous intervention selection (contextual bandit)
        r_intervention = InterventionStrategyAgent().run(
            db=db,
            user_id=user.id,
            knowledge_out=r_knowledge.outputs,
            misconception_out=r_misconception.outputs,
            metacog_out=r_metacog.outputs,
            memory_out=r_memory.outputs,
            graph_out=r_graph.outputs,
            persist=persist,
        )

        # 3. Conflict resolution summary
        conflicts = []
        if r_metacog.outputs.get("false_mastery_concepts"):
            conflicts.append(
                "Signal conflict: learner confidence is high while BKT mastery is low (false mastery) -> prioritized explanation/diagnostic check."
            )
        if r_graph.outputs.get("root_causes"):
            conflicts.append(
                "Upstream dependency signal: downstream struggle traced to unmastered prerequisite -> prioritized prerequisite reinforcement."
            )

        agent_results = [
            r_knowledge,
            r_misconception,
            r_metacog,
            r_memory,
            r_graph,
            r_forecast,
            r_intervention,
        ]

        if persist:
            for res in agent_results:
                db.add(
                    AgentExecutionLog(
                        user_id=user.id,
                        orchestrator_run_id=run_id,
                        agent_name=res.agent_name,
                        inputs_summary_json=json.dumps(res.inputs_summary, default=str),
                        outputs_summary_json=json.dumps(
                            {k: v for k, v in res.outputs.items() if k != "concepts"}, default=str
                        ),
                        confidence=res.confidence,
                        uncertainty_note=res.uncertainty_note,
                        decision_reason=res.decision_reason,
                    )
                )

        # 4. Evolve Cognitive Digital Twin v2
        outcome_summary = OutcomeEvaluationAgent().summarize_cohort_outcomes(db)
        cognitive_twin = {
            "orchestrator_run_id": run_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "user": {"id": user.id, "full_name": user.full_name, "role": user.role},
            "knowledge_state": r_knowledge.outputs,
            "misconception_diagnoses": r_misconception.outputs["diagnoses"],
            "metacognition": r_metacog.outputs,
            "memory_and_retention": r_memory.outputs["retention"],
            "graph_reasoning": r_graph.outputs,
            "future_difficulty_forecast": r_forecast.outputs,
            "recommended_intervention": r_intervention.outputs,
            "conflict_resolutions": conflicts,
            "outcome_evaluation_summary": outcome_summary,
            "agent_trace": [a.to_dict() for a in agent_results],
        }

        if persist:
            db.add(DigitalTwinSnapshot(user_id=user.id, snapshot_json=json.dumps(cognitive_twin, default=str)))
            db.commit()

        return cognitive_twin
