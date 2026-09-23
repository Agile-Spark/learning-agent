"""依赖 Job 仓储 Port。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class CurriculumResourceRecord:
    """课纲权威（Memory／表形状）；``plan_version`` 对齐 ``expected_resource_version``。"""

    resource_id: str
    owner_user_id: str
    plan_version: int = 1
    content_ref: str | None = None
    active_job_id: str | None = None


@dataclass
class DependencyJobRecord:
    """OPS-C1 任务行（终名字段齐全；实现路径全读写）。"""

    job_id: str
    task_type: str
    idempotency_key: str
    owner_user_id: str
    resource_id: str
    input_snapshot_ref: str
    expected_resource_version: int
    concurrency_policy: str
    timeout_seconds: int
    attempt: int = 1
    fencing_token: str | None = None
    payload_ref: str | None = None
    apply_status: str | None = None
    failure_code: str | None = None
    status: str = "queued"
    model_output_ref: str | None = None
    request_hash: str | None = None
    input_payload: dict[str, Any] = field(default_factory=dict)


class DependencyJobUnitOfWork(Protocol):
    """Application UoW：Job + 权威资源同事务 CAS。"""

    def get_resource(self, resource_id: str) -> CurriculumResourceRecord | None: ...

    def save_resource(self, resource: CurriculumResourceRecord) -> None: ...

    def get_job(self, job_id: str) -> DependencyJobRecord | None: ...

    def find_job_by_idempotency(
        self, *, owner_user_id: str, idempotency_key: str
    ) -> DependencyJobRecord | None: ...

    def save_job(self, job: DependencyJobRecord) -> None: ...

    def list_queued_jobs(self, *, task_type: str | None = None, limit: int = 10) -> list[
        DependencyJobRecord
    ]: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


class DependencyJobStoreFactory(Protocol):
    def begin(self) -> DependencyJobUnitOfWork: ...
