"""Goal completion project routes (T7.1)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request

from app.api.v1.schemas import (
    ProjectResponse,
    ProjectStageSubmitRequest,
    ProjectStageSubmitResponse,
)
from app.application.project_service import (
    ProjectService,
    get_project_service,
    project_view_to_response,
)
from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES, ErrorResponse, get_request_id

router = APIRouter(tags=["project"])

IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        description="UUID idempotency key required for write operations.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    ),
]

PROJECT_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    400: {
        "model": ErrorResponse,
        "description": "Validation / acceptance failed (`VALIDATION_ERROR`).",
    },
    409: {
        "model": ErrorResponse,
        "description": "Idempotency conflict (`IDEMPOTENCY_CONFLICT`).",
    },
    422: {
        "model": ErrorResponse,
        "description": (
            "Goal not confirmed (`GOAL_NOT_CONFIRMED`) or stage not available "
            "(`STATE_TRANSITION_DENIED`)."
        ),
    },
}


@router.get(
    "/goals/{goal_id}/project",
    response_model=ProjectResponse,
    responses=PROJECT_ERROR_RESPONSES,
    summary="Get completion project stages",
    description=(
        "Returns the completion project bound to an active goal "
        "(locked course_version). Stages come from the v0 template "
        "(draft delivery → acceptance). Cross-user → 404."
    ),
)
def get_goal_project(
    goal_id: str,
    principal: Principal = Depends(require_user),
    service: ProjectService = Depends(get_project_service),
) -> ProjectResponse:
    view = service.get_project(principal, goal_id)
    return ProjectResponse.model_validate(project_view_to_response(view))


@router.post(
    "/goals/{goal_id}/project/stages/{stage_id}/submit",
    response_model=ProjectStageSubmitResponse,
    responses=PROJECT_ERROR_RESPONSES,
    summary="Submit project stage acceptance",
    description=(
        "Submit artifact refs + checklist for stage acceptance. "
        "Deterministic rules (no untrusted code). On pass: "
        "`project_stage.completed` then optional `badge.awarded`. "
        "Requires CSRF + Idempotency-Key. Cross-user → 404."
    ),
)
def submit_project_stage(
    goal_id: str,
    stage_id: str,
    body: ProjectStageSubmitRequest,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: ProjectService = Depends(get_project_service),
) -> ProjectStageSubmitResponse:
    payload, _status = service.submit_stage(
        principal,
        goal_id,
        stage_id,
        artifact_refs=list(body.artifact_refs),
        checklist=dict(body.checklist),
        summary=body.summary,
        use_fake_judge=body.use_fake_judge,
        idempotency_key=idempotency_key,
        request_id=get_request_id(request),
    )
    return ProjectStageSubmitResponse.model_validate(payload)
