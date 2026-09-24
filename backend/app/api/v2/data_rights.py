"""Data rights (export / delete) routes — T8.1 process-local MVP."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import Response as StarletteResponse

from app.api.v2.schemas import (
    DataRequestResponse,
    DeletionCreateRequest,
)
from app.application.data_rights_service import (
    DataRightsService,
    get_data_rights_service,
    record_to_response,
)
from app.core.auth import Principal, require_user
from app.core.data_rights import DataRequestRecord
from app.core.errors import OPENAPI_ERROR_RESPONSES, ErrorResponse

router = APIRouter(tags=["data_rights"])

IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        description="UUID idempotency key required for write operations.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    ),
]

DATA_RIGHTS_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    400: {
        "model": ErrorResponse,
        "description": "Validation failed (`VALIDATION_ERROR`).",
    },
    409: {
        "model": ErrorResponse,
        "description": (
            "Idempotency conflict (`IDEMPOTENCY_CONFLICT`) or "
            "deletion freeze (`DELETION_IN_PROGRESS`)."
        ),
    },
}


def _to_response(record: DataRequestRecord) -> DataRequestResponse:
    return DataRequestResponse.model_validate(record_to_response(record))


@router.post(
    "/me/data-rights/export",
    response_model=DataRequestResponse,
    status_code=202,
    responses=DATA_RIGHTS_ERROR_RESPONSES,
    summary="Request user data export",
    description=(
        "Creates an async export request (process-local simulation). "
        "Returns 202 with progress fields. Package omits secrets/session tokens. "
        "Requires CSRF + Idempotency-Key. Download via authenticated "
        "GET /me/data-rights/requests/{id}/download (short TTL; no long-lived token in URL)."
    ),
)
def create_export(
    response: Response,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: DataRightsService = Depends(get_data_rights_service),
) -> DataRequestResponse:
    record, status = service.create_export(
        principal, idempotency_key=idempotency_key
    )
    response.status_code = status
    return _to_response(record)


@router.post(
    "/me/data-rights/deletion",
    response_model=DataRequestResponse,
    status_code=202,
    responses=DATA_RIGHTS_ERROR_RESPONSES,
    summary="Request account deletion",
    description=(
        "Secondary confirmation required (`confirm: DELETE`). "
        "Sets DELETION_IN_PROGRESS and freezes learner write paths. "
        "Process-local purge of in-memory stores; emits deletion.completed "
        "with minimal audit proof (no payload原文). "
        "Product SLA: main system usually terminal within 72h; "
        "backups/vendor copies not instant. Requires CSRF + Idempotency-Key."
    ),
)
def create_deletion(
    body: DeletionCreateRequest,
    response: Response,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: DataRightsService = Depends(get_data_rights_service),
) -> DataRequestResponse:
    record, status = service.create_deletion(
        principal,
        confirm=body.confirm,
        idempotency_key=idempotency_key,
    )
    response.status_code = status
    return _to_response(record)


@router.get(
    "/me/data-rights/requests/{request_id}",
    response_model=DataRequestResponse,
    responses=OPENAPI_ERROR_RESPONSES,
    summary="Get data-rights request status",
    description=(
        "Owner-scoped progress for export or deletion. Cross-user → 404. "
        "Deletion product copy: main system usually reaches terminal state "
        "within 72h; backups/vendor copies not instant (北辰决议). "
        "MVP storage_mode=process_local_simulation."
    ),
)
def get_data_request(
    request_id: str,
    principal: Principal = Depends(require_user),
    service: DataRightsService = Depends(get_data_rights_service),
) -> DataRequestResponse:
    record = service.get_request(principal, request_id)
    return _to_response(record)


@router.get(
    "/me/data-rights/requests/{request_id}/download",
    responses={
        **OPENAPI_ERROR_RESPONSES,
        200: {
            "description": "Export package bytes (application/json).",
            "content": {"application/json": {}},
        },
        422: {
            "model": ErrorResponse,
            "description": "Export not ready (`STATE_TRANSITION_DENIED`).",
        },
    },
    summary="Download export package (authenticated)",
    description=(
        "Requires authenticated session cookie + owner match. "
        "Cross-user → 404 (no existence leak). Short TTL (config ≤15m). "
        "Expired → 404. Must not embed long-lived session tokens in the URL."
    ),
    response_class=StarletteResponse,
)
def download_data_request(
    request_id: str,
    principal: Principal = Depends(require_user),
    service: DataRightsService = Depends(get_data_rights_service),
) -> StarletteResponse:
    content, content_type, filename = service.download_export(
        principal, request_id
    )
    return StarletteResponse(
        content=content,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
