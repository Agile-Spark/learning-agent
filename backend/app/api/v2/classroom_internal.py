"""Authenticated internal Classroom result-ingest surface."""

from __future__ import annotations

import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.errors import OPENAPI_ERROR_RESPONSES, AppError, ErrorResponse
from app.modules.classroom.public import ClassroomV2Facade, get_classroom_v2_facade

router = APIRouter(prefix="/internal/classroom", tags=["classroom-internal"])

IdempotencyKeyHeader = Annotated[str, Header(alias="Idempotency-Key")]
WorkerTokenHeader = Annotated[str | None, Header(alias="X-Sandbox-Worker-Token")]


class SandboxResultRequest(BaseModel):
    execution_token: str = Field(min_length=1, max_length=512)
    result: dict[str, Any] = Field(default_factory=dict)


class SandboxResultResponse(BaseModel):
    action_id: str
    run_id: str
    status: str
    received_at: str
    late: bool
    replayed: bool


def require_sandbox_worker(token: WorkerTokenHeader) -> None:
    expected = (get_settings().sandbox_result_ingest_token or "").strip()
    if not expected:
        raise AppError(
            code="SANDBOX_UNAVAILABLE",
            message="Sandbox result ingest is not configured",
            status_code=503,
        )
    if token is None or not secrets.compare_digest(token, expected):
        raise AppError(
            code="UNAUTHENTICATED",
            message="Sandbox worker authentication failed",
            status_code=401,
        )


@router.post(
    "/actions/{action_id}/result",
    response_model=SandboxResultResponse,
    responses={
        **OPENAPI_ERROR_RESPONSES,
        400: {"model": ErrorResponse, "description": "Validation failed."},
        401: {"model": ErrorResponse, "description": "Sandbox worker authentication failed."},
        409: {"model": ErrorResponse, "description": "Action state or idempotency conflict."},
    },
    dependencies=[Depends(require_sandbox_worker)],
    summary="Ingest one bounded sandbox result",
)
def ingest_result(
    action_id: str,
    body: SandboxResultRequest,
    idempotency_key: IdempotencyKeyHeader,
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> SandboxResultResponse:
    receipt = facade.ingest_sandbox_result(
        action_id=action_id,
        execution_token=body.execution_token,
        result_payload=body.result,
        idempotency_key=idempotency_key,
    )
    return SandboxResultResponse(
        action_id=receipt.action_id,
        run_id=receipt.run_id,
        status=receipt.status,
        received_at=receipt.received_at.isoformat(),
        late=receipt.late,
        replayed=receipt.replayed,
    )
