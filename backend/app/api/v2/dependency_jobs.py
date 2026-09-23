"""依赖模型 Job API（IMP-6／IMP-18b · curriculum／profile／diagnosis）。"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field

from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES, ErrorResponse
from app.modules.dependency_job.contracts import AcceptDependencyJobCommand
from app.modules.dependency_job.public import DependencyJobFacade, get_dependency_job_facade

router = APIRouter(prefix="/dependency-jobs", tags=["dependency-jobs-v2"])

IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        description="UUID idempotency key required for write operations.",
    ),
]

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    400: {"model": ErrorResponse, "description": "Validation failed."},
    409: {
        "model": ErrorResponse,
        "description": "Idempotency / RESOURCE_IN_FLIGHT / RESOURCE_VERSION_CONFLICT.",
    },
}


class EnsureResourceRequest(BaseModel):
    resource_id: str
    plan_version: int = 1
    content_ref: str | None = None


class ResourceResponse(BaseModel):
    resource_id: str
    plan_version: int
    content_ref: str | None
    active_job_id: str | None


class AcceptJobRequest(BaseModel):
    task_type: Literal["curriculum_model", "profile_model", "diagnosis_model"] = (
        "curriculum_model"
    )
    resource_id: str
    input_snapshot_ref: str
    expected_resource_version: int
    concurrency_policy: Literal["conflict_reject"] = "conflict_reject"
    timeout_seconds: int = 120
    payload_ref: str | None = None
    input: dict[str, Any] = Field(default_factory=dict)


class AcceptJobResponse(BaseModel):
    job_id: str
    task_type: str
    resource_id: str
    status: str
    expected_resource_version: int
    attempt: int
    replayed: bool


class JobResponse(BaseModel):
    job_id: str
    task_type: str
    resource_id: str
    status: str
    apply_status: str | None
    failure_code: str | None
    expected_resource_version: int
    input_snapshot_ref: str
    concurrency_policy: str
    attempt: int


def _facade() -> DependencyJobFacade:
    return get_dependency_job_facade()


@router.post(
    "/resources",
    response_model=ResourceResponse,
    responses=ERROR_RESPONSES,
)
def ensure_resource(
    body: EnsureResourceRequest,
    principal: Principal = Depends(require_user),
    facade: DependencyJobFacade = Depends(_facade),
) -> ResourceResponse:
    view = facade.ensure_resource(
        owner_user_id=principal.user_id,
        resource_id=body.resource_id,
        plan_version=body.plan_version,
        content_ref=body.content_ref,
    )
    return ResourceResponse(
        resource_id=view.resource_id,
        plan_version=view.plan_version,
        content_ref=view.content_ref,
        active_job_id=view.active_job_id,
    )


@router.get(
    "/resources/{resource_id}",
    response_model=ResourceResponse,
    responses=ERROR_RESPONSES,
)
def get_resource(
    resource_id: str,
    principal: Principal = Depends(require_user),
    facade: DependencyJobFacade = Depends(_facade),
) -> ResourceResponse:
    from app.core.errors import AppError

    view = facade.get_resource(owner_user_id=principal.user_id, resource_id=resource_id)
    if view is None:
        raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
    return ResourceResponse(
        resource_id=view.resource_id,
        plan_version=view.plan_version,
        content_ref=view.content_ref,
        active_job_id=view.active_job_id,
    )


@router.post(
    "",
    response_model=AcceptJobResponse,
    status_code=202,
    responses=ERROR_RESPONSES,
)
def accept_job(
    body: AcceptJobRequest,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    facade: DependencyJobFacade = Depends(_facade),
) -> AcceptJobResponse:
    result = facade.accept_job(
        owner_user_id=principal.user_id,
        command=AcceptDependencyJobCommand(
            task_type=body.task_type,
            resource_id=body.resource_id,
            input_snapshot_ref=body.input_snapshot_ref,
            expected_resource_version=body.expected_resource_version,
            concurrency_policy=body.concurrency_policy,
            timeout_seconds=body.timeout_seconds,
            payload_ref=body.payload_ref,
            input=body.input,
        ),
        idempotency_key=idempotency_key,
    )
    return AcceptJobResponse(
        job_id=result.job_id,
        task_type=result.task_type,
        resource_id=result.resource_id,
        status=result.status,
        expected_resource_version=result.expected_resource_version,
        attempt=result.attempt,
        replayed=result.replayed,
    )


@router.get(
    "/{job_id}",
    response_model=JobResponse,
    responses=ERROR_RESPONSES,
)
def get_job(
    job_id: str,
    principal: Principal = Depends(require_user),
    facade: DependencyJobFacade = Depends(_facade),
) -> JobResponse:
    from app.core.errors import AppError

    job = facade.get_job(job_id)
    if job is None or job.owner_user_id != principal.user_id:
        raise AppError(code="NOT_FOUND", message="Job not found", status_code=404)
    return JobResponse(
        job_id=job.job_id,
        task_type=job.task_type,
        resource_id=job.resource_id,
        status=job.status,
        apply_status=job.apply_status,
        failure_code=job.failure_code,
        expected_resource_version=job.expected_resource_version,
        input_snapshot_ref=job.input_snapshot_ref,
        concurrency_policy=job.concurrency_policy,
        attempt=job.attempt,
    )
