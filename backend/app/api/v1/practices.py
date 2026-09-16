"""Practice playground routes (T0.2 OpenAPI stubs)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.schemas import PracticeResponse
from app.core.errors import OPENAPI_ERROR_RESPONSES, not_implemented

router = APIRouter(tags=["practices"])


@router.get(
    "/practices/{practice_id}",
    response_model=PracticeResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Get practice session",
    description="Representative practice path for OpenAPI freeze (full CRUD in later tasks).",
)
def get_practice(practice_id: str) -> PracticeResponse:
    _ = practice_id
    raise not_implemented("GET /practices/{practice_id}")
