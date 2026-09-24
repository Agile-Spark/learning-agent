"""Worker 领取／续租（Classroom Application；调用 runtime fencing 原语）。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.core.errors import AppError
from app.modules.classroom.application.deletion_barrier import assert_v2_writes_allowed
from app.modules.classroom.ports import AttemptRecord, ClassroomV2UnitOfWork
from app.runtime.contracts import ExecutionGrant
from app.runtime.execution.lease import LeaseClaim, StaleFencingError, assert_fencing_valid

_TERMINAL = frozenset({"succeeded", "failed", "cancelled"})


def claim_queued_run(
    uow: ClassroomV2UnitOfWork,
    *,
    worker_id: str,
    lease_seconds: int = 60,
) -> LeaseClaim | None:
    """领取一个 ``queued`` Run，激活 attempt 并签发 fencing。

    PG 生产路径：``list_claimable_jobs`` 对 ``classroom_run_job`` 使用
    ``FOR UPDATE SKIP LOCKED``（见 ``PgClassroomV2UnitOfWork``）。
    """
    jobs = uow.list_claimable_jobs(limit=1)
    if not jobs:
        return None
    job = jobs[0]
    run = uow.lock_run(job.run_id)
    if run is None or run.status in _TERMINAL:
        job.status = "done"
        uow.save_job(job)
        uow.commit()
        return None
    assert_v2_writes_allowed(run.owner_user_id, surface="run")
    if job.status == "running":
        if job.side_effect_dispatched:
            job.status = "reconciling"
            run.status = "reconciling"
            uow.save_job(job)
            uow.save_run(run)
            uow.commit()
            return None
        old_attempt = uow.get_attempt(run_id=run.run_id, attempt_no=job.attempt_no)
        if old_attempt is not None:
            old_attempt.status = "interrupted"
            uow.save_attempt(old_attempt)
        job.attempt_no += 1
    attempt_no = job.attempt_no
    attempt = uow.get_attempt(run_id=run.run_id, attempt_no=attempt_no)
    if attempt is None:
        attempt = AttemptRecord(
            attempt_id=f"att_{run.run_id}_{attempt_no}",
            run_id=run.run_id,
            attempt_no=attempt_no,
            status="pending",
            fencing_token=0,
        )

    new_token = job.fencing_token + 1
    lease_until = datetime.now(UTC) + timedelta(seconds=lease_seconds)
    attempt.worker_id = worker_id
    attempt.lease_until = lease_until
    attempt.fencing_token = new_token
    attempt.status = "leased"
    job.status = "running"
    job.worker_id = worker_id
    job.lease_until = lease_until
    job.fencing_token = new_token
    if run.status != "cancel_requested":
        run.status = "running"
    run.active_attempt = attempt_no

    uow.save_attempt(attempt)
    uow.save_job(job)
    uow.save_run(run)
    uow.commit()

    grant = ExecutionGrant(
        run_id=run.run_id,
        attempt_no=attempt_no,
        fencing_token=new_token,
        worker_id=worker_id,
        lease_until=lease_until,
    )
    return LeaseClaim(
        run_id=run.run_id,
        thread_id=run.thread_id,
        attempt_no=attempt_no,
        fencing_token=new_token,
        worker_id=worker_id,
        lease_until=lease_until,
        grant=grant,
    )


def renew_lease(
    uow: ClassroomV2UnitOfWork,
    *,
    run_id: str,
    attempt_no: int,
    worker_id: str,
    fencing_token: int,
    lease_seconds: int = 60,
) -> LeaseClaim:
    """续租：须 worker + fencing 匹配；否则拒绝。"""
    job = uow.lock_job(run_id)
    run = uow.get_run(run_id)
    attempt = uow.get_attempt(run_id=run_id, attempt_no=attempt_no)
    if run is None or attempt is None:
        raise AppError(code="NOT_FOUND", message="run/attempt not found", status_code=404)
    if attempt.worker_id != worker_id:
        raise AppError(
            code="STALE_FENCING",
            message="worker does not own the lease",
            status_code=409,
            details={"worker_id": worker_id},
        )
    if (
        job is None
        or job.worker_id != worker_id
        or job.fencing_token != fencing_token
        or job.status != "running"
    ):
        raise AppError(code="STALE_FENCING", message="job lease no longer owned", status_code=409)
    if attempt.lease_until is None or attempt.lease_until <= datetime.now(UTC):
        raise AppError(code="STALE_FENCING", message="lease expired", status_code=409)
    try:
        assert_fencing_valid(presented=fencing_token, current=attempt.fencing_token)
    except StaleFencingError as exc:
        raise AppError(
            code="STALE_FENCING",
            message="fencing token rejected; write path denied",
            status_code=409,
            details={"presented": exc.presented, "current": exc.current},
        ) from exc

    assert_v2_writes_allowed(run.owner_user_id, surface="run")

    lease_until = datetime.now(UTC) + timedelta(seconds=lease_seconds)
    attempt.lease_until = lease_until
    job.lease_until = lease_until
    uow.save_attempt(attempt)
    uow.save_job(job)
    uow.commit()

    grant = ExecutionGrant(
        run_id=run_id,
        attempt_no=attempt_no,
        fencing_token=fencing_token,
        worker_id=worker_id,
        lease_until=lease_until,
    )
    return LeaseClaim(
        run_id=run_id,
        thread_id=run.thread_id,
        attempt_no=attempt_no,
        fencing_token=fencing_token,
        worker_id=worker_id,
        lease_until=lease_until,
        grant=grant,
    )


def reclaim_interrupted_run_for_new_attempt(
    uow: ClassroomV2UnitOfWork,
    *,
    run_id: str,
    reason: str = "worker_crash",
) -> AttemptRecord:
    """旧 attempt 中止可观察 → 开新 attempt 并回 ``queued`` 供再 claim。

    用于 F1-a／MAP-04 **业务级恢复**证据（claim→再跑）。诚实注：本路径为
    演练可测 reclaim／新 attempt；≠ Compose 真机全量租约扫描／YZ 绿。
    正式取值 ``worker_crash``；禁「只杀即失败」无本步却勾选 MAP-04。
    """
    job = uow.lock_job(run_id)
    run = uow.get_run(run_id)
    if run is None:
        raise AppError(code="NOT_FOUND", message="run not found", status_code=404)
    if run.status in _TERMINAL:
        raise AppError(
            code="CONFLICT_REJECT",
            message="run already terminal; cannot reclaim for new attempt",
            status_code=409,
            details={"status": run.status},
        )

    assert_v2_writes_allowed(run.owner_user_id, surface="run")

    old_no = max(run.active_attempt, 1)
    old_attempt = uow.get_attempt(run_id=run_id, attempt_no=old_no)
    if old_attempt is not None:
        # 租约失效可观察：过期 + interrupted；旧 fencing 保留 → 旧 claim STALE
        old_attempt.status = "interrupted"
        old_attempt.lease_until = datetime.now(UTC) - timedelta(seconds=1)
        uow.save_attempt(old_attempt)

    new_no = old_no + 1
    new_attempt = AttemptRecord(
        attempt_id=f"att_{uuid.uuid4().hex[:16]}",
        run_id=run_id,
        attempt_no=new_no,
        status="pending",
        fencing_token=0,
        graph_thread_id=f"lg_{run_id}_{new_no}",
    )
    run.status = "queued"
    run.active_attempt = new_no
    if job is not None:
        if job.side_effect_dispatched:
            raise AppError(
                code="CONFLICT_REJECT",
                message="dispatched action requires reconciliation",
                status_code=409,
            )
        job.status = "queued"
        job.worker_id = None
        job.lease_until = None
        job.attempt_no = new_no
        uow.save_job(job)
    # 保持 thread.active_run_id，业务仍视为 in-flight 直至终态
    uow.save_attempt(new_attempt)
    uow.save_run(run)
    uow.commit()

    # 结构化可刮取：旧／新 attempt（脱敏 run 前缀由调用方日志补）
    from app.core.logging import get_logger

    get_logger("learningagent.classroom.lease").warning(
        "classroom_v2_reclaim_new_attempt",
        extra={
            "run_id_prefix": str(run_id).strip()[:12],
            "old_attempt_no": old_no,
            "new_attempt_no": new_no,
            "reason": reason,
            "drill_fault_scene": "worker_crash",
            "drill_id": "DRILL-F1-a",
        },
    )
    return new_attempt
