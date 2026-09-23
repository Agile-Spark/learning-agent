"""Application CAS：仅在本 UoW 内校验 expected_resource_version 并写权威。"""

from __future__ import annotations

import logging

from app.core.data_rights import assert_user_writes_allowed
from app.core.errors import AppError
from app.modules.dependency_job.contracts import ApplyModelResultCommand, ApplyModelResultView
from app.modules.dependency_job.ports import DependencyJobUnitOfWork

logger = logging.getLogger(__name__)

_ACTIVE = frozenset({"queued", "running"})


def _emit_obs(
    *,
    task_type: str,
    apply_status: str,
    failure_code: str | None,
    job_id: str,
) -> None:
    """IMP-6d：可刮取最小日志标签（task_type／apply_status／failure_code）。"""
    logger.info(
        "dependency_job_apply task_type=%s apply_status=%s failure_code=%s job_id=%s",
        task_type,
        apply_status,
        failure_code or "",
        job_id,
    )


def apply_model_result(
    uow: DependencyJobUnitOfWork,
    *,
    command: ApplyModelResultCommand,
) -> ApplyModelResultView:
    """模型成功 ≠ applied；CAS 失败 → not_applied／superseded，不静默覆盖。"""
    job = uow.get_job(command.job_id)
    if job is None:
        raise AppError(code="NOT_FOUND", message="Job not found", status_code=404)

    assert_user_writes_allowed(job.owner_user_id, surface="business")

    if job.fencing_token is None or job.fencing_token != command.fencing_token:
        raise AppError(
            code="STALE_FENCING",
            message="fencing_token mismatch",
            status_code=409,
            details={"job_id": job.job_id},
        )

    if job.status not in _ACTIVE and job.apply_status is not None:
        return ApplyModelResultView(
            job_id=job.job_id,
            task_type=job.task_type,  # type: ignore[arg-type]
            apply_status=job.apply_status,  # type: ignore[arg-type]
            failure_code=job.failure_code,
            resource_id=job.resource_id,
            resource_version_after=None,
        )

    resource = uow.get_resource(job.resource_id)
    if resource is None:
        job.status = "failed"
        job.apply_status = "not_applied"
        job.failure_code = "RESOURCE_MISSING"
        job.model_output_ref = command.model_output_ref
        uow.save_job(job)
        uow.commit()
        _emit_obs(
            task_type=job.task_type,
            apply_status=job.apply_status,
            failure_code=job.failure_code,
            job_id=job.job_id,
        )
        return ApplyModelResultView(
            job_id=job.job_id,
            task_type=job.task_type,  # type: ignore[arg-type]
            apply_status="not_applied",
            failure_code=job.failure_code,
            resource_id=job.resource_id,
            resource_version_after=None,
        )

    if not command.model_succeeded:
        job.status = "failed"
        job.apply_status = "not_applied"
        job.failure_code = command.model_failure_code or "MODEL_FAILED"
        job.model_output_ref = command.model_output_ref
        if resource.active_job_id == job.job_id:
            resource.active_job_id = None
        uow.save_job(job)
        uow.save_resource(resource)
        uow.commit()
        _emit_obs(
            task_type=job.task_type,
            apply_status=job.apply_status,
            failure_code=job.failure_code,
            job_id=job.job_id,
        )
        return ApplyModelResultView(
            job_id=job.job_id,
            task_type=job.task_type,  # type: ignore[arg-type]
            apply_status="not_applied",
            failure_code=job.failure_code,
            resource_id=job.resource_id,
            resource_version_after=resource.plan_version,
        )

    if resource.plan_version != job.expected_resource_version:
        job.status = "failed"
        job.apply_status = "superseded"
        job.failure_code = "VERSION_MISMATCH"
        job.model_output_ref = command.model_output_ref
        if resource.active_job_id == job.job_id:
            resource.active_job_id = None
        uow.save_job(job)
        uow.save_resource(resource)
        uow.commit()
        _emit_obs(
            task_type=job.task_type,
            apply_status=job.apply_status,
            failure_code=job.failure_code,
            job_id=job.job_id,
        )
        return ApplyModelResultView(
            job_id=job.job_id,
            task_type=job.task_type,  # type: ignore[arg-type]
            apply_status="superseded",
            failure_code=job.failure_code,
            resource_id=job.resource_id,
            resource_version_after=resource.plan_version,
        )

    new_version = resource.plan_version + 1
    resource.plan_version = new_version
    resource.content_ref = command.model_output_ref or resource.content_ref
    resource.active_job_id = None
    job.status = "succeeded"
    job.apply_status = "applied"
    job.failure_code = None
    job.model_output_ref = command.model_output_ref
    uow.save_job(job)
    uow.save_resource(resource)
    uow.commit()
    _emit_obs(
        task_type=job.task_type,
        apply_status=job.apply_status,
        failure_code=None,
        job_id=job.job_id,
    )
    return ApplyModelResultView(
        job_id=job.job_id,
        task_type=job.task_type,  # type: ignore[arg-type]
        apply_status="applied",
        failure_code=None,
        resource_id=job.resource_id,
        resource_version_after=new_version,
    )
