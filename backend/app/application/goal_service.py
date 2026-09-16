"""Goal use cases (T2.1 clarify + T2.2 diagnostic)."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any

from app.core.auth import Principal, ensure_owner
from app.core.errors import AppError
from app.core.goals import (
    GoalStore,
    IdempotencyRecord,
    get_goal_store,
    goal_to_response_dict,
    hash_request_body,
)
from app.domain.diagnostic.bank_v0_mock import (
    BANK_REF,
    BANK_VERSION,
    QUESTIONS_BY_ID,
    REQUIRED_QUESTION_COUNT,
)
from app.domain.diagnostic.engine import (
    aggregate_capability,
    expected_question_id,
    grade_answer,
    misconceptions_for_result,
    question_to_public,
)
from app.domain.diagnostic.models import AnswerRecord, DiagnosticSnapshot
from app.domain.goal.clarify import apply_clarify_answers, initial_parse
from app.domain.goal.models import GoalEntity, utc_now
from app.domain.goal.status import (
    GoalStatus,
    assert_clarify_allowed,
    assert_diagnostic_answer_allowed,
    assert_diagnostic_enter_allowed,
    assert_transition,
)

CREATE_ROUTE = "POST /goals"
CLARIFY_ROUTE = "POST /goals/{goal_id}/clarify"
DIAGNOSTIC_ANSWER_ROUTE = "POST /goals/{goal_id}/diagnostic/answers"

DIAGNOSTIC_MODEL_META: dict[str, Any] = {
    "gateway_role": "diagnostic",
    "prompt_ref": {"id": "diagnostic_rule", "version": "0.1.0"},
    "model_policy_ref": BANK_REF,
    "response_schema": "DiagnosticGradeV1",
    "risk_tier": "low",
}

DIAGNOSTIC_USAGE: dict[str, Any] = {
    "input_tokens": 0,
    "output_tokens": 0,
    "cost_usd": 0.0,
    "budget_role": "diagnostic",
    "counted_toward_turn_budget": True,
}


def new_goal_id() -> str:
    return f"goal_{secrets.token_urlsafe(16)}"


@dataclass(frozen=True, slots=True)
class ClarifyResult:
    goal: GoalEntity
    ambiguities: list[str]
    next_question: str | None
    next_field: str | None
    confirmed_fields: list[str]


@dataclass(frozen=True, slots=True)
class DiagnosticSessionView:
    goal: GoalEntity
    snapshot: DiagnosticSnapshot
    current_item: dict[str, Any] | None


@dataclass(frozen=True, slots=True)
class DiagnosticAnswerView:
    goal: GoalEntity
    snapshot: DiagnosticSnapshot
    question_id: str
    result: dict[str, Any]
    next_item: dict[str, Any] | None
    misconceptions_incremental: list[dict[str, Any]]


def _require_tech_topic(goal: GoalEntity) -> None:
    """DIAG-ENTER-2 default: only ``tech_topic`` must be confirmed (待确认 Q1)."""
    snap = goal.clarify_snapshot()
    if "tech_topic" in snap.confirmed and snap.confirmed["tech_topic"].strip():
        return
    raise AppError(
        code="STATE_TRANSITION_DENIED",
        message="tech_topic must be confirmed before entering diagnostic",
        status_code=422,
        details={"missing": ["tech_topic"]},
    )


def _load_snapshot(goal: GoalEntity) -> DiagnosticSnapshot | None:
    return DiagnosticSnapshot.from_dict(goal.diagnostic_json)


def _current_public_item(snapshot: DiagnosticSnapshot) -> dict[str, Any] | None:
    if snapshot.session_status == "completed":
        return None
    qid = expected_question_id(snapshot.answered_count)
    if qid is None:
        return None
    question = QUESTIONS_BY_ID.get(qid)
    if question is None:
        return None
    return question_to_public(question)


class GoalService:
    """Application service for learning goals."""

    def __init__(self, store: GoalStore | None = None) -> None:
        self._store = store or get_goal_store()

    def create_draft(
        self,
        principal: Principal,
        *,
        raw_text: str,
        idempotency_key: str,
    ) -> tuple[GoalEntity, int]:
        """Create a draft goal. Returns ``(goal, http_status)`` (201 or 200 replay)."""
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )

        body_hash = hash_request_body({"raw_text": raw_text})
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if existing.route != CREATE_ROUTE:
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
            goal = self._store.get(existing.goal_id)
            if goal is None or goal.owner_user_id != principal.user_id:
                raise AppError(
                    code="NOT_FOUND",
                    message="Resource not found",
                    status_code=404,
                )
            return goal, 200

        text = raw_text.strip()
        if not text:
            raise AppError(
                code="VALIDATION_ERROR",
                message="raw_text must not be blank",
                status_code=400,
                details={"field": "raw_text"},
            )

        snap = initial_parse(text)
        now = utc_now()
        goal = GoalEntity(
            id=new_goal_id(),
            owner_user_id=principal.user_id,
            raw_text=text,
            status=GoalStatus.draft,
            parsed_fields=snap.to_parsed_fields(),
            created_at=now,
            updated_at=now,
        )
        stored = self._store.put(goal)
        self._store.put_idempotency(
            IdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=CREATE_ROUTE,
                goal_id=stored.id,
                response_status=201,
            )
        )
        return stored, 201

    def list_goals(self, principal: Principal) -> list[GoalEntity]:
        return self._store.list_for_owner(principal.user_id)

    def get_goal(self, principal: Principal, goal_id: str) -> GoalEntity:
        goal = self._store.get(goal_id)
        if goal is None:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(goal.owner_user_id, principal)
        return goal

    def clarify(
        self,
        principal: Principal,
        goal_id: str,
        *,
        answers: dict[str, str],
        message: str | None,
        idempotency_key: str,
    ) -> tuple[ClarifyResult, int]:
        """Submit clarification answers; ``draft ↔ clarifying`` only in T2.1."""
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )

        body_hash = hash_request_body(
            {
                "answers": answers,
                "message": message,
            }
        )
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if existing.route != CLARIFY_ROUTE or existing.goal_id != goal_id:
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
            goal = self.get_goal(principal, existing.goal_id)
            snap = goal.clarify_snapshot()
            return (
                ClarifyResult(
                    goal=goal,
                    ambiguities=list(snap.ambiguities),
                    next_question=snap.next_question,
                    next_field=snap.next_field,
                    confirmed_fields=sorted(snap.confirmed.keys()),
                ),
                200,
            )

        goal = self.get_goal(principal, goal_id)
        assert_clarify_allowed(goal.status)

        target = GoalStatus.clarifying
        assert_transition(goal.status, target)
        if goal.status != target:
            goal.status = target
            goal.updated_at = utc_now()

        snap = goal.clarify_snapshot()
        apply_clarify_answers(snap, answers=answers, message=message)
        goal.apply_clarify_snapshot(snap)
        stored = self._store.put(goal)

        self._store.put_idempotency(
            IdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=CLARIFY_ROUTE,
                goal_id=stored.id,
                response_status=200,
            )
        )
        out_snap = stored.clarify_snapshot()
        return (
            ClarifyResult(
                goal=stored,
                ambiguities=list(out_snap.ambiguities),
                next_question=out_snap.next_question,
                next_field=out_snap.next_field,
                confirmed_fields=sorted(out_snap.confirmed.keys()),
            ),
            200,
        )

    def get_or_start_diagnostic(
        self,
        principal: Principal,
        goal_id: str,
    ) -> DiagnosticSessionView:
        """GET diagnostic: enter diagnosing when allowed, else return progress."""
        goal = self.get_goal(principal, goal_id)

        if goal.status == GoalStatus.diagnosing:
            snapshot = _load_snapshot(goal)
            if snapshot is None:
                # Recover empty session without resetting answered progress.
                snapshot = DiagnosticSnapshot.new_session()
                goal.apply_diagnostic_snapshot(snapshot)
                goal = self._store.put(goal)
            return DiagnosticSessionView(
                goal=goal,
                snapshot=snapshot,
                current_item=_current_public_item(snapshot),
            )

        if goal.status == GoalStatus.plan_ready:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Re-diagnosis is not allowed after plan_ready (T2.2)",
                status_code=422,
                details={"from": goal.status.value},
            )

        assert_diagnostic_enter_allowed(goal.status)
        _require_tech_topic(goal)

        target = GoalStatus.diagnosing
        assert_transition(goal.status, target)
        goal.status = target
        goal.updated_at = utc_now()
        snapshot = DiagnosticSnapshot.new_session()
        goal.apply_diagnostic_snapshot(snapshot)
        stored = self._store.put(goal)
        return DiagnosticSessionView(
            goal=stored,
            snapshot=snapshot,
            current_item=_current_public_item(snapshot),
        )

    def submit_diagnostic_answer(
        self,
        principal: Principal,
        goal_id: str,
        *,
        question_id: str,
        answer: dict[str, Any],
        client_answer_id: str | None,
        idempotency_key: str,
    ) -> tuple[DiagnosticAnswerView, int]:
        """POST diagnostic answer; last required item → plan_ready."""
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )

        body_hash = hash_request_body(
            {
                "question_id": question_id,
                "answer": answer,
                "client_answer_id": client_answer_id,
            }
        )
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if existing.route != DIAGNOSTIC_ANSWER_ROUTE or existing.goal_id != goal_id:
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
            goal = self.get_goal(principal, existing.goal_id)
            snapshot = _load_snapshot(goal)
            if snapshot is None:
                raise AppError(
                    code="NOT_FOUND",
                    message="Resource not found",
                    status_code=404,
                )
            record = next(
                (a for a in snapshot.answers if a.question_id == question_id),
                None,
            )
            if record is None:
                raise AppError(
                    code="NOT_FOUND",
                    message="Resource not found",
                    status_code=404,
                )
            next_item = _current_public_item(snapshot)
            return (
                DiagnosticAnswerView(
                    goal=goal,
                    snapshot=snapshot,
                    question_id=question_id,
                    result=record.result.to_dict(),
                    next_item=next_item,
                    misconceptions_incremental=[
                        m.to_dict()
                        for m in misconceptions_for_result(
                            question_id, record.result
                        )
                    ],
                ),
                200,
            )

        goal = self.get_goal(principal, goal_id)
        assert_diagnostic_answer_allowed(goal.status)

        snapshot = _load_snapshot(goal)
        if snapshot is None or snapshot.bank_ref != BANK_REF:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Diagnostic session is not active; call GET /diagnostic first",
                status_code=422,
                details={"goal_status": goal.status.value},
            )
        if snapshot.session_status == "completed":
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Diagnostic session already completed",
                status_code=422,
                details={"session_status": snapshot.session_status},
            )

        expected = expected_question_id(snapshot.answered_count)
        if expected is None:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="No remaining diagnostic questions",
                status_code=422,
            )
        if question_id != expected:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Answers must follow strict question order",
                status_code=422,
                details={"expected_question_id": expected, "got": question_id},
            )

        question = QUESTIONS_BY_ID.get(question_id)
        if question is None:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Unknown question_id for current bank",
                status_code=400,
                details={"question_id": question_id},
            )

        kind = str(answer.get("kind") or "")
        option_id = answer.get("option_id")
        text = answer.get("text")

        if question.item_type == "mcq":
            if kind != "mcq":
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="answer.kind must be mcq for this question",
                    status_code=400,
                    details={"field": "answer.kind"},
                )
            if not isinstance(option_id, str) or not option_id.strip():
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="option_id is required for mcq answers",
                    status_code=400,
                    details={"field": "answer.option_id"},
                )
            option_id = option_id.strip()
            valid_ids = {o.id for o in (question.options or ())}
            if option_id not in valid_ids:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="option_id is not a valid choice for this question",
                    status_code=400,
                    details={"field": "answer.option_id"},
                )
            result = grade_answer(
                question, kind="mcq", option_id=option_id, text=None
            )
            stored_answer = {
                "kind": "mcq",
                "option_id": option_id,
                "text": None,
            }
        elif question.item_type == "short_text":
            if kind != "short_text":
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="answer.kind must be short_text for this question",
                    status_code=400,
                    details={"field": "answer.kind"},
                )
            if not isinstance(text, str):
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="text is required for short_text answers",
                    status_code=400,
                    details={"field": "answer.text"},
                )
            cleaned = text.strip()
            if not cleaned:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="text must not be blank",
                    status_code=400,
                    details={"field": "answer.text"},
                )
            if len(cleaned) > 2000:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="text exceeds maxLength 2000",
                    status_code=400,
                    details={"field": "answer.text"},
                )
            result = grade_answer(
                question, kind="short_text", option_id=None, text=cleaned
            )
            stored_answer = {
                "kind": "short_text",
                "option_id": None,
                "text": cleaned,
            }
        else:
            raise AppError(
                code="INTERNAL_ERROR",
                message="Unsupported item_type in bank",
                status_code=500,
            )

        record = AnswerRecord(
            question_id=question_id,
            answer=stored_answer,
            result=result,
            client_answer_id=client_answer_id,
        )
        snapshot.answers.append(record)

        out_next_item: dict[str, Any] | None
        if snapshot.answered_count >= REQUIRED_QUESTION_COUNT:
            summary, candidates = aggregate_capability(snapshot.answers)
            snapshot.capability_summary = summary
            snapshot.misconceptions_candidates = candidates
            snapshot.session_status = "completed"
            assert_transition(goal.status, GoalStatus.plan_ready)
            goal.status = GoalStatus.plan_ready
            goal.updated_at = utc_now()
            out_next_item = None
        else:
            out_next_item = _current_public_item(snapshot)

        goal.apply_diagnostic_snapshot(snapshot)
        stored = self._store.put(goal)
        self._store.put_idempotency(
            IdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=DIAGNOSTIC_ANSWER_ROUTE,
                goal_id=stored.id,
                response_status=200,
            )
        )
        out_snap = _load_snapshot(stored) or snapshot
        return (
            DiagnosticAnswerView(
                goal=stored,
                snapshot=out_snap,
                question_id=question_id,
                result=result.to_dict(),
                next_item=out_next_item,
                misconceptions_incremental=[
                    m.to_dict() for m in misconceptions_for_result(question_id, result)
                ],
            ),
            200,
        )


_goal_service = GoalService()


def get_goal_service() -> GoalService:
    return _goal_service


def goal_entity_to_response(goal: GoalEntity) -> dict[str, Any]:
    return goal_to_response_dict(goal)


def diagnostic_session_to_response(
    view: DiagnosticSessionView,
    *,
    request_id: str,
) -> dict[str, Any]:
    snap = view.snapshot
    summary = (
        snap.capability_summary.to_dict()
        if snap.capability_summary is not None
        else None
    )
    return {
        "goal_id": view.goal.id,
        "goal_status": view.goal.status.value,
        "bank_ref": snap.bank_ref,
        "bank_version": snap.bank_version or BANK_VERSION,
        "session_status": snap.session_status,
        "answered_count": snap.answered_count,
        "required_question_count": REQUIRED_QUESTION_COUNT,
        "current_item": view.current_item,
        "progress": {"answered_ids": snap.answered_ids},
        "capability_summary": summary,
        "misconceptions_candidates": [
            m.to_dict() for m in snap.misconceptions_candidates
        ],
        "model": dict(DIAGNOSTIC_MODEL_META),
        "request_id": request_id,
    }


def diagnostic_answer_to_response(
    view: DiagnosticAnswerView,
    *,
    request_id: str,
) -> dict[str, Any]:
    snap = view.snapshot
    summary = (
        snap.capability_summary.to_dict()
        if snap.capability_summary is not None
        else None
    )
    misconceptions = (
        [m.to_dict() for m in snap.misconceptions_candidates]
        if snap.session_status == "completed"
        else view.misconceptions_incremental
    )
    return {
        "goal_id": view.goal.id,
        "goal_status": view.goal.status.value,
        "bank_ref": snap.bank_ref,
        "question_id": view.question_id,
        "result": view.result,
        "answered_count": snap.answered_count,
        "required_question_count": REQUIRED_QUESTION_COUNT,
        "session_status": snap.session_status,
        "next_item": view.next_item,
        "capability_summary": summary,
        "misconceptions_candidates": misconceptions,
        "model": dict(DIAGNOSTIC_MODEL_META),
        "usage": dict(DIAGNOSTIC_USAGE),
        "request_id": request_id,
    }
