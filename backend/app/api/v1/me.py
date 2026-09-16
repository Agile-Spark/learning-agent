"""Current-user profile routes (T0.2 OpenAPI stubs)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.schemas import MeResponse, PointsResponse, ProfileResponse
from app.core.errors import OPENAPI_ERROR_RESPONSES, not_implemented

router = APIRouter(tags=["me"])


@router.get(
    "/me",
    response_model=MeResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Current user basics",
    description="Returns the authenticated subject. Auth wiring lands in T1.1.",
)
def get_me() -> MeResponse:
    """Stub — schema frozen for contract tests."""
    raise not_implemented("GET /me")


@router.get(
    "/me/profile",
    response_model=ProfileResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Learner profile summary",
    description="Role must be set before profile Chat (T1.2).",
)
def get_me_profile() -> ProfileResponse:
    raise not_implemented("GET /me/profile")


@router.get(
    "/me/points",
    response_model=PointsResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Points (read-only)",
    description=(
        "MVP 积分纯展示：无支付、扣减、兑换或用积分改学习路径。"
        "Recharge UI may exist but must not call a mutation API."
    ),
)
def get_me_points() -> PointsResponse:
    raise not_implemented("GET /me/points")
