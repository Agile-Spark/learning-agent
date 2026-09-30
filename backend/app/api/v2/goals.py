"""Learning goal routes (T2.1 clarify + T2.2 diagnostic + T2.3 plan)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.api.v2.schemas import (
    DiagnosticAnswerRequest,
    DiagnosticAnswerResponse,
    DiagnosticSessionResponse,
    GoalClarifyRequest,
    GoalClarifyResponse,
    GoalClassroomEnterResponse,
    GoalComposerRequest,
    GoalConversationAcceptedResponse,
    GoalConversationTurnRequest,
    GoalCreateRequest,
    GoalCreationSessionResponse,
    GoalDeletionResponse,
    GoalListResponse,
    GoalProfileResponse,
    GoalResponse,
    GoalSyllabusConfirmRequest,
    GoalSyllabusConfirmResponse,
    GoalSyllabusGenerateRequest,
    GoalTopicCompletionRequest,
    GoalTopicCompletionResponse,
    PlanConfirmRequest,
    PlanConfirmResponse,
    PlanPreviewResponse,
    PlanPutRequest,
    PlanRefineRequest,
    PlanReviseRequest,
    PlanReviseResponse,
)
from app.application.goal_listing import page as page_goals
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
from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES, AppError, ErrorResponse, get_request_id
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
    status: Annotated[str | None, Query(max_length=32)] = None,
    sort: Annotated[str, Query(pattern="^(updated_at|created_at|progress)$")] = "updated_at",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: Annotated[str | None, Query()] = None,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalListResponse:
    items, next_cursor = page_goals(
        service.list_goals(principal), owner=principal.user_id, status=status,
        sort=sort, limit=limit, cursor=cursor,
    )
    return GoalListResponse(
        items=[_to_goal_response(g) for g in items],
        next_cursor=next_cursor,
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
    goal = service.get_goal(principal, goal_id, read_deleted=True)
    return _to_goal_response(goal)


@router.get(
    "/goals/{goal_id}/creation-session",
    response_model=GoalCreationSessionResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Resume a pending goal creation session",
)
def get_creation_session(
    goal_id: str,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    before_seq: Annotated[int | None, Query(ge=1)] = None,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalCreationSessionResponse:
    payload = service.creation_session(
        principal, goal_id, limit=limit, before_seq=before_seq
    )
    return GoalCreationSessionResponse.model_validate(payload)


@router.put(
    "/goals/{goal_id}/creation-session/composer",
    response_model=GoalCreationSessionResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Save an unsent goal composer draft",
)
def put_creation_composer(
    goal_id: str,
    body: GoalComposerRequest,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalCreationSessionResponse:
    payload = service.save_creation_composer(
        principal,
        goal_id,
        composer=body.composer,
        expected_revision=body.expected_revision,
    )
    return GoalCreationSessionResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/conversation/turns",
    response_model=GoalConversationAcceptedResponse,
    status_code=202,
    responses=GOAL_ERROR_RESPONSES,
    summary="Submit a goal conversation turn",
)
def submit_conversation_turn(
    goal_id: str,
    body: GoalConversationTurnRequest,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalConversationAcceptedResponse:
    payload = service.submit_conversation_turn(
        principal,
        goal_id,
        kind=body.kind,
        content=body.content,
        idempotency_key=idempotency_key,
    )
    return GoalConversationAcceptedResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/conversation/topic-completion",
    response_model=GoalTopicCompletionResponse,
    status_code=202,
    responses=GOAL_ERROR_RESPONSES,
    summary="Complete a missing learning topic after clarification quota is exhausted",
)
def complete_goal_topic(
    goal_id: str,
    body: GoalTopicCompletionRequest,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalTopicCompletionResponse:
    payload = service.complete_topic(
        principal,
        goal_id,
        content=body.content,
        idempotency_key=idempotency_key,
    )
    return GoalTopicCompletionResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/syllabus/generate",
    response_model=GoalConversationAcceptedResponse,
    status_code=202,
    responses=GOAL_ERROR_RESPONSES,
    summary="Generate the first goal syllabus",
)
def generate_goal_syllabus(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    body: GoalSyllabusGenerateRequest | None = None,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalConversationAcceptedResponse:
    payload = service.request_syllabus_generation(
        principal,
        goal_id,
        regenerate=False,
        idempotency_key=idempotency_key,
        retry_of_request_id=body.retry_of_request_id if body is not None else None,
    )
    return GoalConversationAcceptedResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/syllabus/regenerate",
    response_model=GoalConversationAcceptedResponse,
    status_code=202,
    responses=GOAL_ERROR_RESPONSES,
    summary="Regenerate the goal syllabus",
)
def regenerate_goal_syllabus(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalConversationAcceptedResponse:
    payload = service.request_syllabus_generation(
        principal, goal_id, regenerate=True, idempotency_key=idempotency_key
    )
    return GoalConversationAcceptedResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/syllabus/confirm",
    response_model=GoalSyllabusConfirmResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Confirm the current goal syllabus version",
)
def confirm_goal_syllabus(
    goal_id: str,
    body: GoalSyllabusConfirmRequest,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalSyllabusConfirmResponse:
    payload = service.confirm_syllabus(
        principal,
        goal_id,
        expected_version=body.expected_version,
        idempotency_key=idempotency_key,
    )
    return GoalSyllabusConfirmResponse.model_validate(payload)


@router.post(
    "/goals/{goal_id}/classroom/enter",
    response_model=GoalClassroomEnterResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Enter the goal classroom atomically",
)
def enter_goal_classroom(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalClassroomEnterResponse:
    payload = service.enter_classroom(
        principal, goal_id, idempotency_key=idempotency_key
    )
    return GoalClassroomEnterResponse.model_validate(payload)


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


@router.post(
    "/goals/{goal_id}/archive",
    response_model=GoalResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Archive a completed goal",
    description="Only completed goals can be archived; archived goals remain read-only.",
)
def archive_goal(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> GoalResponse:
    goal = service.archive_goal(principal, goal_id, idempotency_key=idempotency_key)
    return _to_goal_response(goal)


@router.delete(
    "/goals/{goal_id}",
    response_model=GoalDeletionResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Soft-delete a learning goal",
    description="Marks an eligible goal deleted while retaining its learning data read-only.",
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
    summary="Retired legacy clarification route",
    description="Use POST /goals/{goal_id}/conversation/turns.",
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
    summary="Retired legacy diagnostic follow-up route",
    description="Use POST /goals/{goal_id}/conversation/turns.",
)
def post_diagnostic_followup(
    goal_id: str,
    request: Request,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    _ = request
    service.reject_legacy_goal_write(principal, goal_id)


@router.post(
    "/goals/{goal_id}/diagnostic/answers",
    response_model=DiagnosticAnswerResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Retired legacy diagnostic answer route",
    description="Use POST /goals/{goal_id}/conversation/turns.",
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
    summary="Retired diagnostic syllabus generation route",
    description="Use POST /goals/{goal_id}/syllabus/generate.",
)
def finish_diagnostic(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    _ = idempotency_key
    service.reject_legacy_goal_write(principal, goal_id)


@router.get(
    "/goals/{goal_id}/plan",
    response_model=PlanPreviewResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Read legacy learning plan",
    description=(
        "Returns a stored draft without changing goal state. "
        "Confirm through /syllabus/confirm."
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
    summary="Retired manual syllabus edit route",
    description="Manual edits are unavailable; request outline changes through goal conversation.",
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
    summary="Retired legacy syllabus refinement route",
    description="Use POST /goals/{goal_id}/conversation/turns for outline adjustment.",
)
def refine_plan(
    goal_id: str,
    body: PlanRefineRequest,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    _ = (body, request, idempotency_key)
    service.reject_legacy_goal_write(principal, goal_id)


@router.post(
    "/goals/{goal_id}/plan/abandon",
    responses=GOAL_ERROR_RESPONSES,
    summary="Retired legacy syllabus abandonment route",
    description="Use POST /goals/{goal_id}/syllabus/regenerate.",
)
def abandon_plan(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    _ = idempotency_key
    service.reject_legacy_goal_write(principal, goal_id)


@router.post(
    "/goals/{goal_id}/plan/retry",
    responses=GOAL_ERROR_RESPONSES,
    summary="Retired legacy syllabus retry route",
    description="Retry POST /goals/{goal_id}/syllabus/generate with retry_of_request_id.",
)
def retry_plan(
    goal_id: str,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: GoalService = Depends(get_goal_service),
) -> StreamingResponse:
    _ = idempotency_key
    service.reject_legacy_goal_write(principal, goal_id)


@router.post(
    "/goals/{goal_id}/plan/confirm",
    response_model=PlanConfirmResponse,
    responses=GOAL_ERROR_RESPONSES,
    summary="Retired legacy plan confirmation route",
    description="Use POST /goals/{goal_id}/syllabus/confirm with the current outline version.",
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
    summary="Retired legacy plan revision route",
    description="Use POST /goals/{goal_id}/conversation/turns for outline adjustment.",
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
