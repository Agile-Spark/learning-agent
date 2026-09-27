"""Learning goal routes (T2.1 clarify + T2.2 diagnostic + T2.3 plan)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import StreamingResponse

from app.api.stream_turn import SSE_HEADERS, iter_generation_sse
from app.api.v2.schemas import (
    DiagnosticAnswerRequest,
    DiagnosticAnswerResponse,
    DiagnosticSessionResponse,
    GoalClarifyRequest,
    GoalClarifyResponse,
    GoalCreateRequest,
    GoalDeletionResponse,
    GoalListResponse,
    GoalProfileResponse,
    GoalResponse,
    PlanConfirmRequest,
    PlanConfirmResponse,
    PlanPreviewResponse,
    PlanPutRequest,
    PlanRefineRequest,
    PlanReviseRequest,
    PlanReviseResponse,
)
from app.application.goal_service import (
    GoalService,
    diagnostic_answer_to_response,
    diagnostic_session_to_response,
    get_goal_service,
    goal_entity_to_response,
    plan_confirm_to_response,
    plan_preview_to_response,
    plan_revise_to_response,
)
from app.application.mvp54_goal import (
    ensure_pending_question,
    run_abandon_syllabus,
    run_finish_syllabus,
    run_retry_syllabus,
)
from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES, AppError, ErrorResponse, get_request_id
from app.core.goals import get_goal_store
from app.modules.learning.public import LearningService

router = APIRouter(tags=["goals"])

IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        description="UUID idempotency key required for create/write operations.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    ),
]

GOAL_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    400: {
        "model": ErrorResponse,
        "description": "Validation failed (`VALIDATION_ERROR`).",
    },
    409: {
        "model": ErrorResponse,
        "description": (
            "Idempotency key reused with a different body (`IDEMPOTENCY_CONFLICT`) "
            "or confirm version mismatch (`VERSION_CONFLICT`)."
        ),
    },
    422: {
        "model": ErrorResponse,
        "description": (
            "Illegal goal state transition (`STATE_TRANSITION_DENIED`), "
            "goal not confirmed for classroom (`GOAL_NOT_CONFIRMED`), or "
            "missing curriculum script (`CURRICULUM_SCRIPT_MISSING`)."
        ),
    },
}


def _to_goal_response(goal: Any) -> GoalResponse:
    payload = goal_entity_to_response(goal)
    payload["learning_progress"] = LearningService().classroom_progress(goal)
    return GoalResponse.model_validate(payload)


@router.get(
    "/goals",
    response_model=GoalListResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="List learning goals",
    description="Returns goals owned by the authenticated subject only.",
)
def list_goals(
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalListResponse:
    items = service.list_goals(principal)
    return GoalListResponse(
        items=[_to_goal_response(g) for g in items],
        next_cursor=None,
    )


@router.post(
    "/goals",
    response_model=GoalResponse,
    status_code=201,
    responses=GOAL_ERROR_RESPONSES,
    summary="Create goal draft",
    description=(
        "Creates a draft goal (`status=draft`). Requires Idempotency-Key "
        "(architecture 02 §3.3). Same key + same body replays the first resource; "
        "same key + different body → 409 IDEMPOTENCY_CONFLICT. "
        "Initial parse may mark ambiguities without inventing fields."
    ),
)
def create_goal(
    body: GoalCreateRequest,
    response: Response,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalResponse:
    goal, status = service.create_draft(
        principal,
        raw_text=body.raw_text,
        idempotency_key=idempotency_key,
    )
    response.status_code = status
    return _to_goal_response(goal)


@router.get(
    "/goals/{goal_id}",
    response_model=GoalResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Get goal by id",
    description="Cross-user resources return 404 NOT_FOUND (no existence leak).",
)
def get_goal(
    goal_id: str,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalResponse:
    goal = service.get_goal(principal, goal_id)
    return _to_goal_response(goal)


@router.get(
    "/goals/{goal_id}/profile",
    response_model=GoalProfileResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Get goal-scoped learner profile",
)
def get_goal_profile(
    goal_id: str,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalProfileResponse:
    service.get_goal(principal, goal_id)
    from app.core.goal_profiles import get_goal_profile_store

    profile = get_goal_profile_store().get(principal.user_id, goal_id)
    if profile is None:
        raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
    return GoalProfileResponse(
        user_id=profile.user_id,
        goal_id=profile.goal_id,
        profile_version=profile.profile_version,
        source_user_profile_version=profile.source_user_profile_version,
        source_material_cursor=profile.source_material_cursor,
        status=profile.status,
        payload=profile.payload,
        updated_at=profile.updated_at,
    )


@router.delete(
    "/goals/{goal_id}",
    response_model=GoalDeletionResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Permanently delete a learning goal",
    description="Deletes a goal after active work has stopped and keeps an idempotent tombstone.",
)
def delete_goal(
    goal_id: str,
    response: Response,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalDeletionResponse:
    request, status = service.delete_goal(
        principal, goal_id, idempotency_key=idempotency_key
    )
    response.status_code = status
    return GoalDeletionResponse(
        request_id=request.request_id,
        goal_id=request.goal_id,
        status=request.status,
        error_code=request.error_code,
    )


@router.get(
    "/deletion-requests/{request_id}",
    response_model=GoalDeletionResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Get goal deletion request status",
)
def get_deletion_request(
    request_id: str,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalDeletionResponse:
    request = service.get_deletion(principal, request_id)
    return GoalDeletionResponse(
        request_id=request.request_id,
        goal_id=request.goal_id,
        status=request.status,
        error_code=request.error_code,
    )


@router.post(
    "/goals/{goal_id}/clarify",
    response_model=GoalClarifyResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Submit clarification answers",
    description=(
        "Applies user answers for open goal fields. Allowed while status is "
        "`draft` or `clarifying` (draft→clarifying on first clarify). "
        "Ambiguous fields stay open — never silently invented. "
        "Requires Idempotency-Key and CSRF."
    ),
)
def clarify_goal(
    goal_id: str,
    body: GoalClarifyRequest,
    response: Response,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalClarifyResponse:
    result, status = service.clarify(
        principal,
        goal_id,
        answers=body.answers,
        message=body.message,
        idempotency_key=idempotency_key,
    )
    response.status_code = status
    return GoalClarifyResponse(
        goal=_to_goal_response(result.goal),
        ambiguities=result.ambiguities,
        next_question=result.next_question,
        next_field=result.next_field,
        confirmed_fields=result.confirmed_fields,
    )


@router.get(
    "/goals/{goal_id}/diagnostic",
    response_model=DiagnosticSessionResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Get or start diagnostic session",
    description=(
        "Pulls the current diagnostic item (or completed summary). "
        "When goal is `draft`/`clarifying` and `tech_topic` is confirmed, "
        "first call migrates to `diagnosing` and pins "
        "`bank_ref=diagnostic_bank_v0_mock`. Already diagnosing returns "
        "progress without reset. `plan_ready`+ → 422. Cross-user → 404."
    ),
)
def get_diagnostic(
    goal_id: str,
    request: Request,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> DiagnosticSessionResponse:
    view = service.get_or_start_diagnostic(principal, goal_id)
    payload = diagnostic_session_to_response(
        view, request_id=get_request_id(request)
    )
    return DiagnosticSessionResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/diagnostic/followups",
    responses=GOAL_ERROR_RESPONSES,
    summary="Stream the next diagnostic question",
    description=(
        "Reads no model on GET. This POST streams the question stem and "
        "saves it only if the client stays connected."
    ),
)
def post_diagnostic_followup(
    goal_id: str,
    request: Request,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    goal = service.get_goal(principal, goal_id)

    def work() -> dict[str, Any]:
        stored = ensure_pending_question(goal, get_goal_store(), locale="zh")
        view = service.get_or_start_diagnostic(principal, stored.id)
        payload = diagnostic_session_to_response(view, request_id=get_request_id(request))
        return DiagnosticSessionResponse.model_validate(payload).model_dump(mode="json")

    return StreamingResponse(
        iter_generation_sse(work, lambda payload: payload),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post(
    "/goals/{goal_id}/diagnostic/answers",
    response_model=DiagnosticAnswerResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Submit diagnostic answer",
    description=(
        "Grades one answer via the deterministic rule engine. Strict order. "
        "After all required questions, migrates `diagnosing`→`plan_ready` and "
        "returns capability_summary (advisory; no mastery write). "
        "Requires Idempotency-Key and CSRF."
    ),
)
def submit_diagnostic_answer(
    goal_id: str,
    body: DiagnosticAnswerRequest,
    response: Response,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> DiagnosticAnswerResponse:
    answer_payload = {
        "kind": body.answer.kind,
        "option_id": body.answer.option_id,
        "text": body.answer.text,
    }
    view, status = service.submit_diagnostic_answer(
        principal,
        goal_id,
        question_id=body.question_id,
        answer=answer_payload,
        client_answer_id=body.client_answer_id,
        idempotency_key=idempotency_key,
    )
    response.status_code = status
    payload = diagnostic_answer_to_response(
        view, request_id=get_request_id(request)
    )
    return DiagnosticAnswerResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/diagnostic/finish",
    responses=GOAL_ERROR_RESPONSES,
    summary="Finish diagnostic and stream a syllabus",
)
def finish_diagnostic(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    goal = service.get_goal(principal, goal_id)

    def work() -> dict[str, Any]:
        entity = run_finish_syllabus(
            get_goal_store(),
            principal,
            goal,
            idempotency_key=idempotency_key,
        )
        return _to_goal_response(entity).model_dump(mode="json")

    return StreamingResponse(
        iter_generation_sse(work, lambda payload: payload),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get(
    "/goals/{goal_id}/plan",
    response_model=PlanPreviewResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Preview learning plan",
    description=(
        "Reads store `diagnostic_json` (not GET /diagnostic) and generates a "
        "full-path plan from `course_catalog_v0_mock`. First call from "
        "`plan_ready` sidecars to `awaiting_confirmation`. "
        "`awaiting_confirmation` / `active` are read-only. "
        "Never skips nodes from diagnostic scores. Cross-user → 404."
    ),
)
def get_plan(
    goal_id: str,
    request: Request,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> PlanPreviewResponse:
    view = service.get_or_preview_plan(principal, goal_id)
    payload = plan_preview_to_response(view, request_id=get_request_id(request))
    return PlanPreviewResponse.model_validate(payload)


@router.put(
    "/goals/{goal_id}/plan",
    response_model=PlanPreviewResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Hand-edit the same syllabus draft",
)
def put_plan(
    goal_id: str,
    body: PlanPutRequest,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> PlanPreviewResponse:
    view, _status = service.put_plan_draft(
        principal, goal_id, draft=body.draft, idempotency_key=idempotency_key
    )
    payload = plan_preview_to_response(view, request_id=get_request_id(request))
    return PlanPreviewResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/plan/refine",
    responses=GOAL_ERROR_RESPONSES,
    summary="Stream a natural-language syllabus optimization",
)
def refine_plan(
    goal_id: str,
    body: PlanRefineRequest,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    def work() -> dict[str, Any]:
        view, _status = service.refine_plan(
            principal,
            goal_id,
            message=body.message,
            locale=body.locale,
            idempotency_key=idempotency_key,
        )
        payload = plan_preview_to_response(view, request_id=get_request_id(request))
        return PlanPreviewResponse.model_validate(payload).model_dump(mode="json")

    return StreamingResponse(
        iter_generation_sse(work, lambda payload: payload),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post(
    "/goals/{goal_id}/plan/abandon",
    responses=GOAL_ERROR_RESPONSES,
    summary="Abandon the draft and stream a new syllabus",
)
def abandon_plan(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    goal = service.get_goal(principal, goal_id)

    def work() -> dict[str, Any]:
        entity = run_abandon_syllabus(
            get_goal_store(),
            principal,
            goal,
            idempotency_key=idempotency_key,
        )
        return _to_goal_response(entity).model_dump(mode="json")

    return StreamingResponse(
        iter_generation_sse(work, lambda payload: payload),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post(
    "/goals/{goal_id}/plan/retry",
    responses=GOAL_ERROR_RESPONSES,
    summary="Retry syllabus generation as a stream",
)
def retry_plan(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    goal = service.get_goal(principal, goal_id)

    def work() -> dict[str, Any]:
        entity = run_retry_syllabus(
            get_goal_store(),
            principal,
            goal,
            idempotency_key=idempotency_key,
        )
        return _to_goal_response(entity).model_dump(mode="json")

    return StreamingResponse(
        iter_generation_sse(work, lambda payload: payload),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post(
    "/goals/{goal_id}/plan/confirm",
    response_model=PlanConfirmResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Confirm plan and lock course version",
    description=(
        "Only from `awaiting_confirmation`: pins the personal curriculum "
        "version and current node, marks `plan_json.locked=true`, and "
        "activates the Goal. Does not create a classroom thread. "
        "Requires Idempotency-Key and CSRF; plan_version mismatch returns 409."
    ),
)
def confirm_plan(
    goal_id: str,
    body: PlanConfirmRequest,
    response: Response,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> PlanConfirmResponse:
    view, status = service.confirm_plan(
        principal,
        goal_id,
        course_version_id=body.course_version_id,
        client_confirm_id=body.client_confirm_id,
        idempotency_key=idempotency_key,
        plan_version=body.plan_version,
    )
    response.status_code = status
    payload = plan_confirm_to_response(view, request_id=get_request_id(request))
    return PlanConfirmResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/plan/revise",
    response_model=PlanReviseResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Request plan revision",
    description=(
        "User asks to modify the plan: `awaiting_confirmation`→`plan_ready`, "
        "marks `plan_json.revision_status=stale`. Next GET /plan regenerates. "
        "Does not re-run diagnostic. Requires Idempotency-Key and CSRF."
    ),
)
def revise_plan(
    goal_id: str,
    body: PlanReviseRequest,
    response: Response,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> PlanReviseResponse:
    view, status = service.revise_plan(
        principal,
        goal_id,
        reason=body.reason,
        idempotency_key=idempotency_key,
    )
    response.status_code = status
    payload = plan_revise_to_response(view, request_id=get_request_id(request))
    return PlanReviseResponse.model_validate(payload)
