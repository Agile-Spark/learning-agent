"""Current-user profile routes (T1.1 /me + points; T1.2 profile; T5.3 mastery)."""

from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.stream_turn import SSE_HEADERS, iter_generation_sse
from app.api.v2.schemas import (
    BadgesResponse,
    MasteryDimensionFlags,
    MasteryMapResponse,
    MasteryNodeItem,
    MeResponse,
    PendingDraftSummary,
    PointsResponse,
    ProfileChatModelMeta,
    ProfileChatTurnRequest,
    ProfileChatTurnResponse,
    ProfileChatUsage,
    ProfileConfirmRequest,
    ProfileConfirmResponse,
    ProfileRegenerateRequest,
    ProfileRegenerateResponse,
    ProfileResponse,
    ProfileRolePutRequest,
)
from app.application.badge_service import BadgeService, get_badge_service
from app.application.mastery_service import MasteryService, get_mastery_service
from app.application.profile_model_jobs import (
    enqueue_profile_model_job,
    wait_for_profile_model_job,
)
from app.application.profile_service import (
    ProfileService,
    get_profile_service,
    profile_to_response_dict,
)
from app.core.auth import Principal, require_user
from app.core.config import Settings, get_settings
from app.core.credentials import (
    RESET_TTL_SECONDS,
    CredentialStoreUnavailableError,
    get_credential_store,
    new_reset_token,
)
from app.core.errors import OPENAPI_ERROR_RESPONSES, AppError, ErrorResponse, get_request_id
from app.core.mailer import MailMessage, get_mailer
from app.core.password import hash_password
from app.core.password_policy import passwords_match, validate_setup_password
from app.core.users import get_user_store
from app.domain.mastery.models import (
    ADVISORY_PROVISIONAL,
    ALGORITHM_STATE,
    ALGORITHM_VERSION,
)

router = APIRouter(tags=["me"])

_TECH_DIRECTIONS = frozenset({"backend", "frontend", "ai_application"})


def _profile_model_runs_in_worker() -> bool:
    settings = get_settings()
    return (
        settings.effective_model_gateway_mode == "live"
        and (settings.model_transport or "litellm").strip().lower() == "litellm"
    )


def _wait_for_profile_job(job_id: str, user_id: str) -> dict[str, Any]:
    from app.application.generation_gate import raise_if_cancelled

    try:
        job = wait_for_profile_model_job(
            job_id,
            user_id=user_id,
            cancelled=raise_if_cancelled,
        )
    except TimeoutError:
        raise AppError(
            code="UPSTREAM_TIMEOUT",
            message="Profile model worker timed out",
            status_code=504,
        ) from None
    except RuntimeError:
        raise AppError(
            code="UPSTREAM_MODEL_ERROR",
            message="Profile model job disappeared",
            status_code=502,
        ) from None
    if job.status == "failed":
        error = job.error or {}
        raise AppError(
            code=str(error.get("code") or "UPSTREAM_MODEL_ERROR"),
            message=str(error.get("message") or "Profile model job failed"),
            status_code=int(error.get("status_code") or 502),
            details=dict(error.get("details") or {}),
        )
    result = job.result
    if not isinstance(result, dict):
        raise AppError(
            code="UPSTREAM_MODEL_ERROR",
            message="Profile model job returned no result",
            status_code=502,
        )
    return result


def _emit_profile_text_deltas(field: str, text: str) -> None:
    """Replay persisted worker output as character-level SSE deltas."""
    from app.application.generation_gate import emit_delta

    for character in text:
        emit_delta(field, character)


class SetupRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128)
    password_confirm: str = Field(min_length=1, max_length=128)
    tech_directions: list[str] = Field(min_length=1)


class SentResponse(BaseModel):
    sent: bool = True

PROFILE_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    400: {
        "model": ErrorResponse,
        "description": "Validation failed (`VALIDATION_ERROR`).",
    },
    409: {
        "model": ErrorResponse,
        "description": (
            "Idempotency conflict (`IDEMPOTENCY_CONFLICT`) or version conflict "
            "(`VERSION_CONFLICT`)."
        ),
    },
    422: {
        "model": ErrorResponse,
        "description": (
            "Role not set (`ROLE_REQUIRED`), no structured draft "
            "(`NO_STRUCTURED_DRAFT`), or state transition denied "
            "(`STATE_TRANSITION_DENIED`)."
        ),
    },
    503: {
        "model": ErrorResponse,
        "description": (
            "Live ModelGateway missing config (`MODEL_CONFIG_MISSING`)."
        ),
    },
}

IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        description="UUID idempotency key required for profile confirm.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    ),
]


def _to_profile_response(user_id: str, service: ProfileService) -> ProfileResponse:
    record = service.get_profile(user_id)
    return ProfileResponse.model_validate(profile_to_response_dict(record))


@router.get(
    "/me",
    response_model=MeResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Current user basics",
    description=(
        "Returns the authenticated subject from the BFF session cookie. "
        "MVP workspace_id equals user_id."
    ),
)
def get_me(principal: Principal = Depends(require_user)) -> MeResponse:
    user = get_user_store().get(principal.user_id)
    display_name = user.display_name if user else principal.display_name
    email = user.email if user else principal.email
    directions = list(user.tech_directions) if user else []
    return MeResponse(
        user_id=principal.user_id,
        display_name=display_name,
        email=email,
        workspace_id=principal.user_id,
        setup_complete=bool(user and user.setup_completed_at is not None),
        tech_directions=directions,
    )


@router.get(
    "/me/profile",
    response_model=ProfileResponse,
    responses=PROFILE_ERROR_RESPONSES,
    summary="Learner profile summary",
    description=(
        "Returns the learner profile projection. When unset, role is null and "
        "profile_version is 0. Role must be set before profile Chat (T1.2)."
    ),
)
def get_me_profile(
    principal: Principal = Depends(require_user),
    service: ProfileService = Depends(get_profile_service),
) -> ProfileResponse:
    return _to_profile_response(principal.user_id, service)


@router.put(
    "/me/profile/role",
    response_model=ProfileResponse,
    responses=PROFILE_ERROR_RESPONSES,
    summary="Set learner role",
    description=(
        "Sets preset role (AI / backend / frontend / custom). "
        "Increments profile_version. Requires CSRF on cookie session."
    ),
)
def put_me_profile_role(
    body: ProfileRolePutRequest,
    principal: Principal = Depends(require_user),
    service: ProfileService = Depends(get_profile_service),
) -> ProfileResponse:
    record = service.set_role(
        principal.user_id,
        preset=body.preset.value,
        custom_label=body.custom_label,
    )
    return ProfileResponse.model_validate(profile_to_response_dict(record))


@router.post(
    "/me/profile/chat/turns",
    responses=PROFILE_ERROR_RESPONSES,
    summary="Profile chat turn",
    description=(
        "Streams the assistant sentence. The turn is saved only after a normal end. "
        "Without a role → 422 ROLE_REQUIRED."
    ),
)
def post_me_profile_chat_turn(
    body: ProfileChatTurnRequest,
    principal: Principal = Depends(require_user),
    service: ProfileService = Depends(get_profile_service),
) -> StreamingResponse:
    text = body.message.strip()
    if not text:
        raise AppError(
            code="VALIDATION_ERROR",
            message="message must not be empty",
            status_code=400,
            details={"field": "message"},
        )
    record = service.get_profile(principal.user_id)
    if not record.role:
        from app.application.profile_service import role_required

        raise role_required()

    if _profile_model_runs_in_worker():
        job_id = enqueue_profile_model_job(
            user_id=principal.user_id,
            operation="chat",
            message=body.message,
        )

        def work() -> dict[str, Any]:
            payload = _wait_for_profile_job(job_id, principal.user_id)
            assistant = str(payload.get("assistant_message") or "")
            if assistant:
                _emit_profile_text_deltas("assistant_message", assistant)
            return payload

    else:

        def work() -> dict[str, Any]:
            result = service.append_chat_turn(principal.user_id, body.message)
            pending = None
            if result.pending_draft is not None:
                pending = PendingDraftSummary.model_validate(result.pending_draft)
            payload = ProfileChatTurnResponse(
                user_message=result.user_message,
                assistant_message=result.assistant_message,
                profile=ProfileResponse.model_validate(
                    profile_to_response_dict(result.profile)
                ),
                model=ProfileChatModelMeta(
                    gateway_role=result.gateway_role,
                    model_policy_ref=result.model_policy_ref,
                    prompt_ref=result.prompt_ref,
                ),
                usage=ProfileChatUsage(budget_role=result.budget_role),
                suggested_profile_updates=result.suggested_profile_updates,
                pending_draft=pending,
            )
            return payload.model_dump(mode="json")

    return StreamingResponse(
        iter_generation_sse(work, lambda payload: payload),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post(
    "/me/profile/confirm",
    response_model=ProfileConfirmResponse,
    responses=PROFILE_ERROR_RESPONSES,
    summary="Confirm structured profile draft",
    description=(
        "Merges the latest structured pending draft into authoritative profile "
        "fields and increments profile_version (MVP-5.2 N-02). "
        "No structured draft → 422 NO_STRUCTURED_DRAFT. "
        "Optional expected_profile_version → 409 VERSION_CONFLICT on mismatch. "
        "Heuristic silent writes (A1) remain enabled on Chat; confirm is the "
        "explicit finalize path. Requires Idempotency-Key and CSRF."
    ),
)
def post_me_profile_confirm(
    request: Request,
    body: ProfileConfirmRequest,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: ProfileService = Depends(get_profile_service),
) -> ProfileConfirmResponse:
    result = service.confirm_profile(
        principal.user_id,
        idempotency_key=idempotency_key,
        expected_profile_version=body.expected_profile_version,
    )
    return ProfileConfirmResponse(
        profile=ProfileResponse.model_validate(
            profile_to_response_dict(result.profile)
        ),
        confirmed=result.confirmed,
        request_id=get_request_id(request),
    )


@router.post(
    "/me/profile/regenerate",
    responses=PROFILE_ERROR_RESPONSES,
    summary="Regenerate profile summary",
    description=(
        "Streams the new summary. Failure leaves the previous summary in place."
    ),
)
def post_me_profile_regenerate(
    body: ProfileRegenerateRequest | None = None,
    principal: Principal = Depends(require_user),
    service: ProfileService = Depends(get_profile_service),
) -> StreamingResponse:
    record = service.get_profile(principal.user_id)
    if not record.role:
        from app.application.profile_service import role_required

        raise role_required()
    locale = body.locale if body is not None else None
    loc = (locale or "").strip().lower()
    if loc not in {"zh", "en"}:
        raise AppError(
            code="VALIDATION_ERROR",
            message="locale must be zh or en",
            status_code=400,
            details={"field": "locale"},
        )

    if _profile_model_runs_in_worker():
        job_id = enqueue_profile_model_job(
            user_id=principal.user_id,
            operation="regenerate",
            locale=loc,
        )

        def work() -> dict[str, Any]:
            payload = _wait_for_profile_job(job_id, principal.user_id)
            summary = str(
                ((payload.get("profile") or {}).get("profile_json") or {}).get("summary")
                or ""
            )
            if summary:
                _emit_profile_text_deltas("summary", summary)
            return payload

    else:

        def work() -> dict[str, Any]:
            result = service.regenerate(principal.user_id, locale=loc)
            payload = ProfileRegenerateResponse(
                profile=ProfileResponse.model_validate(
                    profile_to_response_dict(result.profile)
                ),
                job_id=result.job_id,
                status=result.status,
            )
            return payload.model_dump(mode="json")

    return StreamingResponse(
        iter_generation_sse(work, lambda payload: payload),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get(
    "/me/points",
    response_model=PointsResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Points (read-only)",
    description=(
        "MVP 积分纯展示：无支付、扣减、兑换或用积分改学习路径。"
        "T1.1 placeholder returns zeros for frontend wiring."
    ),
)
def get_me_points(principal: Principal = Depends(require_user)) -> PointsResponse:
    _ = principal
    return PointsResponse(earned=0, remaining=0, currency="points")


@router.get(
    "/me/badges",
    response_model=BadgesResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Badges (earned + catalog)",
    description=(
        "T7.2 badge_award projection plus unlockable catalog (交互 5.0). "
        "Semantics are stage/course completion only — never 「已掌握可跳过」."
    ),
)
def get_me_badges(
    principal: Principal = Depends(require_user),
    service: BadgeService = Depends(get_badge_service),
) -> BadgesResponse:
    payload = service.list_badges_for_user(principal.user_id)
    return BadgesResponse.model_validate(payload)


@router.get(
    "/me/mastery",
    response_model=MasteryMapResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Capability map projection (frozen)",
    description=(
        "T5.3 read-only node_mastery projection (algorithm_state=frozen). "
        "Authoritative mastered only via three-layer AND; score is display-only. "
        "skip_allowed is always false. Display uses 「已达标（可复习）」 never "
        "「已掌握可跳过」."
    ),
)
def get_me_mastery(
    principal: Principal = Depends(require_user),
    service: MasteryService = Depends(get_mastery_service),
) -> MasteryMapResponse:
    items: list[MasteryNodeItem] = []
    for proj in service.list_projections(principal.user_id):
        dims = proj.dimensions
        items.append(
            MasteryNodeItem(
                node_id=proj.node_id,
                status=proj.status,
                display_status=proj.display_status,
                dimensions=MasteryDimensionFlags(
                    can_do=bool(dims.get("can_do")),
                    can_explain=bool(dims.get("can_explain")),
                    can_transfer=bool(dims.get("can_transfer")),
                ),
                score=proj.score,
                algorithm_version=proj.algorithm_version,
                algorithm_state=proj.algorithm_state,
                version=proj.version,
                mastered=proj.mastered,
                skip_allowed=False,
                layers_met=list(proj.layers_met),
                advisory=ADVISORY_PROVISIONAL,
            )
        )
    return MasteryMapResponse(
        items=items,
        algorithm_version=ALGORITHM_VERSION,
        algorithm_state=ALGORITHM_STATE,
        advisory=ADVISORY_PROVISIONAL,
    )


@router.post(
    "/me/setup",
    response_model=MeResponse,
    responses=PROFILE_ERROR_RESPONSES,
    summary="Finish new-user setup",
    description="Nickname, password, and at least one tech direction. Not a profile editor.",
)
def post_me_setup(
    body: SetupRequest,
    principal: Principal = Depends(require_user),
) -> MeResponse:
    users = get_user_store()
    user = users.get(principal.user_id)
    if user is None:
        raise AppError(code="UNAUTHENTICATED", message="Authentication required", status_code=401)
    if user.setup_completed_at is not None:
        raise AppError(
            code="VERSION_CONFLICT",
            message="Account setup is already complete",
            status_code=409,
        )
    nickname = body.display_name.strip()
    if not nickname:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Nickname is required",
            status_code=400,
            details={"field": "display_name"},
        )
    passwords_match(body.password, body.password_confirm)
    validate_setup_password(body.password)
    directions = list(dict.fromkeys(body.tech_directions))
    if not directions or any(item not in _TECH_DIRECTIONS for item in directions):
        raise AppError(
            code="VALIDATION_ERROR",
            message="Choose at least one tech direction",
            status_code=400,
            details={"field": "tech_directions"},
        )
    saved = users.save_setup(
        user.user_id,
        display_name=nickname,
        password_hash=hash_password(body.password),
        tech_directions=directions,
    )
    return MeResponse(
        user_id=saved.user_id,
        display_name=saved.display_name,
        email=saved.email,
        workspace_id=saved.user_id,
        setup_complete=True,
        tech_directions=list(saved.tech_directions),
    )


@router.post(
    "/me/password-reset-requests",
    response_model=SentResponse,
    status_code=202,
    responses=PROFILE_ERROR_RESPONSES,
    summary="Email a password reset link to the signed-in account",
)
def request_password_reset(
    principal: Principal = Depends(require_user),
    settings: Settings = Depends(get_settings),
) -> SentResponse:
    users = get_user_store()
    user = users.get(principal.user_id)
    if user is None or not user.email:
        raise AppError(code="UNAUTHENTICATED", message="Authentication required", status_code=401)
    if user.setup_completed_at is None:
        raise AppError(
            code="SETUP_REQUIRED",
            message="Finish account setup before resetting a password",
            status_code=403,
        )
    token = new_reset_token()
    try:
        get_credential_store().put_reset(
            user_id=user.user_id,
            token=token,
            ttl=RESET_TTL_SECONDS,
        )
    except CredentialStoreUnavailableError as exc:
        raise AppError(
            code="REDIS_UNAVAILABLE",
            message="Session store unavailable",
            status_code=503,
        ) from exc
    origin = settings.public_app_origin.rstrip("/")
    link = f"{origin}/zh/reset-password?token={quote(token)}"
    get_mailer(settings).send(
        MailMessage(
            to=user.email,
            subject="设置密码",
            text=(
                "打开下面的链接设置新密码（约 30 分钟内有效）：\n"
                f"{link}\n"
                "如果链接失效，请先登录，再从个人中心重新发送。\n"
            ),
        )
    )
    return SentResponse()
