"""Practice playground routes (T5.1 sandbox/rule result recording)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request, Response

from app.api.v1.schemas import (
    PracticeCreateRequest,
    PracticeResponse,
    PracticeRunRequest,
    PracticeRunResponse,
)
from app.application.practice_service import (
    PracticeService,
    RecordRunResult,
    get_practice_service,
    practice_to_response,
    run_to_response,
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


@router.post(
    "/practices",
    response_model=PracticeResponse,
    status_code=201,
    responses=PRACTICE_ERROR_RESPONSES,
    summary="Create practice session",
    description=(
        "Creates a practice session optionally linked to goal/node/thread. "
        "Requires Idempotency-Key and CSRF. Real sandbox isolation is T6; "
        "T5.1 records mock rule/sandbox results via POST .../runs."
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
    return PracticeResponse.model_validate(practice_to_response(session))


@router.post(
    "/practices/{practice_id}/runs",
    response_model=PracticeRunResponse,
    responses=PRACTICE_ERROR_RESPONSES,
    summary="Record sandbox / rule result",
    description=(
        "Accepts mock sandbox test results (or expected_output / option_choice) "
        "and runs the can_do rule engine. On pass: emits "
        "`practice.sandbox_result_recorded` and a provisional can_do evidence "
        "candidate. On fail: `practice.failed_no_mastery` with no can_do "
        "evidence and no mastery write. Model suggestions cannot override "
        "rule failure (`RULE_PRIORITY_CAN_DO`). Requires Idempotency-Key + CSRF."
    ),
)
def record_practice_run(
    practice_id: str,
    body: PracticeRunRequest,
    response: Response,
    request: Request,
    idempotency_key: IdempotencyKeyHeader,
    principal: Principal = Depends(require_user),
    service: PracticeService = Depends(get_practice_service),
) -> PracticeRunResponse:
    result, status = service.record_sandbox_run(
        principal,
        practice_id,
        rule_eval=body.rule_eval,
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
    summary="Get sandbox / rule run",
    description="Fetch a recorded run. Cross-user → 404.",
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
    return PracticeRunResponse.model_validate(
        run_to_response(
            RecordRunResult(
                run=run,
                verdict=_verdict_from_run(run.verdict),
                evidence=evidence,
                request_id=get_request_id(request),
            )
        )
    )
