"""Practice + sandbox result recording (T5.1; real sandbox → T6)."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any

from app.core.auth import Principal, ensure_owner
from app.core.errors import AppError
from app.core.evidence import EvidenceStore, get_evidence_store
from app.core.goals import hash_request_body
from app.core.practice import (
    PracticeIdempotencyRecord,
    PracticeSession,
    PracticeStore,
    SandboxRunRecord,
    get_practice_store,
    utc_now,
)
from app.domain.assessment.engine import (
    cannot_override_with_model,
    evaluate_can_do,
)
from app.domain.assessment.models import (
    EvidenceCandidate,
    ModelSuggestion,
    RuleEvalInput,
    RuleVerdict,
)

CREATE_PRACTICE_ROUTE = "POST /practices"
RECORD_RUN_ROUTE = "POST /practices/{practice_id}/runs"
EVENT_SANDBOX_RECORDED = "practice.sandbox_result_recorded"
EVENT_FAILED_NO_MASTERY = "practice.failed_no_mastery"


def new_practice_id() -> str:
    return f"prc_{secrets.token_urlsafe(12)}"


def new_run_id() -> str:
    return f"srun_{secrets.token_urlsafe(12)}"


def new_evidence_id() -> str:
    return f"evc_{secrets.token_urlsafe(12)}"


@dataclass
class RecordRunResult:
    run: SandboxRunRecord
    verdict: RuleVerdict
    evidence: EvidenceCandidate | None
    request_id: str


class PracticeService:
    """Create practice sessions and record mock sandbox / rule results."""

    def __init__(
        self,
        store: PracticeStore | None = None,
        evidence_store: EvidenceStore | None = None,
    ) -> None:
        self._store = store or get_practice_store()
        self._evidence = evidence_store or get_evidence_store()

    def create_practice(
        self,
        principal: Principal,
        *,
        title: str,
        goal_id: str | None = None,
        node_id: str | None = None,
        thread_id: str | None = None,
        language: str | None = None,
        idempotency_key: str,
        request_id: str,
    ) -> tuple[PracticeSession, int]:
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )
        clean_title = title.strip()
        if not clean_title:
            raise AppError(
                code="VALIDATION_ERROR",
                message="title must not be blank",
                status_code=400,
                details={"field": "title"},
            )

        body = {
            "title": clean_title,
            "goal_id": goal_id,
            "node_id": node_id,
            "thread_id": thread_id,
            "language": language,
        }
        body_hash = hash_request_body(body)
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if existing.route != CREATE_PRACTICE_ROUTE:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key already used for a different operation",
                    status_code=409,
                    details={"key": key, "route": existing.route},
                )
            if existing.request_hash != body_hash:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with a different request body",
                    status_code=409,
                    details={"key": key},
                )
            session = self._store.get_session(existing.resource_id)
            if session is None:
                raise AppError(
                    code="INTERNAL_ERROR",
                    message="Idempotent practice missing",
                    status_code=500,
                )
            return session, existing.response_status

        session = PracticeSession(
            id=new_practice_id(),
            user_id=principal.user_id,
            title=clean_title,
            goal_id=goal_id,
            node_id=node_id,
            thread_id=thread_id,
            language=language,
        )
        stored = self._store.put_session(session)
        self._store.put_idempotency(
            PracticeIdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=CREATE_PRACTICE_ROUTE,
                resource_id=stored.id,
                response_status=201,
                response_body=stored.to_dict(),
            )
        )
        _ = request_id
        return stored, 201

    def get_practice(
        self, principal: Principal, practice_id: str
    ) -> PracticeSession:
        session = self._store.get_session(practice_id)
        if session is None:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(session.user_id, principal)
        return session

    def record_sandbox_run(
        self,
        principal: Principal,
        practice_id: str,
        *,
        rule_eval: dict[str, Any],
        model_suggestion: dict[str, Any] | None = None,
        idempotency_key: str,
        request_id: str,
    ) -> tuple[RecordRunResult, int]:
        """Evaluate mock sandbox/rule input and emit practice events.

        Only when rules pass: write provisional can_do EvidenceCandidate and
        event ``practice.sandbox_result_recorded``. Failures →
        ``practice.failed_no_mastery`` with no can_do evidence and no mastery.
        """
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )

        session = self.get_practice(principal, practice_id)
        body = {
            "rule_eval": rule_eval,
            "model_suggestion": model_suggestion,
        }
        body_hash = hash_request_body(body)
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if (
                existing.route != RECORD_RUN_ROUTE
                or existing.resource_id != practice_id
            ):
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key already used for a different operation",
                    status_code=409,
                    details={"key": key, "route": existing.route},
                )
            if existing.request_hash != body_hash:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with a different request body",
                    status_code=409,
                    details={"key": key},
                )
            run = self._store.get_run(str(existing.response_body.get("id") or ""))
            if run is None:
                raise AppError(
                    code="INTERNAL_ERROR",
                    message="Idempotent run missing",
                    status_code=500,
                )
            evidence = (
                self._evidence.get(run.evidence_candidate_id)
                if run.evidence_candidate_id
                else None
            )
            verdict = RuleVerdict(
                passed=bool(run.verdict.get("passed")),
                failed_checks=(),
                reason_codes=tuple(
                    str(c) for c in (run.verdict.get("reason_codes") or [])
                ),
            )
            return (
                RecordRunResult(
                    run=run,
                    verdict=verdict,
                    evidence=evidence,
                    request_id=request_id,
                ),
                existing.response_status,
            )

        parsed = RuleEvalInput.from_mapping(rule_eval)
        if parsed is None:
            raise AppError(
                code="VALIDATION_ERROR",
                message="rule_eval must include at least one check",
                status_code=400,
                details={"field": "rule_eval"},
            )

        suggestion = ModelSuggestion.from_mapping(model_suggestion)
        raw = evaluate_can_do(parsed)
        verdict = cannot_override_with_model(raw, suggestion)

        run_id = new_run_id()
        evidence_out: EvidenceCandidate | None = None
        if verdict.passed:
            event_type = EVENT_SANDBOX_RECORDED
            status = "succeeded"
            evidence_out = EvidenceCandidate(
                id=new_evidence_id(),
                layer="can_do",
                status="provisional",
                source_event=EVENT_SANDBOX_RECORDED,
                practice_run_id=run_id,
                practice_id=session.id,
                thread_id=session.thread_id,
                goal_id=session.goal_id,
                node_id=session.node_id,
                user_id=principal.user_id,
                reason_codes=verdict.reason_codes,
            )
            self._evidence.put(evidence_out)
        else:
            event_type = EVENT_FAILED_NO_MASTERY
            status = "failed"

        run = SandboxRunRecord(
            id=run_id,
            practice_id=session.id,
            user_id=principal.user_id,
            status=status,
            verdict=verdict.to_dict(),
            event_type=event_type,
            evidence_candidate_id=evidence_out.id if evidence_out else None,
            goal_id=session.goal_id,
            node_id=session.node_id,
            thread_id=session.thread_id,
            result_json={
                "rule_eval": rule_eval,
                "model_suggestion": model_suggestion,
            },
        )
        stored_run = self._store.put_run(run)

        event_payload = {
            "event_type": event_type,
            "practice_run_id": stored_run.id,
            "practice_id": session.id,
            "user_id": principal.user_id,
            "goal_id": session.goal_id,
            "node_id": session.node_id,
            "thread_id": session.thread_id,
            "verdict": verdict.to_dict(),
            "evidence_candidate_id": evidence_out.id if evidence_out else None,
            "occurred_at": utc_now().isoformat(),
            "request_id": request_id,
        }
        self._store.append_event(event_payload)

        response_body = {
            **stored_run.to_dict(),
            "request_id": request_id,
        }
        self._store.put_idempotency(
            PracticeIdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=RECORD_RUN_ROUTE,
                resource_id=practice_id,
                response_status=200,
                response_body=response_body,
            )
        )
        return (
            RecordRunResult(
                run=stored_run,
                verdict=verdict,
                evidence=evidence_out,
                request_id=request_id,
            ),
            200,
        )

    def get_run(
        self, principal: Principal, practice_id: str, run_id: str
    ) -> SandboxRunRecord:
        session = self.get_practice(principal, practice_id)
        run = self._store.get_run(run_id)
        if run is None or run.practice_id != session.id:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(run.user_id, principal)
        return run


_practice_service = PracticeService()


def get_practice_service() -> PracticeService:
    return _practice_service


def reset_practice_service_for_tests(
    service: PracticeService | None = None,
) -> PracticeService:
    global _practice_service
    _practice_service = service or PracticeService()
    return _practice_service


def practice_to_response(session: PracticeSession) -> dict[str, Any]:
    return {
        "id": session.id,
        "user_id": session.user_id,
        "goal_id": session.goal_id,
        "node_id": session.node_id,
        "title": session.title,
        "language": session.language,
    }


def run_to_response(result: RecordRunResult) -> dict[str, Any]:
    run = result.run
    payload: dict[str, Any] = {
        "id": run.id,
        "practice_id": run.practice_id,
        "status": run.status,
        "event_type": run.event_type,
        "verdict": dict(run.verdict),
        "evidence_candidate_id": run.evidence_candidate_id,
        "goal_id": run.goal_id,
        "node_id": run.node_id,
        "thread_id": run.thread_id,
        "request_id": result.request_id,
        # Explicit non-claim for T5.3 boundary.
        "mastery_updated": False,
    }
    if result.evidence is not None:
        payload["evidence_candidate"] = result.evidence.to_dict()
    return payload
