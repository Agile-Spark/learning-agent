"""In-memory learning goal + idempotency store (T2.1–T2.3; Postgres later).

Not durable across process restarts — same lifecycle as ProfileStore / UserStore.
Isolation key: ``owner_user_id``. Idempotency records are scoped by
``(owner_user_id, idempotency_key)`` with a 24h TTL (architecture 02 §3.3).

Diagnostic session state lives on ``GoalEntity.diagnostic_json`` (pinned
``bank_ref=diagnostic_bank_v0_mock`` for T2.2).

Plan preview / lock state lives on ``GoalEntity.plan_json`` (pinned
``catalog_ref=course_catalog_v0_mock`` for T2.3). ``course_version_id`` on the
Goal column is written only on confirm (not on GET preview). This store does
**not** create ``classroom_thread`` records (T4).
"""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import AppError
from app.domain.goal.conversation import (
    RETRYABLE_GENERATION_ERRORS,
    policy_limit,
    with_clarification_warning,
)
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalPhase, GoalStatus, phase_from_legacy_status
from app.domain.goal.topic import TopicCandidate, assess_topic
from app.domain.plan.syllabus_v1 import parse_syllabus, versioned_syllabus_payload

IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60


@dataclass
class IdempotencyRecord:
    """Stored first-response reference for a write idempotency key."""

    owner_user_id: str
    key: str
    request_hash: str
    route: str
    goal_id: str
    response_status: int
    created_at: float = field(default_factory=time.time)


@dataclass
class DeletionRequest:
    request_id: str
    owner_user_id: str
    goal_id: str
    key: str
    status: str = "processing"
    error_code: str | None = None
    created_at: float = field(default_factory=time.time)


def hash_request_body(body: dict[str, Any]) -> str:
    """Stable SHA-256 of canonical JSON (sorted keys)."""
    payload = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _copy_goal(goal: GoalEntity) -> GoalEntity:
    return GoalEntity(
        id=goal.id,
        owner_user_id=goal.owner_user_id,
        raw_text=goal.raw_text,
        status=goal.status,
        goal_phase=goal.goal_phase,
        course_version_id=goal.course_version_id,
        parsed_fields=dict(goal.parsed_fields),
        plan_json=deepcopy(goal.plan_json) if goal.plan_json is not None else None,
        diagnostic_json=(dict(goal.diagnostic_json) if goal.diagnostic_json is not None else None),
        quota_policy=dict(goal.quota_policy) if goal.quota_policy is not None else None,
        current_draft_version=goal.current_draft_version,
        confirmed_version=goal.confirmed_version,
        classroom_started_at=goal.classroom_started_at,
        classroom_thread_id=goal.classroom_thread_id,
        lifecycle_status=goal.lifecycle_status,
        fencing_version=goal.fencing_version,
        deletion_request_id=goal.deletion_request_id,
        deleted_at=goal.deleted_at,
        created_at=goal.created_at,
        updated_at=goal.updated_at,
    )


def _topic_state(candidate: TopicCandidate | None, turn_id: str) -> dict[str, str | None]:
    return {
        "topic_assessment": "known" if candidate is not None else "absent",
        "topic_name": candidate.name if candidate is not None else None,
        "topic_source_snippet": candidate.source_snippet if candidate is not None else None,
        "topic_source_turn_id": turn_id if candidate is not None else None,
        "topic_extractor_version": (candidate.extractor_version if candidate is not None else None),
    }


def _initial_conversation_state(goal: GoalEntity, run_id: str, turn_id: str) -> dict[str, Any]:
    return {
        "goal_id": goal.id,
        "owner_user_id": goal.owner_user_id,
        "composer": "",
        "composer_revision": 0,
        "clarification_count": 1,
        "adjustment_count": 0,
        "topic_completion_count": 0,
        "current_question": None,
        "agent_phase": "opening",
        "in_flight_run_id": run_id,
        "last_error_code": None,
        "last_failed_generation_request_id": None,
        **_topic_state(assess_topic(goal.raw_text), turn_id),
    }


def _initial_conversation_turn(
    goal: GoalEntity, record: IdempotencyRecord, run_id: str
) -> dict[str, Any]:
    return {
        "turn_id": f"turn_{secrets.token_urlsafe(16)}",
        "goal_id": goal.id,
        "seq": 1,
        "request_id": record.key,
        "route": record.route,
        "idempotency_key": record.key,
        "request_hash": record.request_hash,
        "run_id": run_id,
        "role": "user",
        "kind": "initial",
        "content": goal.raw_text,
        "quota_kind": "clarification",
        "accepted_clarification_count": 1,
        "accepted_adjustment_count": 0,
        "accepted_at": datetime.now(UTC),
        "result_status": "accepted",
    }


def _check_conversation_quota(
    goal: GoalEntity,
    state: dict[str, Any],
    kind: str,
    retry_of_request_id: str | None = None,
) -> None:
    if kind == "clarification":
        count_field = "clarification_count"
        limit_field = "clarification_limit"
        error_code = "CLARIFICATION_QUOTA_EXHAUSTED"
    elif kind in {"outline_adjustment", "regenerate"}:
        count_field = "adjustment_count"
        limit_field = "outline_adjustment_limit"
        error_code = "OUTLINE_ADJUSTMENT_QUOTA_EXHAUSTED"
    elif kind == "generate_initial":
        if goal.current_draft_version is not None:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="An outline already exists",
                status_code=422,
            )
        if not state.get("topic_name"):
            raise AppError(
                code="TOPIC_REQUIRED",
                message="A learning topic is required to generate an outline",
                status_code=422,
            )
        failed_request_id = state.get("last_failed_generation_request_id")
        if failed_request_id is not None:
            if (
                retry_of_request_id != failed_request_id
                or state.get("last_error_code") not in RETRYABLE_GENERATION_ERRORS
            ):
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Generation retry does not match a recorded system failure",
                    status_code=422,
                )
        elif retry_of_request_id is not None:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="No failed generation request is available to retry",
                status_code=422,
            )
        if (
            state["agent_phase"] != "ready_to_generate"
            and retry_of_request_id is None
            and state["clarification_count"]
            < policy_limit(goal.quota_policy, "clarification_warning_at")
        ):
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Goal information is not ready for an outline",
                status_code=422,
            )
        return
    else:
        raise AppError(
            code="STATE_TRANSITION_DENIED",
            message="Unsupported conversation turn kind",
            status_code=422,
        )
    if retry_of_request_id is not None:
        raise AppError(
            code="STATE_TRANSITION_DENIED",
            message="Retry reference is only valid for initial generation",
            status_code=422,
        )
    if state[count_field] >= policy_limit(goal.quota_policy, limit_field):
        raise AppError(code=error_code, message="Conversation quota exhausted", status_code=409)
    if kind in {"outline_adjustment", "regenerate"} and goal.current_draft_version is None:
        raise AppError(code="STATE_TRANSITION_DENIED", message="No outline exists", status_code=422)


def _check_topic_completion_eligibility(goal: GoalEntity, state: dict[str, Any]) -> None:
    if goal.lifecycle_status != "active" or goal.goal_phase != GoalPhase.pending_confirmation:
        raise AppError(
            code="STATE_TRANSITION_DENIED",
            message="Goal conversation is read-only",
            status_code=422,
        )
    if state["in_flight_run_id"] is not None:
        raise AppError(code="RUN_IN_FLIGHT", message="Agent run in progress", status_code=409)
    if state["topic_completion_count"] >= policy_limit(goal.quota_policy, "topic_completion_limit"):
        raise AppError(
            code="TOPIC_COMPLETION_USED",
            message="Topic completion is exhausted",
            status_code=409,
        )
    if (
        state["clarification_count"] < policy_limit(goal.quota_policy, "clarification_limit")
        or state["topic_assessment"] != "absent"
        or goal.current_draft_version is not None
    ):
        raise AppError(
            code="STATE_TRANSITION_DENIED",
            message="Topic completion is not available",
            status_code=422,
        )


def _accepted_conversation_turn(turn: dict[str, Any]) -> dict[str, Any]:
    return {
        "turn_id": turn["turn_id"],
        "run_id": turn["run_id"],
        "result_status": turn["result_status"],
        "clarification_count": turn["accepted_clarification_count"],
        "adjustment_count": turn["accepted_adjustment_count"],
    }


def _accepted_topic_completion(turn: dict[str, Any]) -> dict[str, Any]:
    return {
        "goal_id": turn["goal_id"],
        "turn_id": turn["turn_id"],
        "result_status": turn["result_status"],
        "topic_name": turn["topic_name"],
        "source_snippet": turn["topic_source_snippet"],
        "extractor_version": turn["topic_extractor_version"],
        "topic_completion_count": turn["accepted_topic_completion_count"],
    }


class GoalStore:
    """Process-local goals + idempotency map until Learner Store lands."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._goals: dict[str, GoalEntity] = {}
        # (owner_user_id, key) → record
        self._idempotency: dict[tuple[str, str], IdempotencyRecord] = {}
        self._deletions: dict[str, DeletionRequest] = {}
        self._deletion_by_key: dict[tuple[str, str], str] = {}
        self._syllabus_versions: dict[tuple[str, int], dict[str, Any]] = {}
        self._conversation_states: dict[str, dict[str, Any]] = {}
        self._conversation_turns: dict[str, list[dict[str, Any]]] = {}
        self._conversation_runs: dict[str, dict[str, Any]] = {}
        self._conversation_requests: dict[tuple[str, str, str], str] = {}
        self._conversation_turn_by_id: dict[str, dict[str, Any]] = {}
        self._syllabus_confirmations: dict[tuple[str, str], dict[str, Any]] = {}
        self._classroom_entries: dict[tuple[str, str], dict[str, Any]] = {}
        self._archive_requests: dict[tuple[str, str], str] = {}

    def archive_goal(self, goal_id: str, owner_user_id: str, idempotency_key: str) -> GoalEntity:
        with self._lock:
            goal = self._goals.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                raise KeyError(goal_id)
            request_key = (owner_user_id, idempotency_key)
            replay_goal_id = self._archive_requests.get(request_key)
            if replay_goal_id is not None:
                if replay_goal_id != goal_id:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused for another goal",
                        status_code=409,
                    )
                return _copy_goal(goal)
            if goal.lifecycle_status != "active" or goal.goal_phase != GoalPhase.completed:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Only a completed goal can be archived",
                    status_code=422,
                )
            goal.goal_phase = GoalPhase.archived
            goal.status = GoalStatus.archived
            goal.fencing_version += 1
            goal.updated_at = datetime.now(UTC)
            self._archive_requests[request_key] = goal_id
            return _copy_goal(goal)

    def enter_classroom(
        self,
        goal_id: str,
        owner_user_id: str,
        idempotency_key: str,
        *,
        curriculum_version: str | None = None,
        business_version: int = 0,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        from app.modules.classroom.contracts import CreateThreadCommand
        from app.modules.classroom.public import get_classroom_v2_facade

        request_hash = hash_request_body(
            {
                "goal_id": goal_id,
                "curriculum_version": curriculum_version,
                "business_version": business_version,
                "thread_id": thread_id,
            }
        )
        with self._lock:
            request_key = (owner_user_id, idempotency_key)
            goal = self._goals.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                raise KeyError(goal_id)
            if goal.lifecycle_status != "active" or goal.goal_phase not in {
                GoalPhase.confirmed,
                GoalPhase.studying,
            }:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal cannot enter classroom in its current phase",
                    status_code=422,
                )
            replay = self._classroom_entries.get(request_key)
            if replay is not None and (
                replay["goal_id"] != goal_id or replay["request_hash"] != request_hash
            ):
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with different content",
                    status_code=409,
                )
            version = goal.confirmed_version
            expected_course = f"personal:{goal_id}:{version}"
            plan = goal.plan_json or {}
            if (
                version is None
                or goal.course_version_id != expected_course
                or parse_syllabus(self._syllabus_versions.get((goal_id, version))) is None
                or plan.get("plan_version") != version
                or plan.get("locked") is not True
                or plan.get("phase") != "locked"
                or (curriculum_version is not None and curriculum_version != expected_course)
            ):
                raise AppError(
                    code="GOAL_NOT_CONFIRMED",
                    message="Goal has no matching confirmed curriculum",
                    status_code=422,
                )
            if replay is not None:
                return deepcopy(replay["response"])
            facade = get_classroom_v2_facade()
            if goal.goal_phase == GoalPhase.studying:
                if goal.classroom_thread_id is None:
                    raise AppError(
                        code="CLASSROOM_THREAD_MISSING",
                        message="Studying goal has no classroom thread",
                        status_code=409,
                    )
                view = facade.get_thread(
                    owner_user_id=owner_user_id, thread_id=goal.classroom_thread_id
                )
                if (
                    view is None
                    or view.goal_id != goal_id
                    or (thread_id is not None and thread_id != view.thread_id)
                ):
                    raise AppError(
                        code="CLASSROOM_THREAD_MISSING",
                        message="Studying goal has no matching classroom thread",
                        status_code=409,
                    )
            else:
                view = facade.create_thread(
                    owner_user_id=owner_user_id,
                    command=CreateThreadCommand(
                        goal_id=goal_id,
                        curriculum_version=expected_course,
                        business_version=business_version,
                    ),
                    thread_id=thread_id,
                )
            if view.curriculum_version != expected_course or goal.classroom_thread_id not in {
                None,
                view.thread_id,
            }:
                raise AppError(
                    code="VERSION_CONFLICT",
                    message="Classroom thread does not match confirmed goal",
                    status_code=409,
                )
            goal.goal_phase = GoalPhase.studying
            goal.classroom_thread_id = view.thread_id
            if goal.classroom_started_at is None:
                goal.classroom_started_at = datetime.now(UTC)
            goal.updated_at = datetime.now(UTC)
            response = {
                "goal_id": goal_id,
                "goal_phase": GoalPhase.studying.value,
                "thread_id": view.thread_id,
                "curriculum_version": view.curriculum_version,
                "business_version": view.business_version,
                "active_run_id": view.active_run_id,
                "event_head": view.event_head,
            }
            self._classroom_entries[request_key] = {
                "goal_id": goal_id,
                "request_hash": request_hash,
                "response": deepcopy(response),
            }
            return response

    def put(self, goal: GoalEntity) -> GoalEntity:
        with self._lock:
            existing = self._goals.get(goal.id)
            if existing is not None and existing.lifecycle_status != "active":
                raise AppError(
                    code="DELETION_IN_PROGRESS",
                    message="Goal is unavailable while deletion is in progress",
                    status_code=409,
                )
            if existing is not None and existing.goal_phase in {
                GoalPhase.completed,
                GoalPhase.archived,
            }:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Completed and archived goals are read-only",
                    status_code=422,
                )
            if goal.status == GoalStatus.archived:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Archive a completed goal through the archive operation",
                    status_code=422,
                )
            stored = _copy_goal(goal)
            stored.goal_phase = phase_from_legacy_status(
                stored.status, existing.goal_phase if existing is not None else stored.goal_phase
            )
            if existing is not None and existing.classroom_thread_id is not None:
                stored.classroom_thread_id = existing.classroom_thread_id
                stored.classroom_started_at = existing.classroom_started_at
            self._record_syllabus_locked(stored)
            self._goals[goal.id] = stored
            return _copy_goal(stored)

    def _record_syllabus_locked(self, goal: GoalEntity) -> None:
        doc = goal.plan_json or {}
        draft = parse_syllabus(doc.get("draft"))
        if draft is None:
            return
        if doc.get("plan_version") != draft.version:
            raise AppError(
                code="VERSION_CONFLICT",
                message="Draft version does not match plan version",
                status_code=409,
            )
        payload = draft.model_dump(mode="json")
        key = (goal.id, draft.version)
        existing = self._syllabus_versions.get(key)
        if existing is not None and existing != payload:
            raise AppError(
                code="VERSION_CONFLICT",
                message="Syllabus version is immutable",
                status_code=409,
            )
        if existing is None:
            versions = [
                version
                for stored_goal, version in self._syllabus_versions
                if stored_goal == goal.id
            ]
            if versions and draft.version != max(versions) + 1:
                raise AppError(
                    code="VERSION_CONFLICT",
                    message="Syllabus version must advance by one",
                    status_code=409,
                )
            self._syllabus_versions[key] = deepcopy(payload)
        goal.current_draft_version = draft.version

    def get_syllabus_version(
        self, goal_id: str, owner_user_id: str, version: int
    ) -> dict[str, Any] | None:
        with self._lock:
            goal = self._goals.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                return None
            payload = self._syllabus_versions.get((goal_id, version))
            return deepcopy(payload) if payload is not None else None

    def put_with_idempotency(
        self, goal: GoalEntity, record: IdempotencyRecord
    ) -> tuple[GoalEntity, bool]:
        with self._lock:
            self._purge_expired_locked()
            existing = self._idempotency.get((record.owner_user_id, record.key))
            if existing is not None:
                stored = self._goals.get(existing.goal_id)
                if stored is None:
                    raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
                return _copy_goal(stored), False
            stored = _copy_goal(goal)
            stored.goal_phase = phase_from_legacy_status(stored.status, stored.goal_phase)
            self._record_syllabus_locked(stored)
            self._goals[stored.id] = stored
            self._idempotency[(record.owner_user_id, record.key)] = IdempotencyRecord(
                **vars(record)
            )
            run_id = f"run_{secrets.token_urlsafe(16)}"
            initial_turn = _initial_conversation_turn(stored, record, run_id)
            self._conversation_states[stored.id] = _initial_conversation_state(
                stored, run_id, initial_turn["turn_id"]
            )
            self._conversation_turns[stored.id] = [initial_turn]
            self._conversation_turn_by_id[initial_turn["turn_id"]] = initial_turn
            self._conversation_runs[run_id] = {
                "run_id": run_id,
                "goal_id": stored.id,
                "owner_user_id": stored.owner_user_id,
                "turn_id": initial_turn["turn_id"],
                "kind": "initial",
                "status": "pending",
                "fencing_version": stored.fencing_version,
            }
            self._conversation_requests[(stored.owner_user_id, record.route, record.key)] = (
                initial_turn["turn_id"]
            )
            return _copy_goal(stored), True

    def get_creation_session(
        self, goal_id: str, owner_user_id: str, limit: int = 50, before_seq: int | None = None
    ) -> dict[str, Any] | None:
        with self._lock:
            goal = self._goals.get(goal_id)
            state = self._conversation_states.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id or state is None:
                return None
            turns = self._conversation_turns[goal_id]
            eligible = [turn for turn in turns if before_seq is None or turn["seq"] < before_seq]
            page = eligible[-limit:]
            return {
                **deepcopy(state),
                "turns": deepcopy(page),
                "next_before_seq": page[0]["seq"] if len(eligible) > len(page) else None,
            }

    def save_creation_composer(
        self, goal_id: str, owner_user_id: str, composer: str, expected_revision: int
    ) -> dict[str, Any]:
        with self._lock:
            goal = self._goals.get(goal_id)
            state = self._conversation_states.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id or state is None:
                raise KeyError(goal_id)
            if (
                goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation
            ):
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Creation session is read-only",
                    status_code=422,
                )
            if state["composer_revision"] != expected_revision:
                raise AppError(
                    code="VERSION_CONFLICT",
                    message="Composer revision changed",
                    status_code=409,
                    details={"current_revision": state["composer_revision"]},
                )
            state["composer"] = composer
            state["composer_revision"] += 1
            return {**deepcopy(state), "turns": deepcopy(self._conversation_turns[goal_id])}

    def accept_conversation_turn(
        self,
        goal_id: str,
        owner_user_id: str,
        kind: str,
        content: str,
        route: str,
        idempotency_key: str,
        request_hash: str,
        retry_of_request_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            request_key = (owner_user_id, route, idempotency_key)
            existing_id = self._conversation_requests.get(request_key)
            if existing_id is not None:
                existing = self._conversation_turn_by_id[existing_id]
                if existing["goal_id"] != goal_id or existing["request_hash"] != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with different content",
                        status_code=409,
                    )
                return _accepted_conversation_turn(existing)
            goal = self._goals.get(goal_id)
            state = self._conversation_states.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                raise KeyError(goal_id)
            if state is None:
                raise AppError(
                    code="QUOTA_RECONCILIATION_REQUIRED",
                    message="Goal conversation requires reconciliation",
                    status_code=409,
                )
            if (
                goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation
            ):
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal conversation is read-only",
                    status_code=422,
                )
            if state["in_flight_run_id"] is not None:
                raise AppError(
                    code="RUN_IN_FLIGHT", message="Agent run in progress", status_code=409
                )
            _check_conversation_quota(goal, state, kind, retry_of_request_id)
            if kind == "clarification":
                state["clarification_count"] += 1
            elif kind in {"outline_adjustment", "regenerate"}:
                state["adjustment_count"] += 1
            turn_id = f"turn_{secrets.token_urlsafe(16)}"
            run_id = f"run_{secrets.token_urlsafe(16)}"
            turn = {
                "turn_id": turn_id,
                "goal_id": goal_id,
                "seq": self._conversation_turns[goal_id][-1]["seq"] + 1,
                "request_id": idempotency_key,
                "route": route,
                "idempotency_key": idempotency_key,
                "request_hash": request_hash,
                "retry_of_request_id": retry_of_request_id,
                "run_id": run_id,
                "role": "user",
                "kind": kind,
                "content": content,
                "quota_kind": (
                    "clarification"
                    if kind == "clarification"
                    else "adjustment"
                    if kind in {"outline_adjustment", "regenerate"}
                    else None
                ),
                "accepted_clarification_count": state["clarification_count"],
                "accepted_adjustment_count": state["adjustment_count"],
                "accepted_at": datetime.now(UTC),
                "result_status": "accepted",
            }
            self._conversation_turns[goal_id].append(turn)
            self._conversation_turn_by_id[turn_id] = turn
            self._conversation_requests[request_key] = turn_id
            if kind == "clarification":
                candidate = assess_topic(content)
                if candidate is not None:
                    state.update(_topic_state(candidate, turn_id))
                state["last_failed_generation_request_id"] = None
            state["in_flight_run_id"] = run_id
            state["agent_phase"] = "reply_pending"
            self._conversation_runs[run_id] = {
                "run_id": run_id,
                "goal_id": goal_id,
                "owner_user_id": owner_user_id,
                "turn_id": turn_id,
                "kind": kind,
                "status": "pending",
                "fencing_version": goal.fencing_version,
                "draft_base_version": goal.current_draft_version,
            }
            return _accepted_conversation_turn(turn)

    def accept_topic_completion(
        self,
        goal_id: str,
        owner_user_id: str,
        content: str,
        candidate: TopicCandidate,
        route: str,
        idempotency_key: str,
        request_hash: str,
    ) -> dict[str, Any]:
        with self._lock:
            request_key = (owner_user_id, route, idempotency_key)
            existing_id = self._conversation_requests.get(request_key)
            if existing_id is not None:
                existing = self._conversation_turn_by_id[existing_id]
                if existing["goal_id"] != goal_id or existing["request_hash"] != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with different content",
                        status_code=409,
                    )
                return _accepted_topic_completion(existing)
            goal = self._goals.get(goal_id)
            state = self._conversation_states.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                raise KeyError(goal_id)
            if state is None:
                raise AppError(
                    code="QUOTA_RECONCILIATION_REQUIRED",
                    message="Goal conversation requires reconciliation",
                    status_code=409,
                )
            _check_topic_completion_eligibility(goal, state)
            turn_id = f"turn_{secrets.token_urlsafe(16)}"
            state["topic_completion_count"] += 1
            turn = {
                "turn_id": turn_id,
                "goal_id": goal_id,
                "seq": self._conversation_turns[goal_id][-1]["seq"] + 1,
                "request_id": idempotency_key,
                "route": route,
                "idempotency_key": idempotency_key,
                "request_hash": request_hash,
                "run_id": None,
                "role": "user",
                "kind": "topic_completion",
                "content": content,
                "quota_kind": "topic_completion",
                "accepted_clarification_count": state["clarification_count"],
                "accepted_adjustment_count": state["adjustment_count"],
                "accepted_topic_completion_count": state["topic_completion_count"],
                "topic_name": candidate.name,
                "topic_source_snippet": candidate.source_snippet,
                "topic_extractor_version": candidate.extractor_version,
                "accepted_at": datetime.now(UTC),
                "result_status": "accepted",
            }
            self._conversation_turns[goal_id].append(turn)
            self._conversation_turn_by_id[turn_id] = turn
            self._conversation_requests[request_key] = turn_id
            state.update(_topic_state(candidate, turn_id))
            state["agent_phase"] = "ready_to_generate"
            state["last_error_code"] = None
            state["last_failed_generation_request_id"] = None
            return _accepted_topic_completion(turn)

    def confirm_syllabus(
        self,
        goal_id: str,
        owner_user_id: str,
        expected_version: int,
        idempotency_key: str,
        request_hash: str,
    ) -> dict[str, Any]:
        with self._lock:
            request_key = (owner_user_id, idempotency_key)
            replay = self._syllabus_confirmations.get(request_key)
            if replay is not None:
                if replay["goal_id"] != goal_id or replay["request_hash"] != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Idempotency-Key reused with different content",
                        status_code=409,
                    )
                return deepcopy(replay["response"])
            goal = self._goals.get(goal_id)
            state = self._conversation_states.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                raise KeyError(goal_id)
            if (
                goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation
                or state is None
            ):
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal is not awaiting confirmation",
                    status_code=422,
                )
            if state["in_flight_run_id"] is not None:
                raise AppError(
                    code="RUN_IN_FLIGHT", message="Agent run in progress", status_code=409
                )
            if goal.current_draft_version != expected_version:
                raise AppError(
                    code="VERSION_CONFLICT",
                    message="Outline version has changed",
                    status_code=409,
                )
            draft = self._syllabus_versions.get((goal_id, expected_version))
            validated = parse_syllabus(draft)
            if validated is None:
                raise AppError(
                    code="INVALID_SYLLABUS",
                    message="Outline is not confirmable",
                    status_code=422,
                )
            goal.status = GoalStatus.active
            goal.goal_phase = GoalPhase.confirmed
            goal.confirmed_version = expected_version
            goal.course_version_id = f"personal:{goal_id}:{expected_version}"
            goal.plan_json = {
                **(goal.plan_json or {}),
                "draft": validated.model_dump(mode="json"),
                "plan_version": expected_version,
                "phase": "locked",
                "locked": True,
                "current_node_id": validated.nodes[0].node_id,
            }
            goal.updated_at = datetime.now(UTC)
            response = {
                "goal_id": goal_id,
                "goal_phase": GoalPhase.confirmed.value,
                "confirmed_version": expected_version,
                "course_version_id": goal.course_version_id,
            }
            self._syllabus_confirmations[request_key] = {
                "goal_id": goal_id,
                "request_hash": request_hash,
                "response": deepcopy(response),
            }
            return response

    def finish_conversation_run(
        self,
        run_id: str,
        owner_user_id: str,
        assistant_message: str,
        current_question: str | None,
        ready_to_generate: bool,
        lease_token: str | None = None,
        draft_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            run = self._conversation_runs.get(run_id)
            if run is None or run["owner_user_id"] != owner_user_id:
                raise KeyError(run_id)
            goal = self._goals[run["goal_id"]]
            state = self._conversation_states[goal.id]
            if run["status"] == "succeeded":
                return deepcopy(self._conversation_turn_by_id[run["result_turn_id"]])
            if run["status"] == "running" and run.get("lease_token") != lease_token:
                raise AppError(code="RUN_IN_FLIGHT", message="Run lease changed", status_code=409)
            if (
                goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation
                or goal.fencing_version != run["fencing_version"]
                or state["in_flight_run_id"] != run_id
            ):
                raise AppError(
                    code="RUN_IN_FLIGHT", message="Run is no longer writable", status_code=409
                )
            if draft_payload is not None:
                base_version = run["draft_base_version"]
                if run["kind"] not in {"generate_initial", "regenerate", "outline_adjustment"}:
                    raise AppError(
                        code="STATE_TRANSITION_DENIED",
                        message="Run cannot save an outline",
                        status_code=422,
                    )
                if goal.current_draft_version != base_version:
                    raise AppError(
                        code="VERSION_CONFLICT", message="Outline version changed", status_code=409
                    )
                if run["kind"] == "generate_initial" and base_version is not None:
                    raise AppError(
                        code="VERSION_CONFLICT",
                        message="Initial outline already exists",
                        status_code=409,
                    )
                if run["kind"] != "generate_initial" and not isinstance(base_version, int):
                    raise AppError(
                        code="VERSION_CONFLICT",
                        message="Outline version is missing",
                        status_code=409,
                    )
                next_version = (base_version or 0) + 1
                draft = versioned_syllabus_payload(draft_payload, next_version)
                plan = deepcopy(goal.plan_json or {})
                plan.update(
                    {"draft": draft, "plan_version": next_version, "phase": "awaiting_confirmation"}
                )
                goal.plan_json = plan
                self._record_syllabus_locked(goal)
            message = (
                with_clarification_warning(
                    assistant_message, goal.quota_policy, state["clarification_count"]
                )
                if run["kind"] in {"initial", "clarification"}
                else assistant_message
            )
            turn = {
                "turn_id": f"turn_{secrets.token_urlsafe(16)}",
                "goal_id": goal.id,
                "seq": self._conversation_turns[goal.id][-1]["seq"] + 1,
                "request_id": run_id,
                "route": None,
                "idempotency_key": None,
                "request_hash": None,
                "run_id": run_id,
                "role": "assistant",
                "kind": "reply",
                "content": message,
                "quota_kind": None,
                "accepted_at": datetime.now(UTC),
                "result_status": "completed",
            }
            self._conversation_turns[goal.id].append(turn)
            self._conversation_turn_by_id[turn["turn_id"]] = turn
            state["in_flight_run_id"] = None
            state["agent_phase"] = (
                "outline_ready"
                if draft_payload is not None
                else "ready_to_generate"
                if ready_to_generate
                else "clarifying"
            )
            state["current_question"] = current_question
            state["last_error_code"] = None
            if run["kind"] == "generate_initial":
                state["last_failed_generation_request_id"] = None
            run["status"] = "succeeded"
            run["result_turn_id"] = turn["turn_id"]
            return deepcopy(turn)

    def claim_next_conversation_run(
        self, worker_id: str, lease_seconds: int
    ) -> dict[str, Any] | None:
        with self._lock:
            now = datetime.now(UTC)
            for run in self._conversation_runs.values():
                expires_at = run.get("lease_expires_at")
                if run["status"] != "pending" and not (
                    run["status"] == "running" and expires_at is not None and expires_at <= now
                ):
                    continue
                goal = self._goals.get(run["goal_id"])
                if (
                    goal is None
                    or goal.lifecycle_status != "active"
                    or goal.goal_phase != GoalPhase.pending_confirmation
                    or goal.fencing_version != run["fencing_version"]
                ):
                    run["status"] = "cancelled"
                    continue
                run["status"] = "running"
                run["lease_owner"] = worker_id
                run["lease_token"] = secrets.token_urlsafe(16)
                run["lease_expires_at"] = now + timedelta(seconds=lease_seconds)
                return deepcopy(run)
            return None

    def fail_conversation_run(
        self, run_id: str, owner_user_id: str, lease_token: str, error_code: str
    ) -> None:
        with self._lock:
            run = self._conversation_runs.get(run_id)
            if run is None or run["owner_user_id"] != owner_user_id:
                raise KeyError(run_id)
            goal = self._goals[run["goal_id"]]
            state = self._conversation_states[goal.id]
            if (
                run["status"] != "running"
                or run.get("lease_token") != lease_token
                or state["in_flight_run_id"] != run_id
                or goal.lifecycle_status != "active"
                or goal.goal_phase != GoalPhase.pending_confirmation
                or goal.fencing_version != run["fencing_version"]
            ):
                raise AppError(
                    code="RUN_IN_FLIGHT", message="Run is no longer writable", status_code=409
                )
            run["status"] = "failed"
            run["last_error_code"] = error_code
            state["in_flight_run_id"] = None
            state["agent_phase"] = "error"
            state["last_error_code"] = error_code
            if run["kind"] == "generate_initial" and goal.current_draft_version is None:
                state["last_failed_generation_request_id"] = self._conversation_turn_by_id[
                    run["turn_id"]
                ]["request_id"]

    def get(self, goal_id: str) -> GoalEntity | None:
        with self._lock:
            goal = self._goals.get(goal_id)
            if goal is None:
                return None
            return _copy_goal(goal)

    def list_for_owner(self, owner_user_id: str) -> list[GoalEntity]:
        with self._lock:
            items = [
                _copy_goal(g)
                for g in self._goals.values()
                if g.owner_user_id == owner_user_id
                and g.lifecycle_status in {"active", "deleting", "soft_deleted"}
            ]
        items.sort(key=lambda g: g.created_at, reverse=True)
        return items

    def get_idempotency(
        self, owner_user_id: str, key: str, operation: str | None = None
    ) -> IdempotencyRecord | None:
        with self._lock:
            self._purge_expired_locked()
            record = self._idempotency.get((owner_user_id, key))
            if record is not None and operation is not None and record.route != operation:
                record = next(
                    (
                        item
                        for (item_owner, item_key), item in self._idempotency.items()
                        if item_owner == owner_user_id
                        and item_key == key
                        and item.route == operation
                    ),
                    None,
                )
            if record is None:
                return None
            return IdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                goal_id=record.goal_id,
                response_status=record.response_status,
                created_at=record.created_at,
            )

    def put_idempotency(self, record: IdempotencyRecord) -> IdempotencyRecord:
        with self._lock:
            self._purge_expired_locked()
            stored = IdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                goal_id=record.goal_id,
                response_status=record.response_status,
                created_at=record.created_at,
            )
            self._idempotency[(record.owner_user_id, record.key)] = stored
            return IdempotencyRecord(
                owner_user_id=stored.owner_user_id,
                key=stored.key,
                request_hash=stored.request_hash,
                route=stored.route,
                goal_id=stored.goal_id,
                response_status=stored.response_status,
                created_at=stored.created_at,
            )

    def delete_for_user(self, owner_user_id: str) -> int:
        """Remove goals + idempotency rows for a user (T8.1 deletion)."""
        with self._lock:
            goal_ids = [gid for gid, g in self._goals.items() if g.owner_user_id == owner_user_id]
            for gid in goal_ids:
                del self._goals[gid]
                self._conversation_states.pop(gid, None)
                for turn in self._conversation_turns.pop(gid, []):
                    self._conversation_turn_by_id.pop(turn["turn_id"], None)
            for run_id in list(self._conversation_runs):
                if self._conversation_runs[run_id]["goal_id"] in goal_ids:
                    del self._conversation_runs[run_id]
            for request_key in list(self._conversation_requests):
                if request_key[0] == owner_user_id:
                    del self._conversation_requests[request_key]
            for key in list(self._syllabus_versions):
                if key[0] in goal_ids:
                    del self._syllabus_versions[key]
            idem_keys = [k for k in self._idempotency if k[0] == owner_user_id]
            for k in idem_keys:
                del self._idempotency[k]
            return len(goal_ids)

    def begin_deletion(
        self, owner_user_id: str, goal_id: str, key: str
    ) -> tuple[DeletionRequest, bool]:
        with self._lock:
            existing_id = self._deletion_by_key.get((owner_user_id, key))
            if existing_id:
                existing = self._deletions[existing_id]
                return DeletionRequest(**vars(existing)), False
            goal = self._goals.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                raise KeyError(goal_id)
            if goal.lifecycle_status != "active":
                raise RuntimeError("goal deletion already in progress")
            if goal.goal_phase not in {
                GoalPhase.pending_confirmation,
                GoalPhase.confirmed,
                GoalPhase.completed,
            }:
                raise AppError(
                    code="STATE_TRANSITION_DENIED",
                    message="Goal cannot be deleted in its current phase",
                    status_code=422,
                )
            request = DeletionRequest(
                request_id=f"del_{secrets.token_urlsafe(16)}",
                owner_user_id=owner_user_id,
                goal_id=goal_id,
                key=key,
            )
            self._deletions[request.request_id] = request
            self._deletion_by_key[(owner_user_id, key)] = request.request_id
            goal.lifecycle_status = "deleting"
            goal.fencing_version += 1
            goal.deletion_request_id = request.request_id
            return DeletionRequest(**vars(request)), True

    def finish_deletion(
        self, request_id: str, *, status: str, error_code: str | None = None
    ) -> DeletionRequest:
        with self._lock:
            request = self._deletions[request_id]
            request.status = status
            request.error_code = error_code
            goal = self._goals.get(request.goal_id)
            if goal is not None and status == "delete_failed":
                goal.lifecycle_status = "delete_failed"
            return DeletionRequest(**vars(request))

    def get_deletion(self, request_id: str, owner_user_id: str) -> DeletionRequest | None:
        with self._lock:
            request = self._deletions.get(request_id)
            if request is None or request.owner_user_id != owner_user_id:
                return None
            return DeletionRequest(**vars(request))

    def get_deletion_by_key(self, owner_user_id: str, key: str) -> DeletionRequest | None:
        with self._lock:
            request_id = self._deletion_by_key.get((owner_user_id, key))
            if request_id is None:
                return None
            return DeletionRequest(**vars(self._deletions[request_id]))

    def delete_goal(self, goal_id: str, owner_user_id: str) -> bool:
        with self._lock:
            goal = self._goals.get(goal_id)
            if goal is None or goal.owner_user_id != owner_user_id:
                return False
            if goal.lifecycle_status != "deleting":
                return False
            request_id = goal.deletion_request_id
            if request_id is None:
                return False
            goal.goal_phase = GoalPhase.deleted
            goal.lifecycle_status = "soft_deleted"
            goal.deleted_at = datetime.now(UTC)
            request = self._deletions[request_id]
            request.status = "deleted"
            return True

    def clear(self) -> None:
        with self._lock:
            self._goals.clear()
            self._idempotency.clear()
            self._deletions.clear()
            self._deletion_by_key.clear()
            self._syllabus_versions.clear()
            self._conversation_states.clear()
            self._conversation_turns.clear()
            self._conversation_runs.clear()
            self._conversation_requests.clear()
            self._conversation_turn_by_id.clear()
            self._syllabus_confirmations.clear()
            self._classroom_entries.clear()
            self._archive_requests.clear()

    def _purge_expired_locked(self) -> None:
        now = time.time()
        expired = [
            k
            for k, rec in self._idempotency.items()
            if now - rec.created_at > IDEMPOTENCY_TTL_SECONDS
        ]
        for k in expired:
            del self._idempotency[k]


_goal_store: GoalStore = GoalStore()
_goal_store_backend: str = "memory"


def get_goal_store_backend() -> str:
    return _goal_store_backend


def init_goal_store(*, database_url: str | None) -> GoalStore:
    global _goal_store, _goal_store_backend
    from app.adapters.db.engine import get_session_factory
    from app.adapters.db.pg_stores import SqlAlchemyGoalStore

    if database_url and get_session_factory() is not None:
        _goal_store = SqlAlchemyGoalStore()  # type: ignore[assignment]
        _goal_store_backend = "postgres"
        return _goal_store
    if _goal_store_backend != "memory":
        _goal_store = GoalStore()
    _goal_store_backend = "memory"
    return _goal_store


def get_goal_store() -> GoalStore:
    return _goal_store


def reset_goal_store_for_tests() -> GoalStore:
    global _goal_store, _goal_store_backend
    if _goal_store_backend != "memory":
        _goal_store = GoalStore()
        _goal_store_backend = "memory"
    _goal_store.clear()
    return _goal_store


def goal_to_response_dict(goal: GoalEntity) -> dict[str, Any]:
    """Serialize domain entity to API response dict."""
    created: datetime | None = goal.created_at
    updated: datetime | None = goal.updated_at
    return {
        "id": goal.id,
        "owner_user_id": goal.owner_user_id,
        "raw_text": goal.raw_text,
        "status": goal.status.value if isinstance(goal.status, GoalStatus) else str(goal.status),
        "goal_phase": goal.goal_phase.value,
        "course_version_id": goal.course_version_id,
        "parsed_fields": dict(goal.parsed_fields),
        "plan_json": dict(goal.plan_json) if goal.plan_json is not None else None,
        "created_at": created,
        "updated_at": updated,
        "deleted_at": goal.deleted_at,
    }
