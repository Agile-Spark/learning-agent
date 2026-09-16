"""Goal domain — state machine + clarification (T2.1)."""

from app.domain.goal.clarify import (
    FIELD_QUESTIONS,
    GOAL_FIELD_KEYS,
    ClarifySnapshot,
    apply_clarify_answers,
    initial_parse,
)
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import (
    ALLOWED_TRANSITIONS,
    CLARIFY_ALLOWED_STATUSES,
    DIAGNOSTIC_ENTER_STATUSES,
    GoalStatus,
    assert_clarify_allowed,
    assert_diagnostic_answer_allowed,
    assert_diagnostic_enter_allowed,
    assert_transition,
    can_transition,
)

__all__ = [
    "ALLOWED_TRANSITIONS",
    "CLARIFY_ALLOWED_STATUSES",
    "DIAGNOSTIC_ENTER_STATUSES",
    "FIELD_QUESTIONS",
    "GOAL_FIELD_KEYS",
    "ClarifySnapshot",
    "GoalEntity",
    "GoalStatus",
    "apply_clarify_answers",
    "assert_clarify_allowed",
    "assert_diagnostic_answer_allowed",
    "assert_diagnostic_enter_allowed",
    "assert_transition",
    "can_transition",
    "initial_parse",
]
