"""Run 取消写路径：登记 ``cancel_requested``（≠ 已停止）／queued 直达 ``cancelled``。

对齐：契约冻结 §4.1 ``POST /runs/{run_id}/cancel``；方案 A 状态机；
fencing 意识：终态提交与取消同 Run 行 CAS，Worker 写终态须再读 status。
"""

from __future__ import annotations

import uuid
from typing import Any

from app.core.errors import AppError
from app.modules.classroom.application.deletion_barrier import assert_v2_writes_allowed
from app.modules.classroom.contracts import CancelRunResult
from app.modules.classroom.ports import ClassroomV2UnitOfWork, JournalEventRecord

_ACTIVE = frozenset({"queued", "running", "waiting", "recovering", "cancel_requested"})
_TERMINAL = frozenset({"succeeded", "failed", "cancelled"})


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def request_cancel(
    uow: ClassroomV2UnitOfWork,
    *,
    owner_user_id: str,
    run_id: str,
    idempotency_key: str,
) -> CancelRunResult:
    """持久取消请求。

    - ``queued``（尚无 worker 租约）：同 UoW 直达 ``cancelled`` + ``run.cancelled``。
    - ``running``／``waiting``／``recovering``：写 ``cancel_requested`` +
      ``run.cancellation.requested``；**不得**被 UI 当作已停止。
    - 已 ``cancel_requested``／``cancelled``：幂等回放。
    - 已成功／失败终态：``CONFLICT_REJECT``。

    本路径为用户命令面，不要求 fencing token；Worker 终态写路径须再校验
    fencing，且若已见 ``cancel_requested`` 则取消胜出（见 ``finalize_run_from_graph``）。
    """
    if not idempotency_key or not idempotency_key.strip():
        raise AppError(
            code="VALIDATION_ERROR",
            message="Idempotency-Key must be a non-empty string",
            status_code=400,
            details={"header": "Idempotency-Key"},
        )

    run = uow.get_run(run_id)
    if run is not None:
        uow.lock_job(run_id)
        uow.lock_thread(run.thread_id)
        run = uow.lock_run(run_id)
    if run is None or run.owner_user_id != owner_user_id:
        raise AppError(code="NOT_FOUND", message="Run not found", status_code=404)

    if run.status == "cancelled":
        return CancelRunResult(
            run_id=run.run_id,
            thread_id=run.thread_id,
            status="cancelled",
            cancel_requested=False,
            replayed=True,
        )
    if run.status == "cancel_requested":
        return CancelRunResult(
            run_id=run.run_id,
            thread_id=run.thread_id,
            status="cancel_requested",
            cancel_requested=True,
            replayed=True,
        )
    if run.status in _TERMINAL:
        raise AppError(
            code="CONFLICT_REJECT",
            message="run already terminal; cancel not applicable",
            status_code=409,
            details={"status": run.status},
        )
    if run.status not in _ACTIVE:
        raise AppError(
            code="CONFLICT_REJECT",
            message=f"cannot cancel run in status={run.status!r}",
            status_code=409,
            details={"status": run.status},
        )

    assert_v2_writes_allowed(owner_user_id, surface="journal")

    thread = uow.get_thread(run.thread_id)
    if thread is None or thread.owner_user_id != owner_user_id:
        raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)

    # queued 且尚未被 claim：直接 cancelled（无 fencing 持有者可争）
    if run.status == "queued":
        return _finalize_queued_cancel(uow, run=run, thread_id=run.thread_id)

    # 已执行中：仅登记 cancel_requested；Worker 须在终态 CAS 时再读
    run.status = "cancel_requested"
    seq = uow.next_journal_seq(run.thread_id)
    event = JournalEventRecord(
        event_id=_new_id("evt"),
        thread_id=run.thread_id,
        seq=seq,
        event_type="run.cancellation.requested",
        payload={
            "run_id": run.run_id,
            "attempt_no": run.active_attempt,
            "status": "cancel_requested",
            "note": "cancel_requested_is_not_stopped",
        },
        run_id=run.run_id,
        schema_version=1,
    )
    thread.event_head = seq
    # active_run_id 保持：Composer 仍锁定（M8）；直至 Worker 落 cancelled
    uow.save_run(run)
    uow.append_journal(event)
    uow.append_outbox(event_id=event.event_id, run_id=run.run_id, event_type=event.event_type)
    uow.save_thread(thread)
    uow.commit()

    return CancelRunResult(
        run_id=run.run_id,
        thread_id=run.thread_id,
        status="cancel_requested",
        cancel_requested=True,
        replayed=False,
    )


def _finalize_queued_cancel(
    uow: ClassroomV2UnitOfWork,
    *,
    run: Any,
    thread_id: str,
) -> CancelRunResult:
    run.status = "cancelled"
    run.outcome = "cancelled"
    run.original_task_completed = False
    seq = uow.next_journal_seq(thread_id)
    event = JournalEventRecord(
        event_id=_new_id("evt"),
        thread_id=thread_id,
        seq=seq,
        event_type="run.cancelled",
        payload={
            "run_id": run.run_id,
            "attempt_no": run.active_attempt,
            "status": "cancelled",
            "outcome": "cancelled",
            "original_task_completed": False,
            "reason": "cancel_while_queued",
        },
        run_id=run.run_id,
        schema_version=1,
    )
    thread = uow.get_thread(thread_id)
    if thread is not None:
        thread.event_head = seq
        if thread.active_run_id == run.run_id:
            thread.active_run_id = None
        uow.save_thread(thread)
    uow.save_run(run)
    job = uow.lock_job(run.run_id)
    if job is not None:
        job.status = "done"
        uow.save_job(job)
    uow.append_journal(event)
    uow.append_outbox(event_id=event.event_id, run_id=run.run_id, event_type=event.event_type)
    uow.commit()
    return CancelRunResult(
        run_id=run.run_id,
        thread_id=thread_id,
        status="cancelled",
        cancel_requested=False,
        replayed=False,
    )
