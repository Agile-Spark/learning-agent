"""Graph orchestrator port — decide / reply (ADR-003 / 灵枢 T4.1).

Adapters must not accept DB Session / Store write handles. Results are DTOs only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.domain.classroom.status import ClassroomPhase
from app.ports.model_gateway import PromptRef, TokenUsage


@dataclass
class ScriptExcerpt:
    node_id: str
    script_id: str
    levels: dict[str, str]
    active_level: str = "L0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "script_id": self.script_id,
            "levels": dict(self.levels),
            "active_level": self.active_level,
        }


@dataclass
class DecideRequest:
    request_id: str
    turn_id: str
    thread_id: str
    goal_id: str
    course_version_id: str
    phase: ClassroomPhase
    current_node_id: str
    graph_state_snapshot: dict[str, Any]
    user_message: str | None
    script_excerpt: ScriptExcerpt
    learner_summary: dict[str, Any] | None = None
    model_policy_ref: str = "teaching_decision_v0_fake"


@dataclass
class DecideResult:
    decision_id: str
    action: str
    script_level: str
    intensity: str
    dial: float
    reason_codes: list[str]
    proposed_transition: str | None
    assessment_needed: bool
    prompt_ref: PromptRef
    usage: TokenUsage | None = None
    raw_model_ref: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "action": self.action,
            "script_level": self.script_level,
            "intensity": self.intensity,
            "dial": self.dial,
            "reason_codes": list(self.reason_codes),
            "proposed_transition": self.proposed_transition,
            "assessment_needed": self.assessment_needed,
            "prompt_ref": self.prompt_ref.to_dict(),
            "usage": self.usage.to_dict() if self.usage is not None else None,
            "raw_model_ref": self.raw_model_ref,
        }


@dataclass
class ReplyRequest:
    request_id: str
    turn_id: str
    thread_id: str
    committed_decision: DecideResult
    graph_state_snapshot: dict[str, Any]
    script_excerpt: ScriptExcerpt
    model_policy_ref: str = "teaching_reply_v0_fake"
    # MVP-5.2 N-01: current turn + truncated prior pairs (assembled by Service).
    user_message: str = ""
    recent_turns_truncated: list[dict[str, Any]] = field(default_factory=list)
    learner_summary: dict[str, Any] | None = None
    recent_turns_assembly_failed: bool = False
    recent_turns_degrade_reason: str | None = None


@dataclass
class ReplyResult:
    assistant_message: str
    content_format: str = "text/plain"
    prompt_ref: PromptRef = field(
        default_factory=lambda: PromptRef(id="teaching_reply_v0_fake", version="0.1.0")
    )
    usage: TokenUsage | None = None
    context_meta: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "assistant_message": self.assistant_message,
            "content_format": self.content_format,
            "prompt_ref": self.prompt_ref.to_dict(),
            "usage": self.usage.to_dict() if self.usage is not None else None,
            "context_meta": dict(self.context_meta) if self.context_meta else None,
        }


class GraphOrchestrator(Protocol):
    def decide(self, request: DecideRequest) -> DecideResult: ...

    def reply(self, request: ReplyRequest) -> ReplyResult: ...
