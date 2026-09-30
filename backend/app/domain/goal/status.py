"""Learning goal state machine (architecture 02 §5.3)."""

from __future__ import annotations

from enum import StrEnum

from app.core.errors import AppError


class GoalStatus(StrEnum):
    """Canonical goal statuses — keep in sync with API ``GoalStatus``."""

    draft = "draft"
    clarifying = "clarifying"
    diagnosing = "diagnosing"
    generating = "generating"
    generation_failed = "generation_failed"
    plan_ready = "plan_ready"
    awaiting_confirmation = "awaiting_confirmation"
    active = "active"
    paused = "paused"
    completed = "completed"
    archived = "archived"


class GoalPhase(StrEnum):
    pending_confirmation = "pending_confirmation"
    confirmed = "confirmed"
    studying = "studying"
    completed = "completed"
    archived = "archived"
    deleted = "deleted"


def phase_from_legacy_status(status: GoalStatus, current: GoalPhase) -> GoalPhase:
    if current == GoalPhase.deleted:
        return current
    if status == GoalStatus.archived:
        return GoalPhase.archived
    if status == GoalStatus.completed:
        return GoalPhase.completed
    if status == GoalStatus.paused:
        return GoalPhase.studying
    if status == GoalStatus.active:
        return GoalPhase.studying if current == GoalPhase.studying else GoalPhase.confirmed
    return GoalPhase.pending_confirmation


# Directed edges from 02 §5.3 (no self-loops; callers may no-op same status).
ALLOWED_TRANSITIONS: frozenset[tuple[GoalStatus, GoalStatus]] = frozenset(
    {
        (GoalStatus.draft, GoalStatus.clarifying),
        (GoalStatus.clarifying, GoalStatus.draft),
        (GoalStatus.draft, GoalStatus.diagnosing),
        (GoalStatus.clarifying, GoalStatus.diagnosing),
        (GoalStatus.diagnosing, GoalStatus.plan_ready),
        (GoalStatus.diagnosing, GoalStatus.generating),
        (GoalStatus.generating, GoalStatus.awaiting_confirmation),
        (GoalStatus.generating, GoalStatus.generation_failed),
        (GoalStatus.generation_failed, GoalStatus.generating),
        (GoalStatus.awaiting_confirmation, GoalStatus.generating),
        (GoalStatus.plan_ready, GoalStatus.awaiting_confirmation),
        (GoalStatus.awaiting_confirmation, GoalStatus.plan_ready),
        (GoalStatus.awaiting_confirmation, GoalStatus.active),
        (GoalStatus.active, GoalStatus.paused),
        (GoalStatus.paused, GoalStatus.active),
        (GoalStatus.active, GoalStatus.completed),
        (GoalStatus.active, GoalStatus.archived),
    }
)

# T2.1 clarify may only run while goal is still in intake clarification.
CLARIFY_ALLOWED_STATUSES: frozenset[GoalStatus] = frozenset(
    {GoalStatus.draft, GoalStatus.clarifying}
)

# T2.2: enter diagnosing from draft|clarifying (after tech_topic gate in service).
DIAGNOSTIC_ENTER_STATUSES: frozenset[GoalStatus] = frozenset(
    {GoalStatus.draft, GoalStatus.clarifying}
)


def can_transition(current: GoalStatus, target: GoalStatus) -> bool:
    if current == target:
        return True
    return (current, target) in ALLOWED_TRANSITIONS


def assert_transition(current: GoalStatus, target: GoalStatus) -> None:
    """Raise ``STATE_TRANSITION_DENIED`` when the edge is not allowed."""
    if can_transition(current, target):
        return
    raise AppError(
        code="STATE_TRANSITION_DENIED",
        message=f"Cannot transition goal from {current.value} to {target.value}",
        status_code=422,
        details={"from": current.value, "to": target.value},
    )


def assert_clarify_allowed(current: GoalStatus) -> None:
    if current in CLARIFY_ALLOWED_STATUSES:
        return
    raise AppError(
        code="STATE_TRANSITION_DENIED",
        message=f"Clarify is not allowed when goal status is {current.value}",
        status_code=422,
        details={
            "from": current.value,
            "allowed": sorted(s.value for s in CLARIFY_ALLOWED_STATUSES),
        },
    )


def assert_diagnostic_enter_allowed(current: GoalStatus) -> None:
    """Deny enter when not draft/clarifying (re-diagnose from plan_ready → 422)."""
    if current in DIAGNOSTIC_ENTER_STATUSES:
        return
    if current == GoalStatus.diagnosing:
        return
    raise AppError(
        code="STATE_TRANSITION_DENIED",
        message=(
            f"Diagnostic session cannot start or continue from status {current.value}"
        ),
        status_code=422,
        details={
            "from": current.value,
            "allowed": sorted(s.value for s in DIAGNOSTIC_ENTER_STATUSES)
            + [GoalStatus.diagnosing.value],
        },
    )


def assert_diagnostic_answer_allowed(current: GoalStatus) -> None:
    if current == GoalStatus.diagnosing:
        return
    raise AppError(
        code="STATE_TRANSITION_DENIED",
        message=f"Diagnostic answers are not allowed when goal status is {current.value}",
        status_code=422,
        details={"from": current.value, "allowed": [GoalStatus.diagnosing.value]},
    )


# T2.3: GET /plan may run in plan_ready (sidecar), awaiting_confirmation, or active (read-only).
PLAN_GET_ALLOWED_STATUSES: frozenset[GoalStatus] = frozenset(
    {
        GoalStatus.plan_ready,
        GoalStatus.awaiting_confirmation,
        GoalStatus.active,
    }
)


def assert_plan_get_allowed(current: GoalStatus) -> None:
    if current in PLAN_GET_ALLOWED_STATUSES:
        return
    raise AppError(
        code="STATE_TRANSITION_DENIED",
        message=f"Plan preview is not allowed when goal status is {current.value}",
        status_code=422,
        details={
            "from": current.value,
            "allowed": sorted(s.value for s in PLAN_GET_ALLOWED_STATUSES),
        },
    )


def assert_plan_confirm_allowed(current: GoalStatus) -> None:
    if current == GoalStatus.awaiting_confirmation:
        return
    raise AppError(
        code="STATE_TRANSITION_DENIED",
        message=(
            "Plan confirm requires awaiting_confirmation "
            f"(current={current.value}); preview via GET /plan first"
        ),
        status_code=422,
        details={
            "from": current.value,
            "allowed": [GoalStatus.awaiting_confirmation.value],
        },
    )


def assert_plan_revise_allowed(current: GoalStatus) -> None:
    if current == GoalStatus.awaiting_confirmation:
        return
    raise AppError(
        code="STATE_TRANSITION_DENIED",
        message=f"Plan revise is not allowed when goal status is {current.value}",
        status_code=422,
        details={
            "from": current.value,
            "allowed": [GoalStatus.awaiting_confirmation.value],
        },
    )
