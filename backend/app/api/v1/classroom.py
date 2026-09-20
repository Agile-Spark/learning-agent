"""Classroom routes (T4.1 thread/turns + T4.3 SSE events)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.api.stream_turn import SSE_HEADERS, iter_generation_sse
from app.api.v1.classroom_sse import (
    iter_classroom_sse,
    resolve_last_event_id,
)
from app.api.v1.schemas import (
    ClassroomHelpResponse,
    ClassroomHistoryResponse,
    ClassroomThreadResponse,
    ClassroomTurnRequest,
)
from app.application.classroom_service import (
    ClassroomService,
    get_classroom_service,
    help_to_response,
    history_to_response,
    thread_to_response,
    turn_to_response,
)
from app.core.auth import Principal, require_user
from app.core.classroom import ThreadStore, get_thread_store
from app.core.errors import OPENAPI_ERROR_RESPONSES, AppError, ErrorResponse, get_request_id

router = APIRouter(tags=["classroom"])

IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        description="UUID idempotency key required for write operations.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    ),
]

CLASSROOM_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    400: {
        "model": ErrorResponse,
        "description": "Validation failed (`VALIDATION_ERROR`).",
    },
    409: {
        "model": ErrorResponse,
        "description": (
            "Idempotency conflict (`IDEMPOTENCY_CONFLICT`) or concurrent turn "
            "(`RUN_IN_FLIGHT`)."
        ),
    },
    422: {
        "model": ErrorResponse,
        "description": (
            "Illegal phase transition (`STATE_TRANSITION_DENIED`), "
            "goal not confirmed (`GOAL_NOT_CONFIRMED`), or missing script "
            "(`CURRICULUM_SCRIPT_MISSING`)."
        ),
    },
}

LastEventIdHeader = Annotated[
    str | None,
    Header(
        alias="Last-Event-ID",
        description="SSE resume cursor (monotonic event_id string).",
    ),
]

SSE_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: spec
    for code, spec in OPENAPI_ERROR_RESPONSES.items()
    if code != 501
}


@router.get(
    "/classroom/threads/{thread_id}",
    response_model=ClassroomThreadResponse,
    responses=CLASSROOM_ERROR_RESPONSES,
    summary="Classroom thread snapshot",
    description=(
        "REST snapshot of phase, current node, checkpoint_ref, and recent events. "
        "Voice turns are out of P0 (北辰); text + explicit help only. "
        "Cross-user → 404."
    ),
)
def get_classroom_thread(
    thread_id: str,
    principal: Principal = Depends(require_user),
    service: ClassroomService = Depends(get_classroom_service),
) -> ClassroomThreadResponse:
    thread = service.get_thread(principal, thread_id)
    progress = service.learning_progress_for_thread(thread)
    return ClassroomThreadResponse.model_validate(
        thread_to_response(thread, learning_progress=progress)
    )


@router.get(
    "/classroom/threads/{thread_id}/history",
    response_model=ClassroomHistoryResponse,
    responses=CLASSROOM_ERROR_RESPONSES,
    summary="Classroom history hydrate (N-03)",
    description=(
        "REST replay of UI-displayable turns (user_message / assistant_message). "
        "Authoritative for H3-a only when ThreadStore is Postgres; Memory may "
        "return data but must not be used for restart-acceptance sign-off. "
        "After hydrate, resume SSE with Last-Event-ID. Cross-user → 404."
    ),
)
def get_classroom_history(
    thread_id: str,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    before_seq: Annotated[int | None, Query(ge=1)] = None,
    principal: Principal = Depends(require_user),
    service: ClassroomService = Depends(get_classroom_service),
) -> ClassroomHistoryResponse:
    result = service.get_history(
        principal,
        thread_id,
        request_id=get_request_id(request),
        limit=limit,
        before_seq=before_seq,
    )
    return ClassroomHistoryResponse.model_validate(history_to_response(result))


@router.post(
    "/classroom/threads/{thread_id}/turns",
    responses=CLASSROOM_ERROR_RESPONSES,
    summary="Stream a classroom teaching reply",
    description=(
        "User-visible reply is a stream on this request. Internal teaching "
        "decisions and practice judgments are not events. A disconnect does "
        "not append the reply. Requires Idempotency-Key and CSRF."
    ),
)
def submit_classroom_turn(
    thread_id: str,
    body: ClassroomTurnRequest,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: ClassroomService = Depends(get_classroom_service),
) -> StreamingResponse:
    text = body.message.strip()
    if not text:
        raise AppError(
            code="VALIDATION_ERROR",
            message="message must not be empty",
            status_code=400,
            details={"field": "message"},
        )
    if not idempotency_key.strip():
        raise AppError(
            code="VALIDATION_ERROR",
            message="Idempotency-Key is required",
            status_code=400,
            details={"field": "Idempotency-Key"},
        )
    service.get_thread(principal, thread_id)

    def work() -> dict[str, Any]:
        result, _status = service.submit_turn(
            principal,
            thread_id,
            message=body.message,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            rule_eval=body.rule_eval,
            model_suggestion=body.model_suggestion,
        )
        payload = turn_to_response(result)
        payload.pop("decision", None)
        return payload

    return StreamingResponse(
        iter_generation_sse(work, lambda payload: payload),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post(
    "/classroom/threads/{thread_id}/actions/help",
    response_model=ClassroomHelpResponse,
    responses=CLASSROOM_ERROR_RESPONSES,
    summary="Explicit help (DIAL-HELP)",
    description=(
        "Forces intensity=explain, dial=0.0, help_pending_retest=true within one "
        "turn. Model cannot override via teaching_decision/reply. Requires "
        "Idempotency-Key and CSRF."
    ),
)
def request_classroom_help(
    thread_id: str,
    response: Response,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: ClassroomService = Depends(get_classroom_service),
) -> ClassroomHelpResponse:
    result, status = service.request_help(
        principal,
        thread_id,
        idempotency_key=idempotency_key,
        request_id=get_request_id(request),
    )
    response.status_code = status
    return ClassroomHelpResponse.model_validate(help_to_response(result))


@router.get(
    "/classroom/threads/{thread_id}/events",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": (
                "Server-Sent Events stream (`text/event-stream`). "
                "On connect: optional `snapshot_hint`, then durable events after "
                "`Last-Event-ID` (Query or Header; valid cursor preferred). "
                "Live events are published only after ThreadStore append "
                "(ADR-008 事务后发). Heartbeat comments (`: ping`) keep proxies "
                "alive. Same Cookie session as REST (`require_user`); no "
                "long-lived query token. Cross-user → 404. "
                "Process-local pub/sub only (not multi-instance). "
                "`token_delta` / mastery_updated / sandbox_run_updated are not "
                "emitted in this iteration unless persisted by a later task."
            ),
            "content": {
                "text/event-stream": {
                    "schema": {
                        "type": "string",
                        "example": (
                            "event: assistant_message\n"
                            'data: {"event_id":"evt_1","thread_id":"thr_1",'
                            '"occurred_at":"2026-09-16T00:00:00Z",'
                            '"type":"assistant_message","data":{"text":"..."}}\n\n'
                        ),
                    }
                }
            },
        },
        **SSE_ERROR_RESPONSES,
    },
    summary="Subscribe to classroom SSE events",
    description=(
        "SSE over Cookie session auth. Resume with Last-Event-ID header or query. "
        "Durable payloads only after persist; in-process fan-out (not Redis)."
    ),
)
async def subscribe_classroom_events(
    thread_id: str,
    request: Request,
    last_event_id: Annotated[
        str | None,
        Query(
            alias="Last-Event-ID",
            description="Optional resume cursor (also accepted as Last-Event-ID header).",
        ),
    ] = None,
    last_event_id_header: LastEventIdHeader = None,
    principal: Principal = Depends(require_user),
    service: ClassroomService = Depends(get_classroom_service),
    store: ThreadStore = Depends(get_thread_store),
) -> StreamingResponse:
    # Ownership check before streaming (cross-user → 404, no leak).
    service.get_thread(principal, thread_id)
    cursor = resolve_last_event_id(
        header=last_event_id_header,
        query=last_event_id,
        known_ids=store.event_ids(thread_id),
    )

    async def event_stream() -> Any:
        async for chunk in iter_classroom_sse(
            store,
            thread_id,
            last_event_id=cursor,
            request=request,
        ):
            yield chunk

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
