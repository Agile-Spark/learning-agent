"""Learning goal routes (T0.2 OpenAPI stubs)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header

from app.api.v1.schemas import GoalCreateRequest, GoalListResponse, GoalResponse
from app.core.errors import OPENAPI_ERROR_RESPONSES, not_implemented

router = APIRouter(tags=["goals"])

IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        description="UUID idempotency key required for create/write operations.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    ),
]


@router.get(
    "/goals",
    response_model=GoalListResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="List learning goals",
)
def list_goals() -> GoalListResponse:
    raise not_implemented("GET /goals")


@router.post(
    "/goals",
    response_model=GoalResponse,
    status_code=201,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Create goal draft",
    description="Creates a draft goal. Requires Idempotency-Key (architecture 02 §3.3).",
)
def create_goal(
    body: GoalCreateRequest,
    idempotency_key: IdempotencyKeyHeader,
) -> GoalResponse:
    _ = (body, idempotency_key)
    raise not_implemented("POST /goals")


@router.get(
    "/goals/{goal_id}",
    response_model=GoalResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Get goal by id",
    description="Cross-user resources return 404 NOT_FOUND (no existence leak).",
)
def get_goal(goal_id: str) -> GoalResponse:
    _ = goal_id
    raise not_implemented("GET /goals/{goal_id}")
