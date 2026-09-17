"""Project domain package (T7.1)."""

from app.domain.project.acceptance import evaluate_stage_submission, normalize_submit_body
from app.domain.project.models import (
    EVENT_BADGE_AWARDED,
    EVENT_PROJECT_STAGE_COMPLETED,
    FORBIDDEN_BADGE_COPY,
    PROJECT_COMPLETED,
    PROJECT_IN_PROGRESS,
    PROJECT_NOT_STARTED,
    STATUS_AVAILABLE,
    STATUS_LOCKED,
    STATUS_PASSED,
    GoalProjectRecord,
    ProjectOutboxEvent,
    ProjectStageRecord,
    StageAcceptanceResult,
    StageTemplate,
    utc_now,
)
from app.domain.project.templates import (
    PROJECT_TEMPLATES,
    STAGE_ACCEPTANCE,
    STAGE_DRAFT,
    resolve_project_template,
)

__all__ = [
    "EVENT_BADGE_AWARDED",
    "EVENT_PROJECT_STAGE_COMPLETED",
    "FORBIDDEN_BADGE_COPY",
    "PROJECT_COMPLETED",
    "PROJECT_IN_PROGRESS",
    "PROJECT_NOT_STARTED",
    "PROJECT_TEMPLATES",
    "STAGE_ACCEPTANCE",
    "STAGE_DRAFT",
    "STATUS_AVAILABLE",
    "STATUS_LOCKED",
    "STATUS_PASSED",
    "GoalProjectRecord",
    "ProjectOutboxEvent",
    "ProjectStageRecord",
    "StageAcceptanceResult",
    "StageTemplate",
    "evaluate_stage_submission",
    "normalize_submit_body",
    "resolve_project_template",
    "utc_now",
]
