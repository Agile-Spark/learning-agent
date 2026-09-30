"""MVP-5.9 goal learning facts, detail and completion gate."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query

from app.api.v2.learning_schemas import (
    GoalDetailResponse,
    LearningRecordsResponse,
    SelfCheckResponse,
    SelfCheckUpdateRequest,
)
from app.application.learning_service import LearningService, get_learning_service
from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES

router = APIRouter(prefix="/goals", tags=["goals"])
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key")]


@router.get(
    "/{goal_id}/detail", response_model=GoalDetailResponse, responses=OPENAPI_ERROR_RESPONSES
)
def get_goal_detail(
    goal_id: str,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    before_record_id: Annotated[str | None, Query()] = None,
    principal: Principal = Depends(require_user),
    service: LearningService = Depends(get_learning_service),
) -> GoalDetailResponse:
    return GoalDetailResponse.model_validate(
        service.detail(principal, goal_id, limit=limit, before_record_id=before_record_id)
    )


@router.get(
    "/{goal_id}/learning-records",
    response_model=LearningRecordsResponse,
    responses=OPENAPI_ERROR_RESPONSES,
)
def get_learning_records(
    goal_id: str,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    before_record_id: Annotated[str | None, Query()] = None,
    principal: Principal = Depends(require_user),
    service: LearningService = Depends(get_learning_service),
) -> LearningRecordsResponse:
    detail = service.detail(principal, goal_id, limit=limit, before_record_id=before_record_id)
    return LearningRecordsResponse.model_validate(detail["learning_records"])


@router.post(
    "/{goal_id}/self-check/generate",
    response_model=SelfCheckResponse,
    responses=OPENAPI_ERROR_RESPONSES,
)
def generate_self_check(
    goal_id: str,
    idempotency_key: IdempotencyKey,
    principal: Principal = Depends(require_user),
    service: LearningService = Depends(get_learning_service),
) -> SelfCheckResponse:
    return SelfCheckResponse.model_validate(
        service.generate_self_check(principal, goal_id, idempotency_key=idempotency_key)
    )


@router.put(
    "/{goal_id}/self-check", response_model=SelfCheckResponse, responses=OPENAPI_ERROR_RESPONSES
)
def update_self_check(
    goal_id: str,
    body: SelfCheckUpdateRequest,
    idempotency_key: IdempotencyKey,
    principal: Principal = Depends(require_user),
    service: LearningService = Depends(get_learning_service),
) -> SelfCheckResponse:
    _ = idempotency_key  # update is naturally idempotent for the same version/selection
    return SelfCheckResponse.model_validate(
        service.update_self_check(
            principal,
            goal_id,
            expected_version=body.expected_version,
            checked_item_ids=body.checked_item_ids,
            submit=body.submit,
            idempotency_key=idempotency_key,
        )
    )


@router.post(
    "/{goal_id}/feedback/{event_id}", response_model=dict, responses=OPENAPI_ERROR_RESPONSES
)
def generate_feedback(
    goal_id: str,
    event_id: str,
    principal: Principal = Depends(require_user),
    service: LearningService = Depends(get_learning_service),
) -> dict[str, object]:
    return service.feedback(principal, goal_id, event_id)
