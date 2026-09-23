"""依赖 Job 受理：幂等 + conflict_reject（在途／版本不符拒收）。

IMP-18b：``profile_model``／``diagnosis_model``／``curriculum_model`` 同 CAS／冻检形状。
权威资源表暂共享 ``curriculum_resource``（``plan_version`` 作版本钉）；
profile／diagnosis 产品级资源模型未定 — 见 HANDOFF 产品债。
"""

from __future__ import annotations

import hashlib
import json
import uuid

from app.core.admit import assert_admit_execution_commands
from app.core.data_rights import assert_user_writes_allowed
from app.core.errors import AppError
from app.modules.dependency_job.contracts import (
    DEFAULT_CONCURRENCY_POLICY,
    SUPPORTED_DEPENDENCY_TASK_TYPES,
    AcceptDependencyJobCommand,
    AcceptDependencyJobResult,
    CurriculumResourceView,
)
from app.modules.dependency_job.ports import (
    CurriculumResourceRecord,
    DependencyJobRecord,
    DependencyJobUnitOfWork,
)

_ACTIVE = frozenset({"queued", "running"})


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _request_hash(command: AcceptDependencyJobCommand) -> str:
    raw = json.dumps(command.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def ensure_curriculum_resource(
    uow: DependencyJobUnitOfWork,
    *,
    owner_user_id: str,
    resource_id: str,
    plan_version: int = 1,
    content_ref: str | None = None,
) -> CurriculumResourceView:
    """确保依赖 Job 权威资源行存在。

    共享模式：profile／diagnosis／curriculum 均用本表作 CAS 载体
    （``plan_version`` ≡ ``expected_resource_version``）。产品级分表未定。
    """
    existing = uow.get_resource(resource_id)
    if existing is not None:
        if existing.owner_user_id != owner_user_id:
            raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
        return CurriculumResourceView(
            resource_id=existing.resource_id,
            owner_user_id=existing.owner_user_id,
            plan_version=existing.plan_version,
            content_ref=existing.content_ref,
            active_job_id=existing.active_job_id,
        )
    assert_user_writes_allowed(owner_user_id, surface="business")
    row = CurriculumResourceRecord(
        resource_id=resource_id,
        owner_user_id=owner_user_id,
        plan_version=plan_version,
        content_ref=content_ref,
    )
    uow.save_resource(row)
    uow.commit()
    return CurriculumResourceView(
        resource_id=row.resource_id,
        owner_user_id=row.owner_user_id,
        plan_version=row.plan_version,
        content_ref=row.content_ref,
        active_job_id=row.active_job_id,
    )


def accept_dependency_job(
    uow: DependencyJobUnitOfWork,
    *,
    owner_user_id: str,
    command: AcceptDependencyJobCommand,
    idempotency_key: str,
) -> AcceptDependencyJobResult:
    if not idempotency_key or not idempotency_key.strip():
        raise AppError(
            code="VALIDATION_ERROR",
            message="Idempotency-Key must be a non-empty string",
            status_code=400,
            details={"header": "Idempotency-Key"},
        )
    if command.task_type not in SUPPORTED_DEPENDENCY_TASK_TYPES:
        raise AppError(
            code="VALIDATION_ERROR",
            message=f"task_type={command.task_type!r} not supported for dependency jobs",
            status_code=400,
            details={
                "task_type": command.task_type,
                "supported": sorted(SUPPORTED_DEPENDENCY_TASK_TYPES),
            },
        )

    key = idempotency_key.strip()
    req_hash = _request_hash(command)
    prior = uow.find_job_by_idempotency(owner_user_id=owner_user_id, idempotency_key=key)
    if prior is not None:
        if prior.request_hash != req_hash:
            raise AppError(
                code="IDEMPOTENCY_CONFLICT",
                message="Idempotency-Key reused with a different request body",
                status_code=409,
                details={"idempotency_key": key},
            )
        return AcceptDependencyJobResult(
            job_id=prior.job_id,
            task_type=prior.task_type,  # type: ignore[arg-type]
            resource_id=prior.resource_id,
            status=prior.status,  # type: ignore[arg-type]
            expected_resource_version=prior.expected_resource_version,
            attempt=prior.attempt,
            replayed=True,
        )

    assert_user_writes_allowed(owner_user_id, surface="business")
    # IMP-18a／M7：新依赖入队；幂等回放上面已 early-return；取消／读不受限
    assert_admit_execution_commands()

    resource = uow.get_resource(command.resource_id)
    if resource is None or resource.owner_user_id != owner_user_id:
        raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)

    policy = command.concurrency_policy or DEFAULT_CONCURRENCY_POLICY
    if policy != "conflict_reject":
        raise AppError(
            code="VALIDATION_ERROR",
            message="Only concurrency_policy=conflict_reject is supported",
            status_code=400,
            details={"concurrency_policy": policy},
        )

    if resource.plan_version != command.expected_resource_version:
        raise AppError(
            code="RESOURCE_VERSION_CONFLICT",
            message="expected_resource_version does not match current plan_version",
            status_code=409,
            details={
                "expected_resource_version": command.expected_resource_version,
                "current_plan_version": resource.plan_version,
                "concurrency_policy": policy,
            },
        )

    if resource.active_job_id:
        active = uow.get_job(resource.active_job_id)
        if active is not None and active.status in _ACTIVE:
            raise AppError(
                code="RESOURCE_IN_FLIGHT",
                message="Resource already has an in-flight dependency job",
                status_code=409,
                details={
                    "active_job_id": active.job_id,
                    "status": active.status,
                    "concurrency_policy": policy,
                },
            )

    job_id = _new_id("djob")
    job = DependencyJobRecord(
        job_id=job_id,
        task_type=command.task_type,
        idempotency_key=key,
        owner_user_id=owner_user_id,
        resource_id=command.resource_id,
        input_snapshot_ref=command.input_snapshot_ref,
        expected_resource_version=command.expected_resource_version,
        concurrency_policy=policy,
        timeout_seconds=command.timeout_seconds,
        attempt=1,
        fencing_token=None,
        payload_ref=command.payload_ref,
        apply_status=None,
        failure_code=None,
        status="queued",
        request_hash=req_hash,
        input_payload=dict(command.input),
    )
    resource.active_job_id = job_id
    uow.save_job(job)
    uow.save_resource(resource)
    uow.commit()
    return AcceptDependencyJobResult(
        job_id=job.job_id,
        task_type=job.task_type,  # type: ignore[arg-type]
        resource_id=job.resource_id,
        status="queued",
        expected_resource_version=job.expected_resource_version,
        attempt=job.attempt,
        replayed=False,
    )
