"""Classroom thread phase whitelist (architecture 01 / 灵枢 T4.1 Q4)."""

from __future__ import annotations

from enum import StrEnum

from app.core.errors import AppError


class ClassroomPhase(StrEnum):
    """Authoritative classroom phases — OpenAPI / ThreadStore aligned."""

    TEACHING = "TEACHING"
    CHECKING = "CHECKING"
    REMEDIATING = "REMEDIATING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    # Documented main-graph stages (not produced by T4.1 MVP path).
    INTAKE = "INTAKE"


# Application-owned transition whitelist (T4.1 §4.3).
ALLOWED_TRANSITIONS: dict[ClassroomPhase, frozenset[ClassroomPhase]] = {
    ClassroomPhase.TEACHING: frozenset(
        {
            ClassroomPhase.CHECKING,
            ClassroomPhase.REMEDIATING,
            ClassroomPhase.PAUSED,
        }
    ),
    ClassroomPhase.CHECKING: frozenset(
        {
            ClassroomPhase.TEACHING,
            ClassroomPhase.REMEDIATING,
            ClassroomPhase.PAUSED,
        }
    ),
    ClassroomPhase.REMEDIATING: frozenset(
        {
            ClassroomPhase.TEACHING,
            ClassroomPhase.CHECKING,
            ClassroomPhase.PAUSED,
        }
    ),
    ClassroomPhase.PAUSED: frozenset(
        {
            ClassroomPhase.TEACHING,
            ClassroomPhase.CHECKING,
            ClassroomPhase.REMEDIATING,
        }
    ),
    ClassroomPhase.COMPLETED: frozenset(),
    ClassroomPhase.INTAKE: frozenset({ClassroomPhase.TEACHING}),
}


def assert_phase_transition_allowed(
    current: ClassroomPhase,
    proposed: ClassroomPhase,
) -> None:
    """Raise ``STATE_TRANSITION_DENIED`` when the edge is not allowed."""
    allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
    if proposed not in allowed:
        raise AppError(
            code="STATE_TRANSITION_DENIED",
            message=(
                f"Phase transition {current.value} → {proposed.value} is not allowed"
            ),
            status_code=422,
            details={
                "from": current.value,
                "to": proposed.value,
                "allowed": sorted(p.value for p in allowed),
            },
        )
