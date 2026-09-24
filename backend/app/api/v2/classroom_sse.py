"""Classroom v2 SSE：读已提交 journal；断开 ≠ 取消。

契约：``GET /threads/{id}/events?after_seq=``／``Last-Event-ID``。
先落库后读出；heartbeat 不推进 seq；可丢通知 → 客户端用 journal／snapshot 补读。
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from starlette.requests import Request

from app.adapters.redis.notify import wait_classroom_wake
from app.core.redis_fault import is_notify_fault_active
from app.modules.classroom.contracts import JournalEventView
from app.modules.classroom.public import ClassroomV2Facade
from app.modules.identity.public import SessionAuthenticator

SSE_HEARTBEAT_SECONDS = 15.0
SSE_POLL_SECONDS = 0.5
# 单测可设短上限，避免 TestClient 挂死
SSE_TEST_MAX_LIVE_SECONDS: float | None = None


def _iso_z() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def format_sse(event_type: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    event_id = payload.get("event_id") or payload.get("seq")
    lines = [f"event: {event_type}", f"data: {body}"]
    if event_id is not None:
        lines.insert(0, f"id: {event_id}")
    return "\n".join(lines) + "\n\n"


def format_sse_comment(text: str = "ping") -> str:
    return f": {text}\n\n"


def journal_event_to_sse(event: JournalEventView) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "thread_id": event.thread_id,
        "seq": event.seq,
        "occurred_at": _iso_z(),
        "type": event.type,
        "schema_version": event.schema_version,
        "run_id": event.run_id,
        "data": dict(event.data),
    }


def snapshot_hint_payload(thread_id: str) -> dict[str, Any]:
    return {
        "event_id": f"hint_{thread_id}",
        "thread_id": thread_id,
        "seq": 0,
        "occurred_at": _iso_z(),
        "type": "snapshot_hint",
        "data": {
            "suggest": f"GET /api/v2/classroom/threads/{thread_id}/snapshot",
            "reason": "calibrate_with_rest_snapshot",
            "note": "sse_disconnect_does_not_cancel",
        },
    }


def resolve_after_seq(
    *,
    after_seq: int | None,
    last_event_id_header: str | None,
    last_event_id_query: str | None,
) -> int:
    """解析游标：显式 ``after_seq`` 优先；否则尝试 Last-Event-ID 中的数字 seq。"""
    if after_seq is not None and after_seq >= 0:
        return after_seq
    for raw in (last_event_id_header, last_event_id_query):
        if raw is None:
            continue
        text = raw.strip()
        if text.isdigit():
            return int(text)
        # id: evt_xxx — 无法还原 seq 时从 0 全量（客户端应再校准 snapshot）
    return 0


async def iter_classroom_v2_sse(
    facade: ClassroomV2Facade,
    *,
    owner_user_id: str,
    thread_id: str,
    after_seq: int,
    request: Request | None = None,
    session_id: str | None = None,
    heartbeat_seconds: float = SSE_HEARTBEAT_SECONDS,
    poll_seconds: float = SSE_POLL_SECONDS,
    max_live_seconds: float | None = None,
) -> AsyncIterator[str]:
    """snapshot_hint → 按 after_seq 回放 → notify 唤醒或 journal 补读 + heartbeat。

    N 通道（``redis_notify``）可丢：失败／演练 F2a 时仍 **PG／Memory journal 补读**；
    不断 session、不因 N 单独 not-ready。禁止用停整 Redis 冒充本路径。
    """
    def session_active() -> bool:
        if session_id is None:
            return True
        principal = SessionAuthenticator().resolve(session_id)
        return principal is not None and principal.user_id == owner_user_id

    if not session_active():
        return
    yield format_sse("snapshot_hint", snapshot_hint_payload(thread_id))

    cursor = after_seq
    page = facade.list_journal_page(
        owner_user_id=owner_user_id,
        thread_id=thread_id,
        after_seq=cursor,
        limit=500,
    )
    for event in page.events:
        if not session_active():
            return
        yield format_sse(event.type, journal_event_to_sse(event))
        cursor = max(cursor, event.seq)

    # IMP-17b／DRILL-F3：活跃 Run 上强制 SSE 断流（关页等价）。
    # **禁止**在此调用 cancel；Run 权威继续；重进靠 snapshot＋after_seq。
    from app.core.drill_fault import force_sse_disconnect_if_active

    if force_sse_disconnect_if_active(thread_id=thread_id, after_seq=cursor):
        return

    live_limit = (
        max_live_seconds
        if max_live_seconds is not None
        else SSE_TEST_MAX_LIVE_SECONDS
    )
    started = time.monotonic()
    last_heartbeat = started

    while True:
        if not session_active():
            return
        if request is not None and await request.is_disconnected():
            return
        if live_limit is not None and (time.monotonic() - started) >= live_limit:
            return

        # Prefer notify wake; on miss (incl. F2a drill) fall through to journal poll.
        if is_notify_fault_active():
            # Record N miss once inside wait; sleep to avoid busy-loop (Redis still up).
            await asyncio.to_thread(
                wait_classroom_wake,
                thread_id,
                timeout=0.0,
            )
            await asyncio.sleep(poll_seconds)
        else:
            await asyncio.to_thread(
                wait_classroom_wake,
                thread_id,
                timeout=poll_seconds,
            )

        page = facade.list_journal_page(
            owner_user_id=owner_user_id,
            thread_id=thread_id,
            after_seq=cursor,
            limit=100,
        )
        for event in page.events:
            if not session_active():
                return
            yield format_sse(event.type, journal_event_to_sse(event))
            cursor = max(cursor, event.seq)
            last_heartbeat = time.monotonic()

        now = time.monotonic()
        if now - last_heartbeat >= heartbeat_seconds:
            if not session_active():
                return
            yield format_sse_comment("ping")
            last_heartbeat = now
