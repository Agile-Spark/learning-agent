"""Data rights (export / delete) routes (T0.2 OpenAPI stubs)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.schemas import DataRequestResponse
from app.core.errors import OPENAPI_ERROR_RESPONSES, not_implemented

router = APIRouter(tags=["data_rights"])


@router.get(
    "/me/data-requests/{request_id}",
    response_model=DataRequestResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Get data-rights request status",
    description=(
        "Representative data-rights path. Deletion product copy: main system "
        "usually reaches terminal state within 72h; backups/vendor copies not "
        "instant (北辰决议)."
    ),
)
def get_data_request(request_id: str) -> DataRequestResponse:
    _ = request_id
    raise not_implemented("GET /me/data-requests/{request_id}")
