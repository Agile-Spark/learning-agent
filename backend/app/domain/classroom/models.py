"""Classroom thread / graph-state / checkpoint aggregates (T4.1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.domain.classroom.status import ClassroomPhase

GRAPH_STATE_SCHEMA_VERSION = 1


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class GraphStateV1:
    """Minimal runnable graph state mirrored into CheckpointStore."""

    thread_id: str
    goal_id: str
    course_version_id: str
    phase: ClassroomPhase
    current_node_id: str
    dial: float = 0.5
    intensity: str = "hint"
    script_level: str = "L0"
    same_level_attempt_count: int = 0
    help_pending_retest: bool = False
    learner_state_version: int | None = None
    run_id: str | None = None
    pending_decision: dict[str, Any] | None = None
    last_error: str | None = None
    schema_version: int = GRAPH_STATE_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "thread_id": self.thread_id,
            "goal_id": self.goal_id,
            "course_version_id": self.course_version_id,
            "phase": self.phase.value
            if isinstance(self.phase, ClassroomPhase)
            else str(self.phase),
            "current_node_id": self.current_node_id,
            "dial": self.dial,
            "intensity": self.intensity,
            "script_level": self.script_level,
            "same_level_attempt_count": self.same_level_attempt_count,
            "help_pending_retest": self.help_pending_retest,
            "learner_state_version": self.learner_state_version,
            "run_id": self.run_id,
            "pending_decision": (
                dict(self.pending_decision) if self.pending_decision is not None else None
            ),
            "last_error": self.last_error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GraphStateV1:
        version = int(data.get("schema_version") or 0)
        if version != GRAPH_STATE_SCHEMA_VERSION:
            raise ValueError(f"unsupported graph state schema_version={version}")
        return cls(
            schema_version=version,
            thread_id=str(data["thread_id"]),
            goal_id=str(data["goal_id"]),
            course_version_id=str(data["course_version_id"]),
            phase=ClassroomPhase(str(data["phase"])),
            current_node_id=str(data["current_node_id"]),
            dial=float(data.get("dial", 0.5)),
            intensity=str(data.get("intensity") or "hint"),
            script_level=str(data.get("script_level") or "L0"),
            same_level_attempt_count=int(data.get("same_level_attempt_count") or 0),
            help_pending_retest=bool(data.get("help_pending_retest") or False),
            learner_state_version=(
                int(data["learner_state_version"])
                if data.get("learner_state_version") is not None
                else None
            ),
            run_id=str(data["run_id"]) if data.get("run_id") is not None else None,
            pending_decision=(
                dict(data["pending_decision"])
                if isinstance(data.get("pending_decision"), dict)
                else None
            ),
            last_error=(
                str(data["last_error"]) if data.get("last_error") is not None else None
            ),
        )


FORBIDDEN_GRAPH_STATE_KEYS: frozenset[str] = frozenset(
    {
        "session",
        "db_session",
        "sqlalchemy_session",
        "mastery",
        "mastery_projection",
        "full_profile",
        "profile",
        "access_token",
        "cookie",
        "api_key",
        "provider_raw",
        "chain_of_thought",
        "thinking",
        "goal_status",
        "points",
    }
)


def assert_graph_state_safe(payload: dict[str, Any]) -> None:
    """Reject forbidden checkpoint payload keys (ADR-003 / T4.1 §5.2)."""
    bad = FORBIDDEN_GRAPH_STATE_KEYS.intersection(payload.keys())
    if bad:
        raise ValueError(f"forbidden graph state keys: {sorted(bad)}")


@dataclass
class LearningEvent:
    """Minimal learning_event row (process-local)."""

    id: str
    thread_id: str
    event_type: str
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)
    seq: int | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "thread_id": self.thread_id,
            "event_type": self.event_type,
            "payload": dict(self.payload),
            "created_at": self.created_at,
        }
        if self.seq is not None:
            out["seq"] = self.seq
        return out


@dataclass
class ClassroomThread:
    """Formal classroom_thread (one per active goal in T4.1 MVP)."""

    id: str
    goal_id: str
    owner_user_id: str
    course_version_id: str
    phase: ClassroomPhase
    current_node_id: str
    checkpoint_ref: str | None = None
    intensity: str = "hint"
    dial: float = 0.5
    script_level: str = "L0"
    same_level_attempt_count: int = 0
    help_pending_retest: bool = False
    schema_version: int = GRAPH_STATE_SCHEMA_VERSION
    event_ids: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "goal_id": self.goal_id,
            "owner_user_id": self.owner_user_id,
            "course_version_id": self.course_version_id,
            "phase": self.phase.value
            if isinstance(self.phase, ClassroomPhase)
            else str(self.phase),
            "current_node_id": self.current_node_id,
            "checkpoint_ref": self.checkpoint_ref,
            "intensity": self.intensity,
            "dial": self.dial,
            "script_level": self.script_level,
            "same_level_attempt_count": self.same_level_attempt_count,
            "help_pending_retest": self.help_pending_retest,
            "schema_version": self.schema_version,
            "event_ids": list(self.event_ids),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass
class CheckpointRecord:
    """CheckpointStore value."""

    checkpoint_id: str
    thread_id: str
    schema_version: int
    graph_state: dict[str, Any]
    updated_at: datetime = field(default_factory=utc_now)
    parent_checkpoint_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "checkpoint_id": self.checkpoint_id,
            "thread_id": self.thread_id,
            "schema_version": self.schema_version,
            "graph_state": dict(self.graph_state),
            "updated_at": self.updated_at,
            "parent_checkpoint_id": self.parent_checkpoint_id,
        }


def copy_thread(thread: ClassroomThread) -> ClassroomThread:
    return ClassroomThread(
        id=thread.id,
        goal_id=thread.goal_id,
        owner_user_id=thread.owner_user_id,
        course_version_id=thread.course_version_id,
        phase=thread.phase,
        current_node_id=thread.current_node_id,
        checkpoint_ref=thread.checkpoint_ref,
        intensity=thread.intensity,
        dial=thread.dial,
        script_level=thread.script_level,
        same_level_attempt_count=thread.same_level_attempt_count,
        help_pending_retest=thread.help_pending_retest,
        schema_version=thread.schema_version,
        event_ids=list(thread.event_ids),
        created_at=thread.created_at,
        updated_at=thread.updated_at,
    )


def copy_event(event: LearningEvent) -> LearningEvent:
    return LearningEvent(
        id=event.id,
        thread_id=event.thread_id,
        event_type=event.event_type,
        payload=dict(event.payload),
        created_at=event.created_at,
        seq=event.seq,
    )


def copy_checkpoint(record: CheckpointRecord) -> CheckpointRecord:
    return CheckpointRecord(
        checkpoint_id=record.checkpoint_id,
        thread_id=record.thread_id,
        schema_version=record.schema_version,
        graph_state=dict(record.graph_state),
        updated_at=record.updated_at,
        parent_checkpoint_id=record.parent_checkpoint_id,
    )
