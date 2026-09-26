"""历史消息投影（契约冻结 §4.1 ``GET .../messages``）。

自已提交 journal／权威事件投影；**禁止**启动模型或触发新 Run。
"""

from __future__ import annotations

from typing import Any

from app.core.errors import AppError
from app.modules.classroom.contracts import MessagesPage, MessageView
from app.modules.classroom.ports import ClassroomV2UnitOfWork, JournalEventRecord

# 公共 message.* 事件（契约 §4.2）
_MESSAGE_EVENT_PREFIX = "message."
# 骨架期尚未写 message.* 时，自 Run 生命周期派生可读投影
_DERIVED_USER_EVENTS = frozenset({"run.accepted"})
_DERIVED_ASSISTANT_EVENTS = frozenset({"run.completed", "run.failed"})


def _text_from_input(payload: dict[str, Any]) -> str | None:
    raw_input = payload.get("input")
    if isinstance(raw_input, dict):
        text = raw_input.get("text")
        if isinstance(text, str) and text.strip():
            return text
        # 无 text 时用紧凑 JSON 以外的可读占位，避免空消息
        if raw_input:
            return None
    if isinstance(raw_input, str) and raw_input.strip():
        return raw_input
    return None


def project_message_views(
    events: list[JournalEventRecord],
    *,
    runs_by_id: dict[str, Any] | None = None,
) -> list[MessageView]:
    """将 journal 事件投影为消息列表（按 seq 升序）。

    ``runs_by_id``：可选 Run 权威表，用于自 ``run.accepted`` 补全用户 input 文本
    （journal payload 刻意不回灌全文时可回退 fixed_input）。
    """
    runs = runs_by_id or {}
    out: list[MessageView] = []
    for event in events:
        et = event.event_type
        payload = dict(event.payload)

        if et.startswith(_MESSAGE_EVENT_PREFIX):
            if et in {
                "message.started",
                "message.part.delta",
                "message.aborted",
                "message.draft.reset",
            }:
                continue
            role_raw = payload.get("role")
            role: str | None = role_raw if isinstance(role_raw, str) else None
            if role is None:
                if et in {"message.accepted"}:
                    role = "user"
                elif et in {"message.committed", "message.started", "message.part.delta"}:
                    role = "assistant"
            content = payload.get("content") or payload.get("text")
            if not isinstance(content, str):
                content = None
            parts = payload.get("parts")
            if not isinstance(parts, list):
                parts = []
            out.append(
                MessageView(
                    seq=event.seq,
                    event_id=event.event_id,
                    type=et,
                    role=role,  # type: ignore[arg-type]
                    run_id=event.run_id,
                    content=content,
                    parts=parts,
                    data=payload,
                )
            )
            continue

        if et in _DERIVED_USER_EVENTS:
            intent = payload.get("intent")
            if intent not in {"user_turn", "request_help"}:
                continue
            content = _text_from_input(payload)
            run_id = event.run_id or payload.get("run_id")
            if content is None and isinstance(run_id, str):
                run = runs.get(run_id)
                if run is not None:
                    fixed = getattr(run, "fixed_input", None) or {}
                    if isinstance(fixed, dict):
                        content = _text_from_input(fixed)
            out.append(
                MessageView(
                    seq=event.seq,
                    event_id=event.event_id,
                    type="message.accepted",
                    role="user",
                    run_id=run_id if isinstance(run_id, str) else None,
                    content=content,
                    parts=[],
                    data={
                        "derived_from": et,
                        "intent": intent,
                        "task_semantics": payload.get("task_semantics"),
                    },
                )
            )
            continue

        if et in _DERIVED_ASSISTANT_EVENTS:
            message = payload.get("message")
            if not isinstance(message, str) or not message.strip():
                continue
            out.append(
                MessageView(
                    seq=event.seq,
                    event_id=event.event_id,
                    type="message.committed",
                    role="assistant",
                    run_id=event.run_id or payload.get("run_id"),
                    content=message,
                    parts=[],
                    data={
                        "derived_from": et,
                        "outcome": payload.get("outcome"),
                        "notice_code": payload.get("notice_code"),
                    },
                )
            )
            continue

    out.sort(key=lambda m: m.seq)
    return out


def list_messages_page(
    uow: ClassroomV2UnitOfWork,
    *,
    owner_user_id: str,
    thread_id: str,
    before_seq: int | None = None,
    limit: int = 50,
) -> MessagesPage:
    """``before_seq`` 游标：返回 seq < before_seq 的最近 ``limit`` 条（升序）。

    ``before_seq`` 缺省 → ``event_head + 1``（含最新）。不启模型。
    """
    thread = uow.get_thread(thread_id)
    if thread is None or thread.owner_user_id != owner_user_id:
        raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)
    if limit < 1 or limit > 500:
        raise AppError(
            code="VALIDATION_ERROR",
            message="limit must be in 1..500",
            status_code=400,
            details={"limit": limit},
        )
    cursor = before_seq if before_seq is not None else thread.event_head + 1
    if cursor < 1:
        raise AppError(
            code="VALIDATION_ERROR",
            message="before_seq must be >= 1",
            status_code=400,
            details={"before_seq": cursor},
        )

    journal = uow.list_journal(thread_id)
    runs_by_id: dict[str, Any] = {}
    for event in journal:
        rid = event.run_id or event.payload.get("run_id")
        if isinstance(rid, str) and rid not in runs_by_id:
            run = uow.get_run(rid)
            if run is not None:
                runs_by_id[rid] = run
    all_msgs = project_message_views(journal, runs_by_id=runs_by_id)
    filtered = [m for m in all_msgs if m.seq < cursor]
    has_more = len(filtered) > limit
    page = filtered[-limit:] if has_more else filtered
    return MessagesPage(
        thread_id=thread_id,
        last_seq=thread.event_head,
        before_seq=cursor,
        has_more=has_more,
        messages=page,
    )
