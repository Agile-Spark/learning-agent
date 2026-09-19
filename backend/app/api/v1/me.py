"""Current-user profile routes (T1.1 /me + points; T1.2 profile; T5.3 mastery)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request

from app.api.v1.schemas import (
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
from app.application.profile_service import (
    ProfileService,
    get_profile_service,
    profile_to_response_dict,
)
from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES, ErrorResponse, get_request_id
from app.core.users import get_user_store
from app.domain.mastery.models import (
    ADVISORY_PROVISIONAL,
    ALGORITHM_STATE,
    ALGORITHM_VERSION,
)

router = APIRouter(tags=["me"])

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
    return MeResponse(
        user_id=principal.user_id,
        display_name=display_name,
        email=email,
        workspace_id=principal.user_id,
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
    response_model=ProfileChatTurnResponse,
    responses=PROFILE_ERROR_RESPONSES,
    summary="Profile chat turn",
    description=(
        "Appends one intake turn. Without a role → 422 ROLE_REQUIRED. "
        "Uses ModelGateway (MODE=fake in CI; live requires MODEL_*)."
    ),
)
def post_me_profile_chat_turn(
    body: ProfileChatTurnRequest,
    principal: Principal = Depends(require_user),
    service: ProfileService = Depends(get_profile_service),
) -> ProfileChatTurnResponse:
    result = service.append_chat_turn(principal.user_id, body.message)
    pending = None
    if result.pending_draft is not None:
        pending = PendingDraftSummary.model_validate(result.pending_draft)
    return ProfileChatTurnResponse(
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
    response_model=ProfileRegenerateResponse,
    responses=PROFILE_ERROR_RESPONSES,
    summary="Regenerate profile summary",
    description=(
        "Rewrites the profile summary only. Locale follows the request. "
        "Without a role → 422 ROLE_REQUIRED. Missing locale → 400. "
        "Model failure does not change the profile."
    ),
)
def post_me_profile_regenerate(
    body: ProfileRegenerateRequest | None = None,
    principal: Principal = Depends(require_user),
    service: ProfileService = Depends(get_profile_service),
) -> ProfileRegenerateResponse:
    result = service.regenerate(
        principal.user_id, locale=body.locale if body is not None else None
    )
    return ProfileRegenerateResponse(
        profile=ProfileResponse.model_validate(
            profile_to_response_dict(result.profile)
        ),
        job_id=result.job_id,
        status=result.status,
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
