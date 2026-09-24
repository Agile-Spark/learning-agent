"""Journal 追加（须在持有有效 fencing 的写路径上调用）。"""

from __future__ import annotations

import uuid
from typing import Any

from app.core.errors import AppError
from app.modules.classroom.application.deletion_barrier import assert_v2_writes_allowed
from app.modules.classroom.ports import ClassroomV2UnitOfWork, JournalEventRecord
from app.runtime.execution.lease import StaleFencingError, assert_fencing_valid


def append_journal_event(
    uow: ClassroomV2UnitOfWork,
    *,
    thread_id: str,
    event_type: str,
    payload: dict[str, Any],
    run_id: str | None = None,
    expected_fencing_token: int | None = None,
    attempt_no: int | None = None,
) -> JournalEventRecord:
    """追加公共事件；若提供 fencing 则校验当前 active attempt。

    seq 单调：由 ``next_journal_seq`` 在同一 UoW 内分配。
    """
    thread_for_owner = uow.get_thread(thread_id)
    if thread_for_owner is not None:
        assert_v2_writes_allowed(thread_for_owner.owner_user_id, surface="journal")

    if expected_fencing_token is not None:
        if run_id is None or attempt_no is None:
            raise AppError(
                code="VALIDATION_ERROR",
                message="fencing write requires run_id and attempt_no",
                status_code=400,
            )
        attempt = uow.get_attempt(run_id=run_id, attempt_no=attempt_no)
        if attempt is None:
            raise AppError(
                code="CONFLICT_REJECT",
                message="attempt not found for fencing check",
                status_code=409,
            )
        job = uow.get_job(run_id)
        from datetime import UTC, datetime

        if (
            job is None
            or job.status != "running"
            or job.attempt_no != attempt_no
            or job.fencing_token != expected_fencing_token
            or job.lease_until is None
            or job.lease_until <= datetime.now(UTC)
        ):
            raise AppError(code="STALE_FENCING", message="job lease is stale", status_code=409)
        try:
            assert_fencing_valid(
                presented=expected_fencing_token,
                current=attempt.fencing_token,
            )
        except StaleFencingError as exc:
            raise AppError(
                code="STALE_FENCING",
                message="fencing token rejected; write path denied",
                status_code=409,
                details={"presented": exc.presented, "current": exc.current},
            ) from exc

    # IMP-16b／DRILL-F10：写路径注入（append／flush 前）；禁仅内存缓冲冒充写失败。
    from app.core.drill_fault import raise_if_journal_write_fault

    raise_if_journal_write_fault(run_id=run_id, attempt_no=attempt_no)

    seq = uow.next_journal_seq(thread_id)
    event = JournalEventRecord(
        event_id=f"evt_{uuid.uuid4().hex[:16]}",
        thread_id=thread_id,
        seq=seq,
        event_type=event_type,
        payload=payload,
        run_id=run_id,
        schema_version=1,
    )
    thread = uow.get_thread(thread_id)
    if thread is not None:
        thread.event_head = seq
        uow.save_thread(thread)
    uow.append_journal(event)
    uow.commit()
    return event
