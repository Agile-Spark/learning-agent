"""依赖 Job Facade — API／agent_worker 只依赖本接口；Worker 禁直写权威。"""

from __future__ import annotations

from app.modules.dependency_job.adapters.fake_model import get_default_dependency_model
from app.modules.dependency_job.adapters.memory import (
    MemoryDependencyJobStore,
    get_memory_dependency_job_store,
)
from app.modules.dependency_job.adapters.pg_uow import resolve_dependency_job_store_factory
from app.modules.dependency_job.application.accept_job import (
    accept_dependency_job,
    ensure_curriculum_resource,
)
from app.modules.dependency_job.application.apply_result import apply_model_result
from app.modules.dependency_job.application.claim_job import (
    DependencyJobClaim,
    claim_queued_job,
)
from app.modules.dependency_job.contracts import (
    AcceptDependencyJobCommand,
    AcceptDependencyJobResult,
    ApplyModelResultCommand,
    ApplyModelResultView,
    CurriculumResourceView,
    DependencyJobView,
)
from app.modules.dependency_job.ports import DependencyJobStoreFactory
from app.modules.dependency_job.ports.model import (
    DependencyModelPort,
    DependencyModelRequest,
)


class DependencyJobFacade:
    def __init__(
        self,
        store_factory: DependencyJobStoreFactory,
        *,
        model: DependencyModelPort | None = None,
    ) -> None:
        self._store_factory = store_factory
        self._model = model

    def ensure_resource(
        self,
        *,
        owner_user_id: str,
        resource_id: str,
        plan_version: int = 1,
        content_ref: str | None = None,
    ) -> CurriculumResourceView:
        uow = self._store_factory.begin()
        return ensure_curriculum_resource(
            uow,
            owner_user_id=owner_user_id,
            resource_id=resource_id,
            plan_version=plan_version,
            content_ref=content_ref,
        )

    def get_resource(
        self, *, owner_user_id: str, resource_id: str
    ) -> CurriculumResourceView | None:
        uow = self._store_factory.begin()
        row = uow.get_resource(resource_id)
        if row is None or row.owner_user_id != owner_user_id:
            return None
        return CurriculumResourceView(
            resource_id=row.resource_id,
            owner_user_id=row.owner_user_id,
            plan_version=row.plan_version,
            content_ref=row.content_ref,
            active_job_id=row.active_job_id,
        )

    def accept_job(
        self,
        *,
        owner_user_id: str,
        command: AcceptDependencyJobCommand,
        idempotency_key: str,
    ) -> AcceptDependencyJobResult:
        uow = self._store_factory.begin()
        return accept_dependency_job(
            uow,
            owner_user_id=owner_user_id,
            command=command,
            idempotency_key=idempotency_key,
        )

    def get_job(self, job_id: str) -> DependencyJobView | None:
        uow = self._store_factory.begin()
        job = uow.get_job(job_id)
        if job is None:
            return None
        return DependencyJobView(
            job_id=job.job_id,
            task_type=job.task_type,  # type: ignore[arg-type]
            idempotency_key=job.idempotency_key,
            owner_user_id=job.owner_user_id,
            resource_id=job.resource_id,
            input_snapshot_ref=job.input_snapshot_ref,
            expected_resource_version=job.expected_resource_version,
            concurrency_policy=job.concurrency_policy,  # type: ignore[arg-type]
            timeout_seconds=job.timeout_seconds,
            attempt=job.attempt,
            fencing_token=job.fencing_token,
            payload_ref=job.payload_ref,
            apply_status=job.apply_status,  # type: ignore[arg-type]
            failure_code=job.failure_code,
            status=job.status,  # type: ignore[arg-type]
            model_output_ref=job.model_output_ref,
        )

    def claim_job(
        self, *, worker_id: str, task_type: str | None = None
    ) -> DependencyJobClaim | None:
        uow = self._store_factory.begin()
        return claim_queued_job(uow, worker_id=worker_id, task_type=task_type)

    def apply_result(self, *, command: ApplyModelResultCommand) -> ApplyModelResultView:
        """唯一权威写入口（Worker 必须经此，禁止直写 resource）。"""
        uow = self._store_factory.begin()
        return apply_model_result(uow, command=command)

    def process_claimed_job(
        self,
        *,
        claim: DependencyJobClaim,
        model: DependencyModelPort | None = None,
    ) -> ApplyModelResultView:
        """Worker 编排：调模型 → 经 Application CAS 提交。"""
        port = model or self._model or get_default_dependency_model()
        result = port.invoke(
            DependencyModelRequest(
                job_id=claim.job_id,
                task_type=claim.task_type,
                resource_id=claim.resource_id,
                input_snapshot_ref=claim.input_snapshot_ref,
                expected_resource_version=claim.expected_resource_version,
                input_payload=dict(claim.input_payload),
            )
        )
        return self.apply_result(
            command=ApplyModelResultCommand(
                job_id=claim.job_id,
                fencing_token=claim.fencing_token,
                model_succeeded=result.succeeded,
                model_output_ref=result.output_ref,
                model_failure_code=result.failure_code,
            )
        )


_facade: DependencyJobFacade | None = None


def get_dependency_job_facade() -> DependencyJobFacade:
    global _facade
    if _facade is None:
        _facade = DependencyJobFacade(resolve_dependency_job_store_factory())
    return _facade


def reset_dependency_job_facade(
    store: DependencyJobStoreFactory | None = None,
    *,
    model: DependencyModelPort | None = None,
) -> DependencyJobFacade:
    global _facade
    factory: DependencyJobStoreFactory
    if store is not None:
        factory = store
        if isinstance(factory, MemoryDependencyJobStore):
            factory.reset()
    else:
        factory = get_memory_dependency_job_store()
        factory.reset()
    _facade = DependencyJobFacade(factory, model=model)
    return _facade
