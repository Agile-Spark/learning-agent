"""领取后执行：run.started → 调图（外）→ journal + Run 终态（同 UoW／fencing）。

事务边界：LLM／图调用在 Application 事务外；落库写路径须持有效 fencing。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from app.core.errors import AppError
from app.modules.classroom.application.deletion_barrier import assert_v2_writes_allowed
from app.modules.classroom.ports import (
    AttemptRecord,
    ClassroomV2UnitOfWork,
    JournalEventRecord,
    RunRecord,
)
from app.modules.classroom.ports.teach_graph import TeachGraphResult
from app.runtime.execution.lease import LeaseClaim, StaleFencingError, assert_fencing_valid

_TERMINAL = frozenset({"succeeded", "failed", "cancelled"})


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _require_fencing(
    uow: ClassroomV2UnitOfWork,
    *,
    claim: LeaseClaim,
) -> tuple[RunRecord, AttemptRecord]:
    job = uow.lock_job(claim.run_id)
    uow.lock_thread(claim.thread_id)
    run = uow.lock_run(claim.run_id)
    attempt = uow.get_attempt(run_id=claim.run_id, attempt_no=claim.attempt_no)
    if run is None or attempt is None:
        raise AppError(code="NOT_FOUND", message="run/attempt not found", status_code=404)
    if run.status in _TERMINAL:
        raise AppError(code="CONFLICT_REJECT", message="run already terminal", status_code=409)
    if attempt.worker_id != claim.worker_id:
        raise AppError(
            code="STALE_FENCING",
            message="worker does not own the lease",
            status_code=409,
            details={"worker_id": claim.worker_id},
        )
    if (
        job is None
        or job.status != "running"
        or job.worker_id != claim.worker_id
        or job.attempt_no != claim.attempt_no
        or job.fencing_token != claim.fencing_token
        or job.lease_until is None
        or job.lease_until <= datetime.now(UTC)
    ):
        raise AppError(code="STALE_FENCING", message="job lease is stale", status_code=409)
    try:
        assert_fencing_valid(
            presented=claim.fencing_token,
            current=attempt.fencing_token,
        )
    except StaleFencingError as exc:
        raise AppError(
            code="STALE_FENCING",
            message="fencing token rejected; write path denied",
            status_code=409,
            details={"presented": exc.presented, "current": exc.current},
        ) from exc
    return run, attempt


def mark_run_started(
    uow: ClassroomV2UnitOfWork,
    *,
    claim: LeaseClaim,
) -> JournalEventRecord:
    """写 ``run.started``；须持有效 fencing。"""
    run, attempt = _require_fencing(uow, claim=claim)
    assert_v2_writes_allowed(run.owner_user_id, surface="journal")
    if run.status in _TERMINAL:
        raise AppError(
            code="CONFLICT_REJECT",
            message="run already terminal",
            status_code=409,
            details={"status": run.status},
        )
    # 取消已登记：禁止覆盖为 running；由 finalize CAS 落 cancelled
    if run.status == "cancel_requested":
        raise AppError(
            code="CONFLICT_REJECT",
            message="run cancel_requested; refuse started overwrite",
            status_code=409,
            details={"status": run.status},
        )

    attempt.status = "running"
    run.status = "running"
    # IMP-16b／DRILL-F10：started journal 写路径失败 → 中止裸片段续发。
    from app.core.drill_fault import raise_if_journal_write_fault

    raise_if_journal_write_fault(
        run_id=claim.run_id,
        attempt_no=claim.attempt_no,
    )
    seq = uow.next_journal_seq(claim.thread_id)
    event = JournalEventRecord(
        event_id=_new_id("evt"),
        thread_id=claim.thread_id,
        seq=seq,
        event_type="run.started",
        payload={
            "run_id": claim.run_id,
            "attempt_no": claim.attempt_no,
            "fencing_token": claim.fencing_token,
            "worker_id": claim.worker_id,
        },
        run_id=claim.run_id,
        schema_version=1,
    )
    thread = uow.get_thread(claim.thread_id)
    if thread is not None:
        thread.event_head = seq
        uow.save_thread(thread)
    uow.save_run(run)
    uow.save_attempt(attempt)
    uow.append_journal(event)
    uow.append_outbox(event_id=event.event_id, run_id=claim.run_id, event_type=event.event_type)
    uow.commit()
    return event


def finalize_run_from_graph(
    uow: ClassroomV2UnitOfWork,
    *,
    claim: LeaseClaim,
    result: TeachGraphResult,
) -> JournalEventRecord:
    """按图结果写终态 journal + Run／attempt；清空 thread.active_run_id。

    Fencing + 取消 CAS：持有效 fencing 后方可写；若已见 ``cancel_requested``，
    取消胜出（写 ``cancelled``），禁止再提交 succeeded／limited 教学终态。
    """
    run, attempt = _require_fencing(uow, claim=claim)
    assert_v2_writes_allowed(run.owner_user_id, surface="journal")
    if run.status in _TERMINAL:
        raise AppError(
            code="CONFLICT_REJECT",
            message="run already terminal",
            status_code=409,
            details={"status": run.status},
        )

    cancel_wins = run.status == "cancel_requested"
    # IMP-17b／DRILL-F12：首读后插入竞态窗再读；cancel×完成唯一终态。
    # 不削弱 fencing；窗内可登记 cancel_requested（测钩）后 CAS 取消胜出。
    from app.core.drill_fault import (
        is_stop_race_fault_active,
        refresh_run_after_stop_race_window,
    )

    if is_stop_race_fault_active():
        refreshed = refresh_run_after_stop_race_window(
            uow.get_run,
            run_id=claim.run_id,
        )
        if refreshed is None:
            raise AppError(
                code="NOT_FOUND",
                message="run missing during stop_race window",
                status_code=404,
            )
        run = refreshed
        if run.status in _TERMINAL:
            raise AppError(
                code="CONFLICT_REJECT",
                message="run already terminal after stop_race window",
                status_code=409,
                details={"status": run.status},
            )
        cancel_wins = run.status == "cancel_requested"

    if cancel_wins:
        terminal_status = "cancelled"
        outcome: str | None = "cancelled"
        original_done = False
        event_type = "run.cancelled"
        attempt.status = "cancelled"
    else:
        terminal_status = result.terminal_status
        outcome = result.outcome
        original_done = result.original_task_completed
        event_type = result.event_type
        attempt.status = (
            "succeeded" if result.terminal_status == "succeeded" else "failed"
        )

    run.status = terminal_status
    run.outcome = outcome
    run.original_task_completed = original_done

    payload: dict[str, Any] = {
        "run_id": claim.run_id,
        "attempt_no": claim.attempt_no,
        "status": terminal_status,
        "outcome": outcome,
        "original_task_completed": original_done,
    }
    if cancel_wins:
        payload["reason"] = "cancel_requested_won_cas"
        if is_stop_race_fault_active():
            payload["drill_fault_scene"] = "stop_race"
            payload["drill_id"] = "DRILL-F12"
    elif result.notice_code:
        payload["notice_code"] = result.notice_code
    if not cancel_wins and result.message:
        payload["message"] = result.message
    if not cancel_wins and result.extras:
        payload["extras"] = result.extras

    # IMP-16b／DRILL-F10：终态 journal 写失败 → 禁把失败后碎片写入权威。
    from app.core.drill_fault import raise_if_journal_write_fault

    raise_if_journal_write_fault(
        run_id=claim.run_id,
        attempt_no=claim.attempt_no,
    )
    seq = uow.next_journal_seq(claim.thread_id)
    event = JournalEventRecord(
        event_id=_new_id("evt"),
        thread_id=claim.thread_id,
        seq=seq,
        event_type=event_type,
        payload=payload,
        run_id=claim.run_id,
        schema_version=1,
    )
    thread = uow.get_thread(claim.thread_id)
    if thread is not None:
        thread.event_head = seq
        if thread.active_run_id == claim.run_id:
            thread.active_run_id = None
        uow.save_thread(thread)

    uow.save_run(run)
    uow.save_attempt(attempt)
    job = uow.lock_job(claim.run_id)
    if job is not None:
        job.status = "done"
        job.lease_until = None
        uow.save_job(job)
    uow.append_journal(event)
    uow.append_outbox(event_id=event.event_id, run_id=claim.run_id, event_type=event.event_type)
    uow.commit()
    return event
