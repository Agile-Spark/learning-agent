"""Classroom v2 命令／读面（契约冻结 §4.1 · IMP-5d／IMP-8）。

已交付：threads／runs 受理、snapshot、journal、SSE、cancel；
持久化：``DATABASE_URL`` 就绪 → PG UoW，否则 Memory；写前删除冻检。
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.v2.classroom_sse import (
    SSE_TEST_MAX_LIVE_SECONDS,
    iter_classroom_v2_sse,
    resolve_after_seq,
)
from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES, AppError, ErrorResponse
from app.domain.goal.status import GoalStatus
from app.modules.classroom.contracts import (
    AcceptRunCommand,
    ActiveRunSnapshot,
    ApprovalDecisionCommand,
    ApprovalView,
    CancelRunResult,
    ContextRef,
    CreateThreadCommand,
    JournalEventView,
    JournalPage,
    MessagesPage,
    ThreadSnapshot,
)
from app.modules.classroom.public import ClassroomV2Facade, get_classroom_v2_facade
from app.modules.identity.public import IdentityService
from app.modules.learning.public import LearningService

router = APIRouter(prefix="/classroom", tags=["classroom-v2"])

IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        description="UUID idempotency key required for write operations.",
    ),
]

V2_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    400: {"model": ErrorResponse, "description": "Validation failed."},
    409: {
        "model": ErrorResponse,
        "description": "Idempotency conflict or RUN_IN_FLIGHT / STALE_FENCING.",
    },
}


class CreateThreadRequest(BaseModel):
    goal_id: str
    curriculum_version: str
    business_version: int = 0
    thread_id: str | None = None


class ThreadResponse(BaseModel):
    thread_id: str
    goal_id: str
    curriculum_version: str
    business_version: int
    active_run_id: str | None
    event_head: int


class AcceptRunRequest(BaseModel):
    intent: Literal["user_turn", "request_help"]
    input: dict[str, Any] = Field(default_factory=dict)
    context_refs: list[ContextRef] = Field(default_factory=list)
    expected_resource_version: int | None = None


class AcceptRunResponse(BaseModel):
    run_id: str
    thread_id: str
    status: str
    task_semantics: str | None
    attempt_no: int
    replayed: bool


class RunResponse(BaseModel):
    run_id: str
    thread_id: str
    status: str
    outcome: str | None
    original_task_completed: bool | None
    task_semantics: str | None
    attempt_no: int
    cancel_requested: bool


@router.post(
    "/threads",
    response_model=ThreadResponse,
    status_code=201,
    responses=V2_ERROR_RESPONSES,
    summary="Create or get classroom v2 thread",
)
def post_thread(
    body: CreateThreadRequest,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> ThreadResponse:
    learning = LearningService()
    goal = learning.get_goal(principal, body.goal_id)
    if (
        goal.status != GoalStatus.active
        or goal.course_version_id != body.curriculum_version
        or learning.classroom_progress(goal) is None
    ):
        raise AppError(
            code="GOAL_NOT_CONFIRMED",
            message="Goal has no matching confirmed curriculum",
            status_code=422,
        )
    view = facade.create_thread(
        owner_user_id=principal.user_id,
        command=CreateThreadCommand(
            goal_id=body.goal_id,
            curriculum_version=body.curriculum_version,
            business_version=body.business_version,
        ),
        thread_id=body.thread_id,
    )
    return ThreadResponse(
        thread_id=view.thread_id,
        goal_id=view.goal_id,
        curriculum_version=view.curriculum_version,
        business_version=view.business_version,
        active_run_id=view.active_run_id,
        event_head=view.event_head,
    )


@router.get(
    "/threads/{thread_id}",
    response_model=ThreadResponse,
    responses=V2_ERROR_RESPONSES,
    summary="Get classroom v2 thread metadata",
)
def get_thread(
    thread_id: str,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> ThreadResponse:
    view = facade.get_thread(owner_user_id=principal.user_id, thread_id=thread_id)
    if view is None:
        raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)
    return ThreadResponse(
        thread_id=view.thread_id,
        goal_id=view.goal_id,
        curriculum_version=view.curriculum_version,
        business_version=view.business_version,
        active_run_id=view.active_run_id,
        event_head=view.event_head,
    )


@router.get(
    "/threads/{thread_id}/snapshot",
    response_model=ThreadSnapshot,
    responses=V2_ERROR_RESPONSES,
    summary="Consistent thread snapshot (last_seq / active_run / can_send)",
    description=(
        "Re-entry hydrate for Session Store. Take last_seq then subscribe "
        "GET .../events?after_seq= or poll GET .../journal?after_seq=. "
        "SSE disconnect does not cancel the run (IMP-5d)."
    ),
)
def get_snapshot(
    thread_id: str,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> ThreadSnapshot:
    return facade.get_snapshot(owner_user_id=principal.user_id, thread_id=thread_id)


@router.get(
    "/threads/{thread_id}/journal",
    response_model=JournalPage,
    responses=V2_ERROR_RESPONSES,
    summary="Poll committed journal after seq cursor",
    description=(
        "REST incremental companion to SSE. Same committed journal as events stream. "
        "Heartbeat is SSE-only and does not advance seq."
    ),
)
def get_journal(
    thread_id: str,
    after_seq: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> JournalPage:
    return facade.list_journal_page(
        owner_user_id=principal.user_id,
        thread_id=thread_id,
        after_seq=after_seq,
        limit=limit,
    )


@router.get(
    "/threads/{thread_id}/messages",
    response_model=MessagesPage,
    responses=V2_ERROR_RESPONSES,
    summary="Paginated history messages (before_seq; no model invoke)",
    description=(
        "Projects message-class events from committed journal／authority. "
        "Query before_seq for older pages (seq < before_seq). "
        "Does not start a model or accept a new run (IMP-18c)."
    ),
)
def get_messages(
    thread_id: str,
    before_seq: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> MessagesPage:
    return facade.list_messages(
        owner_user_id=principal.user_id,
        thread_id=thread_id,
        before_seq=before_seq,
        limit=limit,
    )


@router.get(
    "/threads/{thread_id}/events",
    responses={
        **V2_ERROR_RESPONSES,
        200: {
            "description": "text/event-stream of committed journal events",
            "content": {"text/event-stream": {}},
        },
    },
    summary="Public SSE journal stream (after_seq / Last-Event-ID)",
    description=(
        "Single public event stream. On connect: snapshot_hint, then replay after "
        "cursor, then live poll + heartbeat. Disconnect ≠ cancel."
    ),
)
async def get_events(
    thread_id: str,
    request: Request,
    after_seq: Annotated[int | None, Query(ge=0)] = None,
    last_event_id_query: Annotated[
        str | None, Query(alias="Last-Event-ID")
    ] = None,
    last_event_id_header: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> StreamingResponse:
    # owner 门禁：先读 snapshot／thread
    view = facade.get_thread(owner_user_id=principal.user_id, thread_id=thread_id)
    if view is None:
        raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)

    cursor = resolve_after_seq(
        after_seq=after_seq,
        last_event_id_header=last_event_id_header,
        last_event_id_query=last_event_id_query,
    )

    async def _gen() -> Any:
        async for chunk in iter_classroom_v2_sse(
            facade,
            owner_user_id=principal.user_id,
            thread_id=thread_id,
            after_seq=cursor,
            request=request,
            session_id=principal.session_id,
            max_live_seconds=SSE_TEST_MAX_LIVE_SECONDS,
        ):
            yield chunk

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/threads/{thread_id}/runs",
    response_model=AcceptRunResponse,
    status_code=202,
    responses=V2_ERROR_RESPONSES,
    summary="Accept classroom run (idempotent; writes task_semantics)",
    description=(
        "Server resolves task_semantics from intent + authenticated context_refs. "
        "Clients must not self-report task_semantics. Requires Idempotency-Key + CSRF."
    ),
)
def post_run(
    thread_id: str,
    body: AcceptRunRequest,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> AcceptRunResponse:
    result = facade.accept_run(
        owner_user_id=principal.user_id,
        thread_id=thread_id,
        command=AcceptRunCommand(
            intent=body.intent,
            input=body.input,
            context_refs=body.context_refs,
            expected_resource_version=body.expected_resource_version,
        ),
        idempotency_key=idempotency_key,
    )
    return AcceptRunResponse(
        run_id=result.run_id,
        thread_id=result.thread_id,
        status=result.status,
        task_semantics=result.task_semantics,
        attempt_no=result.attempt_no,
        replayed=result.replayed,
    )


@router.get(
    "/runs/{run_id}",
    response_model=RunResponse,
    responses=V2_ERROR_RESPONSES,
    summary="Get run status / outcome projection",
)
def get_run(
    run_id: str,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> RunResponse:
    run = facade.get_run_for_owner(owner_user_id=principal.user_id, run_id=run_id)
    if run is None:
        raise AppError(code="NOT_FOUND", message="Run not found", status_code=404)
    return RunResponse(
        run_id=run.run_id,
        thread_id=run.thread_id,
        status=run.status,
        outcome=run.outcome,
        original_task_completed=run.original_task_completed,
        task_semantics=run.task_semantics,
        attempt_no=run.active_attempt,
        cancel_requested=run.status == "cancel_requested",
    )


@router.get(
    "/runs/{run_id}/approvals/{approval_id}",
    response_model=ApprovalView,
    responses=V2_ERROR_RESPONSES,
    summary="Get fixed snapshot approval status",
)
def get_run_approval(
    run_id: str,
    approval_id: str,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> ApprovalView:
    return facade.get_approval(
        owner_user_id=principal.user_id, run_id=run_id, approval_id=approval_id
    )


@router.post(
    "/runs/{run_id}/approvals/{approval_id}/decision",
    response_model=ApprovalView,
    responses=V2_ERROR_RESPONSES,
    summary="Decide fixed snapshot approval with CAS",
)
def post_run_approval_decision(
    run_id: str,
    approval_id: str,
    body: ApprovalDecisionCommand,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> ApprovalView:
    facade.get_approval(
        owner_user_id=principal.user_id, run_id=run_id, approval_id=approval_id
    )
    resolver = getattr(IdentityService(), "get_authorization_state", None)
    if resolver is None:
        raise AppError(
            code="AUTHORIZATION_UNAVAILABLE",
            message="Approval authorization unavailable",
            status_code=503,
        )
    authorization_state = resolver(principal.user_id)
    if authorization_state is None or not authorization_state.active:
        raise AppError(code="FORBIDDEN", message="Account cannot decide approval", status_code=403)
    return facade.decide_approval(
        owner_user_id=principal.user_id,
        run_id=run_id,
        approval_id=approval_id,
        command=body,
        idempotency_key=idempotency_key,
        authorization_version=authorization_state.version,
    )


@router.post(
    "/runs/{run_id}/cancel",
    response_model=CancelRunResult,
    responses=V2_ERROR_RESPONSES,
    summary="Request run cancel (cancel_requested ≠ stopped)",
    description=(
        "Persists cancel intent. Queued runs may go straight to cancelled. "
        "In-flight runs become cancel_requested until worker fencing CAS lands "
        "cancelled. Requires Idempotency-Key + CSRF. UI must not treat "
        "cancel_requested as already stopped (IX-C2)."
    ),
)
def post_cancel(
    run_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    facade: ClassroomV2Facade = Depends(get_classroom_v2_facade),
) -> CancelRunResult:
    return facade.request_cancel(
        owner_user_id=principal.user_id,
        run_id=run_id,
        idempotency_key=idempotency_key,
    )


# Re-export for OpenAPI / type consumers
__all__ = [
    "router",
    "ThreadSnapshot",
    "ActiveRunSnapshot",
    "JournalEventView",
    "JournalPage",
    "MessagesPage",
    "CancelRunResult",
]
