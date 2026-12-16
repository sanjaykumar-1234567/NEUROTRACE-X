from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentResult:
    agent_name: str
    inputs_summary: dict[str, Any]
    outputs: dict[str, Any]
    confidence: float
    uncertainty_note: str
    decision_reason: str
    allowed_actions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "inputs_summary": self.inputs_summary,
            "outputs": self.outputs,
            "confidence": round(float(self.confidence), 4),
            "uncertainty_note": self.uncertainty_note,
            "decision_reason": self.decision_reason,
            "allowed_actions": self.allowed_actions,
        }
