"""Classroom domain (T4.1 thread / phase / graph state; T4.2 Dial Policy)."""

from app.domain.classroom.dial_policy import (
    POLICY_REF as DIAL_POLICY_REF,
)
from app.domain.classroom.dial_policy import (
    DialSnapshot,
    GateResult,
    ProposedDecision,
    apply_help,
    assert_reply_respects_committed,
    gate_model_decision,
    on_check_result,
    record_attempt_failure,
)
from app.domain.classroom.models import (
    GRAPH_STATE_SCHEMA_VERSION,
    CheckpointRecord,
    ClassroomThread,
    GraphStateV1,
    LearningEvent,
    assert_graph_state_safe,
    copy_checkpoint,
    copy_event,
    copy_thread,
)
from app.domain.classroom.status import (
    ALLOWED_TRANSITIONS,
    ClassroomPhase,
    assert_phase_transition_allowed,
)

__all__ = [
    "ALLOWED_TRANSITIONS",
    "DIAL_POLICY_REF",
    "GRAPH_STATE_SCHEMA_VERSION",
    "CheckpointRecord",
    "ClassroomPhase",
    "ClassroomThread",
    "DialSnapshot",
    "GateResult",
    "GraphStateV1",
    "LearningEvent",
    "ProposedDecision",
    "apply_help",
    "assert_graph_state_safe",
    "assert_phase_transition_allowed",
    "assert_reply_respects_committed",
    "copy_checkpoint",
    "copy_event",
    "copy_thread",
    "gate_model_decision",
    "on_check_result",
    "record_attempt_failure",
]
