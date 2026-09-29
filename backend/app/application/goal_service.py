"""Goal use cases (T2.1 clarify + T2.2 diagnostic + T2.3 plan)."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any

from app.core.auth import Principal, ensure_owner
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
from app.domain.goal.clarify import apply_clarify_answers, initial_parse
from app.domain.goal.models import GoalEntity, utc_now
from app.domain.goal.status import (
    GoalStatus,
    assert_clarify_allowed,
    assert_transition,
)

CREATE_ROUTE = "POST /goals"
CLARIFY_ROUTE = "POST /goals/{goal_id}/clarify"
DIAGNOSTIC_ANSWER_ROUTE = "POST /goals/{goal_id}/diagnostic/answers"
PLAN_CONFIRM_ROUTE = "goal_plan_confirm"
PLAN_REVISE_ROUTE = "goal_plan_revise"
DELETE_ROUTE = "DELETE /goals/{goal_id}"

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
        committed = False
        try:
            deleted = self._store.delete_goal(goal.id, principal.user_id)
            if not deleted:
                raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
            committed = True
            from app.core.classroom import get_thread_store
            from app.core.evidence import get_evidence_store
            from app.core.mastery import get_mastery_unit
            from app.core.practice import get_practice_store
            from app.core.project import get_project_store

            for store in (get_thread_store(), get_evidence_store(), get_practice_store()):
                delete_for_goal = getattr(store, "delete_for_goal", None)
                if delete_for_goal is not None:
                    delete_for_goal(goal.id)
            get_project_store().delete_for_goal(goal.id)
            mastery_unit = get_mastery_unit()
            for mastery_store in (
                getattr(mastery_unit, "evidence", None),
                getattr(mastery_unit, "projections", None),
                getattr(mastery_unit, "review_items", None),
            ):
                delete_for_goal = getattr(mastery_store, "delete_for_goal", None)
                if delete_for_goal is not None:
                    delete_for_goal(goal.id)
            from app.core.goal_profiles import get_goal_profile_store

            get_goal_profile_store().delete_for_goal(goal.id)
            request = self._store.finish_deletion(request.request_id, status="deleted")
            return request, 202
        except AppError as exc:
            self._store.finish_deletion(
                request.request_id,
                status="purge_pending" if committed else "delete_failed",
                error_code=exc.code,
            )
            raise
        except Exception as exc:
            self._store.finish_deletion(
                request.request_id,
                status="purge_pending" if committed else "delete_failed",
                error_code="DELETE_FAILED",
            )
            raise AppError(
                code="DELETE_FAILED",
                message="Goal deletion did not complete; check the deletion request status",
                status_code=409,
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
    ) -> GoalEntity:
        goal = self._store.get(goal_id)
        if goal is None:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(goal.owner_user_id, principal)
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
        existing = self._store.get_idempotency(principal.user_id, key, CLARIFY_ROUTE)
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
        """POST diagnostic answer. Blank and model failures do not increment the count."""
        _ = client_answer_id
        from app.application.mvp54_goal import submit_answer

        goal = self.get_goal(principal, goal_id)
        text = str((answer or {}).get("text") or "")
        payload, status = submit_answer(
            self._store,
            principal,
            goal,
            question_id=question_id,
            text=text,
            idempotency_key=idempotency_key,
            locale=locale,
        )
        stored = payload["goal"]
        from app.core.goal_profiles import get_goal_profile_store

        profile_store = get_goal_profile_store()
        try:
            profile_store.update_from_material(
                user_id=principal.user_id,
                goal_id=stored.id,
                material_cursor=f"diagnostic:{stored.id}:{stored.updated_at.isoformat()}",
                material={
                    "type": "diagnostic_answer",
                    "question_id": question_id,
                    "answer_hash": hash_request_body(answer),
                },
            )
        except KeyError:
            profile_store.initialize(
                user_id=principal.user_id,
                goal_id=stored.id,
                profile_version=0,
                payload={},
            )
            profile_store.update_from_material(
                user_id=principal.user_id,
                goal_id=stored.id,
                material_cursor=f"diagnostic:{stored.id}:{stored.updated_at.isoformat()}",
                material={
                    "type": "diagnostic_answer",
                    "question_id": question_id,
                    "answer_hash": hash_request_body(answer),
                },
            )
        session_status = str(payload["session_status"])
        snapshot = DiagnosticSnapshot(
            bank_ref="",
            bank_version="mvp54",
            session_status=session_status,  # type: ignore[arg-type]
            answers=[],
        )
        return (
            DiagnosticAnswerView(
                goal=stored,
                snapshot=snapshot,
                question_id=question_id,
                result={
                    "verdict": "partial",
                    "score": 0.0,
                    "misconception_ids": [],
                    "feedback_short": "",
                },
                next_item=payload["current_item"],
                misconceptions_incremental=[],
            ),
            status,
        )

    def get_or_preview_plan(
        self,
        principal: Principal,
        goal_id: str,
    ) -> PlanPreviewView:
        """GET plan phase. Never falls back to course_catalog_v0_mock."""
        from app.application.mvp54_goal import plan_payload
        from app.core.goals import get_goal_store

        goal = self.get_goal(principal, goal_id)
        # Persist a lost-job recovery if plan_payload flipped status in memory.
        payload = plan_payload(goal)
        if goal.status.value != self.get_goal(principal, goal_id).status.value:
            get_goal_store().put(goal)
            goal = self.get_goal(principal, goal_id)
            payload = plan_payload(goal)
        return PlanPreviewView(
            goal=goal,
            plan=payload["plan"],
            can_confirm=bool(payload["can_confirm"]),
            phase=payload["phase"],
            confirmable=bool(payload["confirmable"]),
            error_code=payload["error_code"],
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
        """Lock the personal draft. Does not call get_published_course."""
        from app.application.mvp54_goal import confirm_plan_mvp54

        goal = self.get_goal(principal, goal_id)
        _ = course_version_id
        stored, draft, status = confirm_plan_mvp54(
            self._store,
            principal,
            goal,
            plan_version=plan_version,
            idempotency_key=idempotency_key,
            client_confirm_id=client_confirm_id,
        )
        from app.core.goal_profiles import get_goal_profile_store

        profile_store = get_goal_profile_store()
        profile = profile_store.get(principal.user_id, stored.id)
        if profile is not None:
            snapshot = dict(profile.payload.get("skill_prior_snapshot") or {})
            snapshot["match_stage"] = "precise"
            snapshot["course_version_id"] = stored.course_version_id
            snapshot["plan_version"] = draft.get("plan_version")
            profile_store.update_from_material(
                user_id=principal.user_id,
                goal_id=stored.id,
                material_cursor=f"plan:{stored.id}:{draft.get('plan_version', 0)}",
                material={"type": "plan_skill_match", "snapshot": snapshot},
            )
        return PlanConfirmView(goal=stored, plan=draft, classroom_thread_id=None), status

    def revise_plan(
        self,
        principal: Principal,
        goal_id: str,
        *,
        reason: str | None,
        idempotency_key: str,
    ) -> tuple[PlanReviseView, int]:
        """Disabled. Abandon is the regeneration path; revise must not hit the catalog."""
        _ = (principal, goal_id, reason, idempotency_key)
        raise AppError(
            code="STATE_TRANSITION_DENIED",
            message="plan/revise is disabled; use plan/abandon",
            status_code=422,
            details={"route": "plan/revise"},
        )

    def retry_plan(
        self, principal: Principal, goal_id: str, *, idempotency_key: str
    ) -> tuple[GoalEntity, int]:
        from app.application.mvp54_goal import retry_plan

        goal = self.get_goal(principal, goal_id)
        return retry_plan(self._store, principal, goal, idempotency_key=idempotency_key)

    def abandon_plan(
        self, principal: Principal, goal_id: str, *, idempotency_key: str
    ) -> tuple[GoalEntity, int]:
        from app.application.mvp54_goal import abandon_plan

        goal = self.get_goal(principal, goal_id)
        return abandon_plan(self._store, principal, goal, idempotency_key=idempotency_key)

    def put_plan_draft(
        self,
        principal: Principal,
        goal_id: str,
        *,
        draft: dict[str, Any],
        idempotency_key: str,
    ) -> tuple[PlanPreviewView, int]:
        from app.application.mvp54_goal import put_plan

        goal = self.get_goal(principal, goal_id)
        payload, status = put_plan(
            self._store, principal, goal, draft=draft, idempotency_key=idempotency_key
        )
        stored = self.get_goal(principal, goal_id)
        return (
            PlanPreviewView(
                goal=stored,
                plan=payload["plan"],
                can_confirm=bool(payload["can_confirm"]),
                phase=payload.get("phase"),
                confirmable=bool(payload["confirmable"]),
                error_code=payload.get("error_code"),
            ),
            status,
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
        from app.application.mvp54_goal import refine_plan

        goal = self.get_goal(principal, goal_id)
        payload, status = refine_plan(
            self._store,
            principal,
            goal,
            message=message,
            locale=locale,
            idempotency_key=idempotency_key,
        )
        stored = self.get_goal(principal, goal_id)
        view = PlanPreviewView(
            goal=stored,
            plan=payload["plan"],
            can_confirm=bool(payload["can_confirm"]),
            phase=payload.get("phase"),
            confirmable=bool(payload["confirmable"]),
            error_code=payload.get("error_code"),
        )
        return _with_message(view, payload.get("assistant_message")), status

    def finish_diagnostic(
        self,
        principal: Principal,
        goal_id: str,
        *,
        idempotency_key: str,
    ) -> tuple[GoalEntity, int]:
        from app.application.mvp54_goal import finish_diagnostic

        goal = self.get_goal(principal, goal_id)
        return finish_diagnostic(self._store, principal, goal, idempotency_key=idempotency_key)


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
