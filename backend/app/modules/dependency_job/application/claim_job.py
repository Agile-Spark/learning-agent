"""领取 queued 依赖 Job（Worker 只领执行权，不写权威）。"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any

from app.core.data_rights import assert_user_writes_allowed
from app.modules.dependency_job.ports import DependencyJobUnitOfWork


@dataclass(frozen=True)
class DependencyJobClaim:
    job_id: str
    task_type: str
    resource_id: str
    input_snapshot_ref: str
    expected_resource_version: int
    fencing_token: str
    attempt: int
    input_payload: dict[str, Any]
    timeout_seconds: int


def claim_queued_job(
    uow: DependencyJobUnitOfWork,
    *,
    worker_id: str,
    task_type: str | None = None,
) -> DependencyJobClaim | None:
    """领取一条 queued Job。

    ``task_type=None`` → 任意已入队类型（IMP-18b：profile／diagnosis／curriculum）。
    """
    del worker_id  # 骨架：归属记在 fencing；后续可扩 worker_id 列
    queued = uow.list_queued_jobs(task_type=task_type, limit=1)
    if not queued:
        return None
    job = queued[0]
    assert_user_writes_allowed(job.owner_user_id, surface="business")
    token = f"ftok_{secrets.token_urlsafe(12)}"
    job.status = "running"
    job.fencing_token = token
    uow.save_job(job)
    uow.commit()
    return DependencyJobClaim(
        job_id=job.job_id,
        task_type=job.task_type,
        resource_id=job.resource_id,
        input_snapshot_ref=job.input_snapshot_ref,
        expected_resource_version=job.expected_resource_version,
        fencing_token=token,
        attempt=job.attempt,
        input_payload=dict(job.input_payload),
        timeout_seconds=job.timeout_seconds,
    )
