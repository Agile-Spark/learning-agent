"""Goal use cases (T2.1 clarify + T2.2 diagnostic + T2.3 plan)."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any, NoReturn

from app.core.auth import Principal, ensure_owner
from app.core.config import get_settings
from app.core.data_rights import assert_user_writes_allowed
from app.core.errors import AppError
from app.core.goals import (
    DeletionRequest,
    GoalStore,
    IdempotencyRecord,
    get_goal_store,
    goal_to_response_dict,
    hash_request_body,
)
from app.domain.diagnostic.bank_v0_mock import (
    BANK_REF,
    QUESTIONS_BY_ID,
    REQUIRED_QUESTION_COUNT,
)
from app.domain.diagnostic.engine import (
    expected_question_id,
    question_to_public,
)
from app.domain.diagnostic.models import DiagnosticSnapshot
from app.domain.goal.clarify import initial_parse
from app.domain.goal.conversation import RETRYABLE_GENERATION_ERRORS, policy_limit
from app.domain.goal.models import GoalEntity, utc_now
from app.domain.goal.status import (
    GoalPhase,
    GoalStatus,
)
from app.domain.goal.topic import extract_topic, normalize_topic_text

CREATE_ROUTE = "POST /goals"
PLAN_CONFIRM_ROUTE = "goal_plan_confirm"
PLAN_REVISE_ROUTE = "goal_plan_revise"
DELETE_ROUTE = "DELETE /goals/{goal_id}"
CONVERSATION_ROUTE = "POST /goals/{goal_id}/conversation/turns"
TOPIC_COMPLETION_ROUTE = "POST /goals/{goal_id}/conversation/topic-completion"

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


@dataclass(frozen=True, slots=True)
class PlanPreviewView:
    goal: GoalEntity
    plan: dict[str, Any] | None
    can_confirm: bool
    phase: str | None = None
    confirmable: bool = False
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class PlanConfirmView:
    goal: GoalEntity
    plan: dict[str, Any]
    classroom_thread_id: None = None


@dataclass(frozen=True, slots=True)
class PlanReviseView:
    goal: GoalEntity
    plan: dict[str, Any]
    can_confirm: bool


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
        # Optional inject for tests; otherwise always resolve the current global store
        # (survives init_goal_store / lifespan Memory↔Postgres swaps).
        self._store_override = store

    @property
    def _store(self) -> GoalStore:
        return self._store_override if self._store_override is not None else get_goal_store()

    def create_draft(
        self,
        principal: Principal,
        *,
        raw_text: str,
        idempotency_key: str,
    ) -> tuple[GoalEntity, int]:
        """Create a draft goal. Returns ``(goal, http_status)`` (201 or 200 replay)."""
        assert_user_writes_allowed(principal.user_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )

        body_hash = hash_request_body({"raw_text": raw_text})
        existing = self._store.get_idempotency(principal.user_id, key, CREATE_ROUTE)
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
            status=GoalStatus.diagnosing,
            quota_policy=get_settings().goal_quota_policy_snapshot,
            parsed_fields=snap.to_parsed_fields(),
            created_at=now,
            updated_at=now,
        )
        from app.application.mvp54_goal import attach_opening
        from app.core.goal_profiles import get_goal_profile_store
        from app.core.profiles import get_profile_store

        attach_opening(goal, text)
        atomic_put = getattr(self._store, "put_with_idempotency", None)
        if atomic_put is not None:
            stored, created = atomic_put(
                goal,
                IdempotencyRecord(
                    owner_user_id=principal.user_id,
                    key=key,
                    request_hash=body_hash,
                    route=CREATE_ROUTE,
                    goal_id=goal.id,
                    response_status=201,
                ),
            )
            if not created:
                existing = self._store.get_idempotency(principal.user_id, key, CREATE_ROUTE)
                if existing is None or existing.route != CREATE_ROUTE:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key already used for a different operation",
                        status_code=409,
                    )
                if existing.request_hash != body_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with a different request body",
                        status_code=409,
                        details={"key": key},
                    )
                return stored, 200
        else:
            stored = self._store.put(goal)
        profile = get_profile_store().get_or_empty(principal.user_id)
        get_goal_profile_store().initialize(
            user_id=principal.user_id,
            goal_id=stored.id,
            profile_version=profile.profile_version,
            payload={
                "role": profile.role,
                "custom_label": profile.custom_label,
                "tech_basics": dict(profile.tech_basics),
                "preferences": dict(profile.preferences),
                "profile_json": dict(profile.profile_json),
                "skill_prior_snapshot": {
                    "match_stage": "coarse",
                    "skills": [],
                    "source_user_profile_version": profile.profile_version,
                },
            },
        )
        if atomic_put is None:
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

    def enter_classroom(
        self,
        principal: Principal,
        goal_id: str,
        *,
        idempotency_key: str,
        curriculum_version: str | None = None,
        business_version: int = 0,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        assert_user_writes_allowed(principal.user_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
            )
        self.get_goal(principal, goal_id)
        try:
            return self._store.enter_classroom(
                goal_id,
                principal.user_id,
                key,
                curriculum_version=curriculum_version,
                business_version=business_version,
                thread_id=thread_id,
            )
        except KeyError as exc:
            raise AppError(
                code="NOT_FOUND", message="Resource not found", status_code=404
            ) from exc

    def creation_session(
        self,
        principal: Principal,
        goal_id: str,
        *,
        limit: int = 50,
        before_seq: int | None = None,
    ) -> dict[str, Any]:
        goal = self.get_goal(principal, goal_id)
        if goal.goal_phase != GoalPhase.pending_confirmation:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Goal creation is no longer pending",
                status_code=422,
            )
        state = self._store.get_creation_session(
            goal_id, principal.user_id, limit=limit, before_seq=before_seq
        )
        return _creation_session_response(goal, state, self._store)

    def save_creation_composer(
        self,
        principal: Principal,
        goal_id: str,
        *,
        composer: str,
        expected_revision: int,
    ) -> dict[str, Any]:
        assert_user_writes_allowed(principal.user_id)
        goal = self.get_goal(principal, goal_id)
        if goal.goal_phase != GoalPhase.pending_confirmation:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Goal creation is no longer pending",
                status_code=422,
            )
        state = self._store.save_creation_composer(
            goal_id, principal.user_id, composer, expected_revision
        )
        return _creation_session_response(goal, state, self._store)

    def submit_conversation_turn(
        self,
        principal: Principal,
        goal_id: str,
        *,
        kind: str,
        content: str,
        idempotency_key: str,
        retry_of_request_id: str | None = None,
    ) -> dict[str, Any]:
        assert_user_writes_allowed(principal.user_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
            )
        text = content.strip()
        if not text:
            raise AppError(
                code="VALIDATION_ERROR", message="Message must not be blank", status_code=400
            )
        goal = self.get_goal(principal, goal_id)
        if goal.lifecycle_status != "active" or goal.goal_phase != GoalPhase.pending_confirmation:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Goal conversation is read-only",
                status_code=422,
            )
        if kind in {"outline_adjustment", "regenerate"} and goal.current_draft_version is None:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="An outline must exist before adjustment",
                status_code=422,
            )
        policy = goal.quota_policy
        if policy is None or not isinstance(policy.get("fingerprint"), str):
            raise AppError(
                code="QUOTA_RECONCILIATION_REQUIRED",
                message="Goal quota policy is incomplete",
                status_code=409,
            )
        clarification_limit = policy_limit(policy, "clarification_limit")
        adjustment_limit = policy_limit(policy, "outline_adjustment_limit")
        warning_at = policy_limit(policy, "clarification_warning_at")
        request_body = {"goal_id": goal_id, "kind": kind, "content": text}
        if retry_of_request_id is not None:
            request_body["retry_of_request_id"] = retry_of_request_id
        request_hash = hash_request_body(request_body)
        accepted = self._store.accept_conversation_turn(
            goal_id,
            principal.user_id,
            kind,
            text,
            CONVERSATION_ROUTE,
            key,
            request_hash,
            retry_of_request_id,
        )
        clarification_used = int(accepted["clarification_count"])
        adjustment_used = int(accepted["adjustment_count"])
        return {
            "goal_id": goal_id,
            "turn_id": accepted["turn_id"],
            "run_id": accepted["run_id"],
            "result_status": accepted["result_status"],
            "policy_fingerprint": policy["fingerprint"],
            "clarification": {
                "warning_at": warning_at,
                "limit": clarification_limit,
                "used": clarification_used,
                "remaining": max(0, clarification_limit - clarification_used),
            },
            "adjustment": {
                "limit": adjustment_limit,
                "used": adjustment_used,
                "remaining": max(0, adjustment_limit - adjustment_used),
            },
        }

    def request_syllabus_generation(
        self,
        principal: Principal,
        goal_id: str,
        *,
        regenerate: bool,
        idempotency_key: str,
        retry_of_request_id: str | None = None,
    ) -> dict[str, Any]:
        return self.submit_conversation_turn(
            principal,
            goal_id,
            kind="regenerate" if regenerate else "generate_initial",
            content="重新生成大纲" if regenerate else "生成大纲",
            idempotency_key=idempotency_key,
            retry_of_request_id=retry_of_request_id,
        )

    def complete_topic(
        self,
        principal: Principal,
        goal_id: str,
        *,
        content: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        assert_user_writes_allowed(principal.user_id)
        goal = self.get_goal(principal, goal_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
            )
        try:
            text = normalize_topic_text(content)
            candidate = extract_topic(text)
        except AppError:
            raise
        except Exception as exc:
            raise AppError(
                code="TOPIC_EXTRACTOR_UNAVAILABLE",
                message="Topic extraction is temporarily unavailable",
                status_code=503,
            ) from exc
        if goal.lifecycle_status != "active":
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Goal conversation is read-only",
                status_code=422,
            )
        return self._store.accept_topic_completion(
            goal_id,
            principal.user_id,
            text,
            candidate,
            TOPIC_COMPLETION_ROUTE,
            key,
            hash_request_body({"goal_id": goal_id, "content": text}),
        )

    def confirm_syllabus(
        self,
        principal: Principal,
        goal_id: str,
        *,
        expected_version: int,
        idempotency_key: str,
    ) -> dict[str, Any]:
        assert_user_writes_allowed(principal.user_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
            )
        try:
            return self._store.confirm_syllabus(
                goal_id,
                principal.user_id,
                expected_version,
                key,
                hash_request_body({"goal_id": goal_id, "expected_version": expected_version}),
            )
        except KeyError as exc:
            raise AppError(
                code="NOT_FOUND", message="Resource not found", status_code=404
            ) from exc

    def delete_goal(
        self, principal: Principal, goal_id: str, *, idempotency_key: str
    ) -> tuple[DeletionRequest, int]:
        assert_user_writes_allowed(principal.user_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )
        existing = self._store.get_deletion_by_key(principal.user_id, key)
        if existing is not None:
            if existing.goal_id != goal_id:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused for a different goal",
                    status_code=409,
                )
            return existing, 200 if existing.status == "deleted" else 202
        goal = self.get_goal(principal, goal_id, allow_deleting=True)
        try:
            request, created = self._store.begin_deletion(principal.user_id, goal.id, key)
        except KeyError as exc:
            raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404) from exc
        except RuntimeError as exc:
            raise AppError(
                code="DELETION_IN_PROGRESS",
                message="Goal deletion already in progress",
                status_code=409,
            ) from exc
        if not created:
            return request, 200 if request.status == "deleted" else 202
        try:
            deleted = self._store.delete_goal(goal.id, principal.user_id)
            if not deleted:
                raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
            completed_request = self._store.get_deletion(request.request_id, principal.user_id)
            if completed_request is None:
                raise AppError(
                    code="DELETE_FAILED",
                    message="Deletion result unavailable",
                    status_code=409,
                )
            return completed_request, 202
        except AppError as exc:
            self._store.finish_deletion(
                request.request_id,
                status="delete_failed",
                error_code=exc.code,
            )
            raise
        except Exception as exc:
            self._store.finish_deletion(
                request.request_id,
                status="delete_failed",
                error_code="DELETE_FAILED",
            )
            raise AppError(
                code="DELETE_FAILED",
                message="Goal deletion did not complete; check the deletion request status",
                status_code=409,
            ) from exc

    def archive_goal(
        self, principal: Principal, goal_id: str, *, idempotency_key: str
    ) -> GoalEntity:
        assert_user_writes_allowed(principal.user_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
            )
        try:
            return self._store.archive_goal(goal_id, principal.user_id, key)
        except KeyError as exc:
            raise AppError(
                code="NOT_FOUND", message="Resource not found", status_code=404
            ) from exc

    def get_deletion(self, principal: Principal, request_id: str) -> DeletionRequest:
        request = self._store.get_deletion(request_id, principal.user_id)
        if request is None:
            raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
        return request

    def get_goal(
        self,
        principal: Principal,
        goal_id: str,
        *,
        allow_deleting: bool = False,
        read_deleted: bool = False,
    ) -> GoalEntity:
        goal = self._store.get(goal_id)
        if goal is None:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(goal.owner_user_id, principal)
        if goal.lifecycle_status == "soft_deleted" and read_deleted:
            return goal
        if not allow_deleting and goal.lifecycle_status != "active":
            raise AppError(
                code="DELETION_IN_PROGRESS",
                message="Goal is unavailable while deletion is in progress",
                status_code=409,
            )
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
        _ = (answers, message, idempotency_key)
        self.reject_legacy_goal_write(principal, goal_id)

    def get_or_start_diagnostic(
        self,
        principal: Principal,
        goal_id: str,
        *,
        locale: str = "zh",
    ) -> DiagnosticSessionView:
        """GET diagnostic returns the saved snapshot and does not call the model."""
        from app.application.mvp54_goal import diagnostic_view

        _ = locale

        goal = self.get_goal(principal, goal_id)
        if goal.status != GoalStatus.diagnosing:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Diagnostic is only available while diagnosing",
                status_code=422,
                details={"from": goal.status.value},
            )
        view = diagnostic_view(goal)
        session_status = str(view["session_status"])
        snapshot = DiagnosticSnapshot(
            bank_ref="",
            bank_version="mvp54",
            session_status=session_status,  # type: ignore[arg-type]
            answers=[],
        )
        return DiagnosticSessionView(
            goal=goal,
            snapshot=snapshot,
            current_item=view["current_item"],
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
        locale: str = "zh",
    ) -> tuple[DiagnosticAnswerView, int]:
        _ = (question_id, answer, client_answer_id, idempotency_key, locale)
        self.reject_legacy_goal_write(principal, goal_id)

    def get_or_preview_plan(
        self,
        principal: Principal,
        goal_id: str,
    ) -> PlanPreviewView:
        goal = self.get_goal(principal, goal_id, read_deleted=True)
        draft = (goal.plan_json or {}).get("draft")
        return PlanPreviewView(
            goal=goal,
            plan=dict(draft) if isinstance(draft, dict) else None,
            can_confirm=False,
            phase=goal.status.value,
            confirmable=False,
        )

    def confirm_plan(
        self,
        principal: Principal,
        goal_id: str,
        *,
        course_version_id: str | None,
        client_confirm_id: str | None,
        idempotency_key: str,
        plan_version: int | None = None,
    ) -> tuple[PlanConfirmView, int]:
        _ = (course_version_id, client_confirm_id, idempotency_key, plan_version)
        self.get_goal(principal, goal_id)
        raise AppError(
            code="STATE_TRANSITION_DENIED",
            message="Legacy plan confirmation is unavailable; confirm the current syllabus version",
            status_code=422,
        )

    def reject_legacy_goal_write(
        self, principal: Principal, goal_id: str
    ) -> NoReturn:
        self.get_goal(principal, goal_id)
        raise AppError(
            code="STATE_TRANSITION_DENIED",
            message="Legacy Goal write is unavailable; use goal conversation",
            status_code=422,
        )

    def revise_plan(
        self,
        principal: Principal,
        goal_id: str,
        *,
        reason: str | None,
        idempotency_key: str,
    ) -> tuple[PlanReviseView, int]:
        _ = (reason, idempotency_key)
        self.reject_legacy_goal_write(principal, goal_id)

    def retry_plan(
        self, principal: Principal, goal_id: str, *, idempotency_key: str
    ) -> tuple[GoalEntity, int]:
        _ = idempotency_key
        self.reject_legacy_goal_write(principal, goal_id)

    def abandon_plan(
        self, principal: Principal, goal_id: str, *, idempotency_key: str
    ) -> tuple[GoalEntity, int]:
        _ = idempotency_key
        self.reject_legacy_goal_write(principal, goal_id)

    def put_plan_draft(
        self,
        principal: Principal,
        goal_id: str,
        *,
        draft: dict[str, Any],
        idempotency_key: str,
    ) -> tuple[PlanPreviewView, int]:
        _ = (draft, idempotency_key)
        self.get_goal(principal, goal_id)
        raise AppError(
            code="STATE_TRANSITION_DENIED",
            message="Manual syllabus editing is unavailable; use goal conversation",
            status_code=422,
        )

    def refine_plan(
        self,
        principal: Principal,
        goal_id: str,
        *,
        message: str,
        locale: str,
        idempotency_key: str,
    ) -> tuple[PlanPreviewView, int]:
        _ = (message, locale, idempotency_key)
        self.reject_legacy_goal_write(principal, goal_id)

    def finish_diagnostic(
        self,
        principal: Principal,
        goal_id: str,
        *,
        idempotency_key: str,
    ) -> tuple[GoalEntity, int]:
        _ = idempotency_key
        self.reject_legacy_goal_write(principal, goal_id)


def _creation_session_response(
    goal: GoalEntity, state: dict[str, Any] | None, store: GoalStore
) -> dict[str, Any]:
    policy = goal.quota_policy
    if state is None or policy is None:
        raise AppError(
            code="QUOTA_RECONCILIATION_REQUIRED",
            message="Historical goal conversation requires reconciliation",
            status_code=409,
        )
    try:
        warning_at = int(policy["clarification_warning_at"])
        clarification_limit = int(policy["clarification_limit"])
        adjustment_limit = int(policy["outline_adjustment_limit"])
        topic_limit = int(policy["topic_completion_limit"])
        fingerprint = str(policy["fingerprint"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError(
            code="QUOTA_RECONCILIATION_REQUIRED",
            message="Goal quota policy is incomplete",
            status_code=409,
        ) from exc
    current_version = goal.current_draft_version
    draft = (
        store.get_syllabus_version(goal.id, goal.owner_user_id, current_version)
        if current_version is not None
        else None
    )
    plan_doc = goal.plan_json or {}
    clarification_used = int(state["clarification_count"])
    adjustment_used = int(state["adjustment_count"])
    topic_used = int(state["topic_completion_count"])
    failed_generation_request_id = state.get("last_failed_generation_request_id")
    retryable_generation_request_id = (
        failed_generation_request_id
        if state.get("last_error_code") in RETRYABLE_GENERATION_ERRORS
        and current_version is None
        else None
    )
    topic_completion_available = (
        goal.lifecycle_status == "active"
        and goal.goal_phase == GoalPhase.pending_confirmation
        and state["in_flight_run_id"] is None
        and current_version is None
        and state.get("topic_assessment") == "absent"
        and clarification_used >= clarification_limit
        and topic_used < topic_limit
    )
    return {
        "goal_id": goal.id,
        "goal_phase": goal.goal_phase.value,
        "turns": state["turns"],
        "next_before_seq": state.get("next_before_seq"),
        "composer": state["composer"],
        "composer_revision": state["composer_revision"],
        "current_question": state["current_question"],
        "agent_phase": state["agent_phase"],
        "in_flight_run_id": state["in_flight_run_id"],
        "error_code": state["last_error_code"],
        "policy_fingerprint": fingerprint,
        "clarification": {
            "warning_at": warning_at,
            "limit": clarification_limit,
            "used": clarification_used,
            "remaining": max(0, clarification_limit - clarification_used),
        },
        "adjustment": {
            "limit": adjustment_limit,
            "used": adjustment_used,
            "remaining": max(0, adjustment_limit - adjustment_used),
        },
        "topic_completion": {
            "limit": topic_limit,
            "used": topic_used,
            "remaining": max(0, topic_limit - topic_used),
        },
        "topic_completion_available": topic_completion_available,
        "topic_name": state.get("topic_name"),
        "retryable_generation_request_id": retryable_generation_request_id,
        "current_draft_version": current_version,
        "draft": draft,
        "generation_status": plan_doc.get("phase"),
    }


def _with_message(view: PlanPreviewView, message: str | None) -> PlanPreviewView:
    if not message:
        return view
    plan = dict(view.plan or {})
    plan["assistant_message"] = message
    return PlanPreviewView(
        goal=view.goal,
        plan=plan,
        can_confirm=view.can_confirm,
        phase=view.phase,
        confirmable=view.confirmable,
        error_code=view.error_code,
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
    from app.domain.diagnostic.followup_session import answer_cap, load_session

    snap = view.snapshot
    session = load_session(view.goal.diagnostic_json)
    answered = int(session["counted_answers"]) if session else snap.answered_count
    required = answer_cap(session) if session else REQUIRED_QUESTION_COUNT
    summary = (
        snap.capability_summary.to_dict()
        if snap.capability_summary is not None
        else None
    )
    return {
        "goal_id": view.goal.id,
        "goal_status": view.goal.status.value,
        "bank_ref": "",
        "bank_version": "mvp54",
        "session_status": (
            "completed" if session and session.get("finished") else snap.session_status
        ),
        "answered_count": answered,
        "required_question_count": required,
        "current_item": view.current_item,
        "progress": {
            "answered_ids": [f"turn_{i}" for i in range(answered)],
        },
        "capability_summary": summary,
        "misconceptions_candidates": [],
        "model": {
            "gateway_role": "diagnostic_followup",
            "prompt_ref": {"id": "diagnostic_followup", "version": "0.1.0"},
            "model_policy_ref": "diagnostic_followup",
            "response_schema": "DiagnosticFollowupV1",
            "risk_tier": "low",
        },
        "request_id": request_id,
    }


def diagnostic_answer_to_response(
    view: DiagnosticAnswerView,
    *,
    request_id: str,
) -> dict[str, Any]:
    snap = view.snapshot
    from app.domain.diagnostic.followup_session import answer_cap, load_session

    session = load_session(view.goal.diagnostic_json)
    answered = int(session["counted_answers"]) if session else snap.answered_count
    required = answer_cap(session) if session else 6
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
        "bank_ref": "",
        "question_id": view.question_id,
        "result": view.result,
        "answered_count": answered,
        "required_question_count": required,
        "session_status": snap.session_status,
        "next_item": view.next_item,
        "capability_summary": summary,
        "misconceptions_candidates": misconceptions,
        "model": dict(DIAGNOSTIC_MODEL_META),
        "usage": dict(DIAGNOSTIC_USAGE),
        "request_id": request_id,
    }


def plan_preview_to_response(
    view: PlanPreviewView,
    *,
    request_id: str,
) -> dict[str, Any]:
    plan = dict(view.plan) if view.plan else None
    assistant_message = None
    if plan is not None and "assistant_message" in plan:
        assistant_message = plan.pop("assistant_message")
    goal_cv = view.goal.course_version_id
    body = {
        "goal_id": view.goal.id,
        "goal_status": view.goal.status.value,
        "course_version_id": goal_cv,
        "plan": plan,
        "can_confirm": view.can_confirm,
        "confirmable": view.confirmable,
        "phase": view.phase,
        "error_code": view.error_code,
        "request_id": request_id,
    }
    if assistant_message:
        body["assistant_message"] = assistant_message
    return body


def plan_confirm_to_response(
    view: PlanConfirmView,
    *,
    request_id: str,
) -> dict[str, Any]:
    return {
        "goal_id": view.goal.id,
        "goal_status": view.goal.status.value,
        "course_version_id": view.goal.course_version_id,
        "plan": view.plan,
        "classroom_thread_id": None,
        "request_id": request_id,
    }


def plan_revise_to_response(
    view: PlanReviseView,
    *,
    request_id: str,
) -> dict[str, Any]:
    return {
        "goal_id": view.goal.id,
        "goal_status": view.goal.status.value,
        "course_version_id": view.goal.course_version_id,
        "plan": view.plan,
        "can_confirm": False,
        "request_id": request_id,
    }
