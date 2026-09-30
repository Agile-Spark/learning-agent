"""依赖模型 Job drain：领取 → Fake／模型 → 仅经 Application CAS 写权威。

红线：本模块不得 import／调用权威 resource 的 save；写路径只经 Facade.apply_result。
"""

from __future__ import annotations

import logging

from app.adapters.db.owner_scope import owner_scope
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.dependency_job.ports.model import DependencyModelPort
from app.modules.dependency_job.public import get_dependency_job_facade

logger = logging.getLogger(__name__)


def drain_dependency_jobs(
    *,
    worker_id: str,
    model: DependencyModelPort | None = None,
    max_jobs: int = 1,
    task_type: str | None = None,
) -> int:
    if get_settings().goal_read_only:
        return 0
    facade = get_dependency_job_facade()
    processed = 0
    for _ in range(max_jobs):
        if get_settings().goal_read_only:
            break
        claim = facade.claim_job(worker_id=worker_id, task_type=task_type)
        if claim is None:
            break
        logger.info(
            "dependency_job_claimed task_type=%s job_id=%s fencing=%s",
            claim.task_type,
            claim.job_id,
            claim.fencing_token,
        )
        claimed_record = facade.get_job(claim.job_id)
        if claimed_record is None:
            continue
        with owner_scope(claimed_record.owner_user_id):
            try:
                applied = facade.process_claimed_job(claim=claim, model=model)
                logger.info(
                    "dependency_job_finalized task_type=%s apply_status=%s "
                    "failure_code=%s job_id=%s",
                    applied.task_type,
                    applied.apply_status,
                    applied.failure_code or "",
                    applied.job_id,
                )
            except AppError as exc:
                logger.warning(
                    "dependency_job_app_error task_type=%s apply_status=%s "
                    "failure_code=%s job_id=%s",
                    claim.task_type,
                    "not_applied",
                    exc.code,
                    claim.job_id,
                )
            except Exception:  # noqa: BLE001
                logger.exception(
                    "dependency_job_unexpected task_type=%s apply_status=%s "
                    "failure_code=%s job_id=%s",
                    claim.task_type,
                    "not_applied",
                    "WORKER_INTERNAL",
                    claim.job_id,
                )
        processed += 1
    return processed
