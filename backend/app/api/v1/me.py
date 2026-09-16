"""Current-user profile routes (T1.1 /me + points; T1.2 profile role + chat)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.v1.schemas import (
    MeResponse,
    PointsResponse,
    ProfileChatModelMeta,
    ProfileChatTurnRequest,
    ProfileChatTurnResponse,
    ProfileChatUsage,
    ProfileRegenerateResponse,
    ProfileResponse,
    ProfileRolePutRequest,
)
from app.application.profile_service import (
    ProfileService,
    get_profile_service,
    profile_to_response_dict,
)
from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES, ErrorResponse
from app.core.users import get_user_store

router = APIRouter(tags=["me"])

PROFILE_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    400: {
        "model": ErrorResponse,
        "description": "Validation failed (`VALIDATION_ERROR`).",
    },
    422: {
        "model": ErrorResponse,
        "description": (
            "Role not set (`ROLE_REQUIRED`) or state transition denied "
            "(`STATE_TRANSITION_DENIED`)."
        ),
    },
}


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
        "T1.2 returns a mock assistant template (no live LLM)."
    ),
)
def post_me_profile_chat_turn(
    body: ProfileChatTurnRequest,
    principal: Principal = Depends(require_user),
    service: ProfileService = Depends(get_profile_service),
) -> ProfileChatTurnResponse:
    result = service.append_chat_turn(principal.user_id, body.message)
    return ProfileChatTurnResponse(
        user_message=result.user_message,
        assistant_message=result.assistant_message,
        profile=ProfileResponse.model_validate(
            profile_to_response_dict(result.profile)
        ),
        model=ProfileChatModelMeta(
            gateway_role=result.gateway_role,
            model_policy_ref=result.model_policy_ref,
        ),
        usage=ProfileChatUsage(budget_role=result.budget_role),
    )


@router.post(
    "/me/profile/regenerate",
    response_model=ProfileRegenerateResponse,
    responses=PROFILE_ERROR_RESPONSES,
    summary="Regenerate profile summary",
    description=(
        "Resets chat history and writes a placeholder summary. "
        "Without a role → 422 ROLE_REQUIRED. Completes synchronously with a "
        "job_id placeholder for future async workers."
    ),
)
def post_me_profile_regenerate(
    principal: Principal = Depends(require_user),
    service: ProfileService = Depends(get_profile_service),
) -> ProfileRegenerateResponse:
    result = service.regenerate(principal.user_id)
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
