"""Thread 一致性快照（读路径；Memory／未来 PG REPEATABLE READ）。

对齐：契约冻结 §4.1 ``GET .../snapshot``；M8 ``can_send``；重进＝snapshot + after_seq。
"""

from __future__ import annotations

from typing import Any

from app.core.errors import AppError
from app.modules.classroom.application.messages import project_message_views
from app.modules.classroom.application.reply_projection import active_reply_draft
from app.modules.classroom.contracts import (
    ActiveRunSnapshot,
    JournalEventView,
    ThreadSnapshot,
)
from app.modules.classroom.ports import ClassroomV2UnitOfWork, JournalEventRecord, RunRecord

_ACTIVE = frozenset({"queued", "running", "waiting", "recovering", "cancel_requested"})


def _event_view(event: JournalEventRecord) -> JournalEventView:
    return JournalEventView(
        event_id=event.event_id,
        thread_id=event.thread_id,
        seq=event.seq,
        type=event.event_type,
        schema_version=event.schema_version,
        run_id=event.run_id,
        data=dict(event.payload),
    )


def _active_run_snapshot(run: RunRecord) -> ActiveRunSnapshot:
    return ActiveRunSnapshot(
        run_id=run.run_id,
        status=run.status,  # type: ignore[arg-type]
        outcome=run.outcome,  # type: ignore[arg-type]
        original_task_completed=run.original_task_completed,
        task_semantics=run.task_semantics,  # type: ignore[arg-type]
        attempt_no=run.active_attempt,
        cancel_requested=run.status == "cancel_requested",
    )


def build_thread_snapshot(
    uow: ClassroomV2UnitOfWork,
    *,
    owner_user_id: str,
    thread_id: str,
) -> ThreadSnapshot:
    """构建前端 Session Store 所需最小快照字段。"""
    thread = uow.get_thread(thread_id)
    if thread is None or thread.owner_user_id != owner_user_id:
        raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)

    active: ActiveRunSnapshot | None = None
    can_send = True
    can_send_block_reason: str | None = None

    if thread.active_run_id:
        run = uow.get_run(thread.active_run_id)
        if run is not None and run.status in _ACTIVE:
            active = _active_run_snapshot(run)
            can_send = False
            can_send_block_reason = "RUN_IN_FLIGHT"
        elif run is not None and run.status not in _ACTIVE:
            # 脏 active 指针：终态但未清；快照仍报告无 active，可发送
            active = None

    # 近期 journal 尾（便于重进校准；权威水位仍是 last_seq）
    journal = uow.list_journal(thread_id)
    recent = [_event_view(e) for e in journal[-20:]]

    # T05 notices：从已提交 journal 抽取 notice_code（骨架）
    notices: list[dict[str, Any]] = []
    waiting: dict[str, Any] | None = None
    for event in journal:
        code = event.payload.get("notice_code")
        if code:
            notices.append(
                {
                    "seq": event.seq,
                    "notice_code": code,
                    "run_id": event.run_id,
                    "event_type": event.event_type,
                }
            )
        if (
            active is not None
            and event.run_id == active.run_id
            and event.event_type == "approval.requested"
        ):
            waiting = {
                "kind": "approval",
                "approval_id": event.payload.get("approval_id"),
                "action_id": event.payload.get("action_id"),
            }

    # IMP-18c：与 GET .../messages 同源投影（快照内嵌最近若干条）
    runs_by_id: dict[str, RunRecord] = {}
    if thread.active_run_id:
        active_row = uow.get_run(thread.active_run_id)
        if active_row is not None:
            runs_by_id[active_row.run_id] = active_row
    for event in journal:
        rid = event.run_id or event.payload.get("run_id")
        if isinstance(rid, str) and rid not in runs_by_id:
            row = uow.get_run(rid)
            if row is not None:
                runs_by_id[rid] = row
    message_views = project_message_views(journal, runs_by_id=runs_by_id)
    messages = [m.model_dump(mode="json") for m in message_views[-50:]]

    return ThreadSnapshot(
        thread_id=thread.thread_id,
        goal_id=thread.goal_id,
        curriculum_version=thread.curriculum_version,
        business_version=thread.business_version,
        last_seq=thread.event_head,
        can_send=can_send,
        can_send_block_reason=can_send_block_reason,
        active_run=active,
        messages=messages,
        notices=notices,
        draft=(
            active_reply_draft(
                journal,
                run_id=active.run_id,
                attempt_no=active.attempt_no,
            )
            if active is not None
            else None
        ),
        waiting=waiting,
        recent_events=recent,
    )


def list_journal_after_seq(
    uow: ClassroomV2UnitOfWork,
    *,
    owner_user_id: str,
    thread_id: str,
    after_seq: int = 0,
    limit: int = 100,
) -> tuple[int, list[JournalEventView]]:
    """按 seq 游标增量拉取已提交 journal（polling 伴侣；SSE 同源）。"""
    thread = uow.get_thread(thread_id)
    if thread is None or thread.owner_user_id != owner_user_id:
        raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)
    if after_seq < 0:
        raise AppError(
            code="VALIDATION_ERROR",
            message="after_seq must be >= 0",
            status_code=400,
            details={"after_seq": after_seq},
        )
    if limit < 1 or limit > 500:
        raise AppError(
            code="VALIDATION_ERROR",
            message="limit must be in 1..500",
            status_code=400,
            details={"limit": limit},
        )

    if hasattr(uow, "list_journal_after"):
        events = uow.list_journal_after(thread_id, after_seq=after_seq, limit=limit)
    else:
        events = [
            e for e in uow.list_journal(thread_id) if e.seq > after_seq
        ][:limit]
    return thread.event_head, [_event_view(e) for e in events]
