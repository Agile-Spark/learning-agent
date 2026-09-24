"""Practice playground routes (T6.2 — snapshots, 202 runs, mock sandbox)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from app.api.v2.schemas import (
    PracticeCodePutRequest,
    PracticeCodeSnapshotResponse,
    PracticeCreateRequest,
    PracticeListResponse,
    PracticeResponse,
    PracticeRunRequest,
    PracticeRunResponse,
    PracticeSnapshotListResponse,
    PracticeSnapshotSource,
)
from app.application.practice_service import (
    PracticeService,
    RecordRunResult,
    get_practice_service,
    practice_to_response,
    run_to_response,
    snapshot_to_response,
)
from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES, ErrorResponse, get_request_id
from app.core.evidence import get_evidence_store
from app.domain.assessment.models import FailedCheck, RuleVerdict

router = APIRouter(tags=["practices"])

IdempotencyKeyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        description="UUID idempotency key required for write operations.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    ),
]

PRACTICE_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
    400: {
        "model": ErrorResponse,
        "description": "Validation failed (`VALIDATION_ERROR`).",
    },
    409: {
        "model": ErrorResponse,
        "description": "Idempotency conflict (`IDEMPOTENCY_CONFLICT`).",
    },
}


def _verdict_from_run(verdict: dict[str, Any]) -> RuleVerdict:
    failures = tuple(
        FailedCheck(
            check_id=str(c.get("check_id") or ""),
            reason_code=str(c.get("reason_code") or ""),
            detail=str(c["detail"]) if c.get("detail") is not None else None,
        )
        for c in (verdict.get("failed_checks") or [])
        if isinstance(c, dict)
    )
    return RuleVerdict(
        passed=bool(verdict.get("passed")),
        failed_checks=failures,
        reason_codes=tuple(str(c) for c in (verdict.get("reason_codes") or [])),
    )


@router.get(
    "/me/practices",
    response_model=PracticeListResponse,
    responses=PRACTICE_ERROR_RESPONSES,
    summary="List my practice sessions",
    description=(
        "Cursor-paginated practice records for the authenticated subject "
        "(newest first). Cross-user isolation via owner filter."
    ),
    tags=["practices", "me"],
)
def list_my_practices(
    principal: Principal = Depends(require_user),
    service: PracticeService = Depends(get_practice_service),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> PracticeListResponse:
    items, next_cursor = service.list_practices(
        principal, limit=limit, cursor=cursor
    )
    return PracticeListResponse(
        items=[
            PracticeResponse.model_validate(practice_to_response(s)) for s in items
        ],
        next_cursor=next_cursor,
    )


@router.post(
    "/practices",
    response_model=PracticeResponse,
    status_code=201,
    responses=PRACTICE_ERROR_RESPONSES,
    summary="Create practice session",
    description=(
        "Creates a practice session optionally linked to goal/node/thread. "
        "Requires Idempotency-Key and CSRF. Real sandbox isolation is T6.1; "
        "T6.2 uses mock sandbox via POST .../runs (202)."
    ),
)
def create_practice(
    body: PracticeCreateRequest,
    response: Response,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: PracticeService = Depends(get_practice_service),
) -> PracticeResponse:
    session, status = service.create_practice(
        principal,
        title=body.title,
        goal_id=body.goal_id,
        node_id=body.node_id,
        thread_id=body.thread_id,
        language=body.language,
        idempotency_key=idempotency_key,
        request_id=get_request_id(request),
    )
    response.status_code = status
    return PracticeResponse.model_validate(practice_to_response(session))


@router.get(
    "/practices/{practice_id}",
    response_model=PracticeResponse,
    responses=PRACTICE_ERROR_RESPONSES,
    summary="Get practice session",
    description="Practice session snapshot. Cross-user → 404.",
)
def get_practice(
    practice_id: str,
    principal: Principal = Depends(require_user),
    service: PracticeService = Depends(get_practice_service),
) -> PracticeResponse:
    session = service.get_practice(principal, practice_id)
    payload = practice_to_response(session)
    payload["source"] = service.latest_source(principal, session)
    return PracticeResponse.model_validate(payload)


@router.get(
    "/practices/{practice_id}/snapshots",
    response_model=PracticeSnapshotListResponse,
    responses=PRACTICE_ERROR_RESPONSES,
    summary="List saved code snapshots",
    description=(
        "Owner-only history for one practice, newest first. "
        "Each save keeps an immutable snapshot. Cross-user → 404."
    ),
)
def list_practice_snapshots(
    practice_id: str,
    principal: Principal = Depends(require_user),
    service: PracticeService = Depends(get_practice_service),
) -> PracticeSnapshotListResponse:
    snaps = service.list_snapshot_sources(principal, practice_id)
    return PracticeSnapshotListResponse(
        items=[
            PracticeSnapshotSource(
                id=snap.id,
                language=snap.language,
                content=snap.content,
                created_at=snap.created_at,
            )
            for snap in snaps
        ]
    )


@router.put(
    "/practices/{practice_id}/code",
    response_model=PracticeCodeSnapshotResponse,
    responses=PRACTICE_ERROR_RESPONSES,
    summary="Save immutable code snapshot",
    description=(
        "Creates an immutable code_snapshot (object_key / checksum / language). "
        "Content is held in-process for T6.2 (not real object storage). "
        "Requires Idempotency-Key and CSRF."
    ),
)
def put_practice_code(
    practice_id: str,
    body: PracticeCodePutRequest,
    response: Response,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: PracticeService = Depends(get_practice_service),
) -> PracticeCodeSnapshotResponse:
    snapshot, status = service.save_code(
        principal,
        practice_id,
        content=body.content,
        language=body.language,
        idempotency_key=idempotency_key,
        request_id=get_request_id(request),
    )
    response.status_code = status
    return PracticeCodeSnapshotResponse.model_validate(
        snapshot_to_response(snapshot)
    )


@router.post(
    "/practices/{practice_id}/runs",
    response_model=PracticeRunResponse,
    status_code=202,
    responses={
        **PRACTICE_ERROR_RESPONSES,
        202: {
            "model": PracticeRunResponse,
            "description": "Run accepted; poll GET .../runs/{run_id}.",
        },
    },
    summary="Submit sandbox run",
    description=(
        "Accepts a run → **202** + ``run_id``. Mock sandbox advances "
        "queued→running→terminal synchronously (T6.2; real worker → T6.1). "
        "On pass: ``practice.sandbox_result_recorded`` + provisional can_do "
        "candidate. On fail/timeout: ``practice.failed_no_mastery``. "
        "Model cannot override rule failure. Requires Idempotency-Key + CSRF."
    ),
)
def submit_practice_run(
    practice_id: str,
    body: PracticeRunRequest,
    response: Response,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: PracticeService = Depends(get_practice_service),
) -> PracticeRunResponse:
    result, status = service.submit_run(
        principal,
        practice_id,
        rule_eval=body.rule_eval,
        fixture=body.fixture,
        snapshot_id=body.snapshot_id,
        model_suggestion=body.model_suggestion,
        idempotency_key=idempotency_key,
        request_id=get_request_id(request),
    )
    response.status_code = status
    return PracticeRunResponse.model_validate(run_to_response(result))


@router.get(
    "/practices/{practice_id}/runs/{run_id}",
    response_model=PracticeRunResponse,
    responses=PRACTICE_ERROR_RESPONSES,
    summary="Get sandbox run",
    description="Poll run status / result. Cross-user → 404.",
)
def get_practice_run(
    practice_id: str,
    run_id: str,
    request: Request,
    principal: Principal = Depends(require_user),
    service: PracticeService = Depends(get_practice_service),
) -> PracticeRunResponse:
    run = service.get_run(principal, practice_id, run_id)
    evidence = (
        get_evidence_store().get(run.evidence_candidate_id)
        if run.evidence_candidate_id
        else None
    )
    verdict = _verdict_from_run(run.verdict) if run.verdict else None
    return PracticeRunResponse.model_validate(
        run_to_response(
            RecordRunResult(
                run=run,
                verdict=verdict,
                evidence=evidence,
                request_id=get_request_id(request),
            )
        )
    )
