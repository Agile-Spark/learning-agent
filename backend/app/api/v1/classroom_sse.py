"""Classroom SSE formatting and stream (T4.3).

Process-local only: durable events come from ThreadStore after append
(ADR-008). Not multi-instance safe — Redis fan-out is out of scope.
"""

from __future__ import annotations

import asyncio
import json
import queue
import secrets
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from starlette.requests import Request

from app.core.classroom import ThreadStore
from app.domain.classroom.models import LearningEvent, utc_now

SSE_HEARTBEAT_SECONDS = 15.0
SSE_POLL_SECONDS = 0.5
# When set (tests), end the live loop after this many seconds so TestClient
# can finish without waiting on an infinite ASGI stream.
SSE_TEST_MAX_LIVE_SECONDS: float | None = None


def _iso_z(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def resolve_last_event_id(
    *,
    header: str | None,
    query: str | None,
    known_ids: list[str],
) -> str | None:
    """Pick a valid Last-Event-ID from Header and/or Query.

    Preference: Header if it is known; else Query if known; else the first
    non-empty candidate (unknown → full replay via list_events_after).
    """
    known = set(known_ids)
    header_val = (header or "").strip() or None
    query_val = (query or "").strip() or None
    if header_val and header_val in known:
        return header_val
    if query_val and query_val in known:
        return query_val
    return header_val or query_val


def learning_event_to_sse_payload(event: LearningEvent) -> dict[str, Any]:
    return {
        "event_id": event.id,
        "thread_id": event.thread_id,
        "occurred_at": _iso_z(event.created_at),
        "type": event.event_type,
        "data": dict(event.payload),
    }


def format_sse(event_type: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event_type}\ndata: {body}\n\n"


def format_sse_comment(text: str = "ping") -> str:
    return f": {text}\n\n"


def snapshot_hint_payload(thread_id: str) -> dict[str, Any]:
    return {
        "event_id": f"hint_{secrets.token_urlsafe(8)}",
        "thread_id": thread_id,
        "occurred_at": _iso_z(utc_now()),
        "type": "snapshot_hint",
        "data": {
            "suggest": f"GET /api/v1/classroom/threads/{thread_id}",
            "reason": "calibrate_with_rest_snapshot",
        },
    }


async def iter_classroom_sse(
    store: ThreadStore,
    thread_id: str,
    *,
    last_event_id: str | None,
    request: Request | None = None,
    heartbeat_seconds: float = SSE_HEARTBEAT_SECONDS,
    poll_seconds: float = SSE_POLL_SECONDS,
    max_live_seconds: float | None = None,
) -> AsyncIterator[str]:
    """Yield SSE frames: snapshot_hint → replay → live durable events + heartbeat.

    Live delivery uses in-process pub/sub after ThreadStore.append_event.
    A short poll of the store tail covers races between subscribe and append.
    """
    yield format_sse("snapshot_hint", snapshot_hint_payload(thread_id))

    seen: set[str] = set()
    for event in store.list_events_after(thread_id, last_event_id):
        seen.add(event.id)
        yield format_sse(event.event_type, learning_event_to_sse_payload(event))

    cursor = last_event_id
    if seen:
        ordered = store.list_events_after(thread_id, last_event_id)
        if ordered:
            cursor = ordered[-1].id

    live_limit = (
        max_live_seconds
        if max_live_seconds is not None
        else SSE_TEST_MAX_LIVE_SECONDS
    )
    live_deadline = (
        time.monotonic() + live_limit if live_limit is not None else None
    )

    waiter = store.subscribe(thread_id)
    last_heartbeat = time.monotonic()
    try:
        while True:
            if request is not None and await request.is_disconnected():
                break
            if live_deadline is not None and time.monotonic() >= live_deadline:
                break

            queued = await _queue_get(waiter, poll_seconds)

            if queued is not None and queued.id not in seen:
                seen.add(queued.id)
                cursor = queued.id
                yield format_sse(
                    queued.event_type, learning_event_to_sse_payload(queued)
                )

            for missed in store.list_events_after(thread_id, cursor):
                if missed.id in seen:
                    continue
                seen.add(missed.id)
                cursor = missed.id
                yield format_sse(
                    missed.event_type, learning_event_to_sse_payload(missed)
                )

            now = time.monotonic()
            if now - last_heartbeat >= heartbeat_seconds:
                last_heartbeat = now
                yield format_sse_comment("ping")
    finally:
        store.unsubscribe(thread_id, waiter)


async def _queue_get(
    waiter: queue.Queue[LearningEvent], timeout: float
) -> LearningEvent | None:
    try:
        return await asyncio.to_thread(waiter.get, True, timeout)
    except queue.Empty:
        return None
