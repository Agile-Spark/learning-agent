"""Classroom routes (T0.2 OpenAPI stubs)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header, Query
from fastapi.responses import Response

from app.api.v1.schemas import ClassroomThreadResponse
from app.core.errors import OPENAPI_ERROR_RESPONSES, not_implemented

router = APIRouter(tags=["classroom"])

LastEventIdHeader = Annotated[
    str | None,
    Header(
        alias="Last-Event-ID",
        description="SSE resume cursor (monotonic event_id string).",
    ),
]


@router.get(
    "/classroom/threads/{thread_id}",
    response_model=ClassroomThreadResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Classroom thread snapshot",
    description=(
        "REST snapshot of phase, current node, and recent events. "
        "Voice turns are out of P0 (北辰); text + explicit help only."
    ),
)
def get_classroom_thread(thread_id: str) -> ClassroomThreadResponse:
    _ = thread_id
    raise not_implemented("GET /classroom/threads/{thread_id}")


@router.get(
    "/classroom/threads/{thread_id}/events",
    response_class=Response,
    responses={
        200: {
            "description": (
                "Server-Sent Events stream (`text/event-stream`). "
                "Event types: snapshot_hint, token_delta, assistant_message, "
                "phase_changed, mastery_updated, sandbox_run_updated, error. "
                "Same auth subject as REST; do not use long-lived query tokens. "
                "Help (求助) is a hard product rule: next teaching action must be "
                "讲解档 after explicit help."
            ),
            "content": {
                "text/event-stream": {
                    "schema": {
                        "type": "string",
                        "example": (
                            "event: assistant_message\n"
                            'data: {"event_id":"1","thread_id":"thr_1",'
                            '"type":"assistant_message","data":{}}\n\n'
                        ),
                    }
                }
            },
        },
        **OPENAPI_ERROR_RESPONSES,
    },
    summary="Subscribe to classroom SSE events",
)
def subscribe_classroom_events(
    thread_id: str,
    last_event_id: Annotated[
        str | None,
        Query(
            alias="Last-Event-ID",
            description="Optional resume cursor (also accepted as Last-Event-ID header).",
        ),
    ] = None,
    last_event_id_header: LastEventIdHeader = None,
) -> Any:
    """OpenAPI documents text/event-stream; runtime is a 501 stub in T0.2."""
    _ = (thread_id, last_event_id, last_event_id_header)
    raise not_implemented("GET /classroom/threads/{thread_id}/events")
