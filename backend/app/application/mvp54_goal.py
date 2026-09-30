"""MVP-5.4 goal diagnostic, syllabus draft, confirm, abandon, refine.

Model calls happen after the goal row is saved. Catalog / bank fallbacks are not used.
"""

from __future__ import annotations

import logging
import secrets
from typing import Any, cast

from app.application.generation_gate import GenerationCancelled, raise_if_cancelled
from app.application.model_call import call_json_role
from app.contracts.model_outputs import (
    ContractRef,
    DiagnosticFollowupV1,
    SyllabusDraftV1,
    SyllabusGenerateUnableV1,
    SyllabusGenerateV1,
    SyllabusOptimizeV1,
)
from app.core.auth import Principal
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.goals import GoalStore, IdempotencyRecord, hash_request_body
from app.core.jobs import JOB_TYPE_PLAN_GENERATE, get_job_store
from app.domain.diagnostic.followup_session import (
    answer_cap,
    load_session,
    new_session,
)
from app.domain.goal.models import GoalEntity, utc_now
from app.domain.goal.status import GoalStatus
from app.domain.plan.syllabus_v1 import syllabus_is_complete

FINISH_ROUTE = "POST /goals/{goal_id}/diagnostic/finish"
ANSWER_ROUTE = "POST /goals/{goal_id}/diagnostic/answers"
RETRY_ROUTE = "POST /goals/{goal_id}/plan/retry"
ABANDON_ROUTE = "POST /goals/{goal_id}/plan/abandon"
REFINE_ROUTE = "POST /goals/{goal_id}/plan/refine"
PUT_PLAN_ROUTE = "PUT /goals/{goal_id}/plan"
CONFIRM_ROUTE = "POST /goals/{goal_id}/plan/confirm"

_LIVE_JOB = frozenset({"pending", "leased", "running"})
_IN_FLIGHT: set[str] = set()
logger = logging.getLogger("learningagent.goal_generation")


def _not_found() -> AppError:
    return AppError(code="NOT_FOUND", message="Resource not found", status_code=404)


def _denied(message: str, **details: Any) -> AppError:
    return AppError(
        code="STATE_TRANSITION_DENIED",
        message=message,
        status_code=422,
        details=details,
    )


def _plan_not_confirmable(status: str) -> AppError:
    return AppError(
        code="PLAN_NOT_CONFIRMABLE",
        message="Plan is not in a confirmable phase",
        status_code=422,
        details={"goal_status": status},
    )


def _reject_retired_write(
    *, goal: GoalEntity | None = None, principal: Principal | None = None
) -> None:
    """Old helpers cannot bypass conversation admission, quotas or frozen versions."""
    if goal is not None and principal is not None and goal.owner_user_id != principal.user_id:
        raise _not_found()
    raise _denied("Legacy goal writes are disabled; use the goal conversation API")


def _require_key(idempotency_key: str) -> str:
    key = idempotency_key.strip()
    if not key:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Idempotency-Key must be a non-empty string",
            status_code=400,
            details={"header": "Idempotency-Key"},
        )
    return key


def _replay(
    store: GoalStore,
    principal: Principal,
    key: str,
    route: str,
    goal_id: str,
    body_hash: str,
) -> GoalEntity | None:
    existing = store.get_idempotency(principal.user_id, key, route)
    if existing is None:
        return None
    if existing.route != route or existing.goal_id != goal_id:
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
    goal = store.get(existing.goal_id)
    if goal is None or goal.owner_user_id != principal.user_id:
        raise _not_found()
    return goal


def _remember(
    store: GoalStore,
    principal: Principal,
    key: str,
    route: str,
    goal_id: str,
    body_hash: str,
    status: int,
) -> None:
    _reject_retired_write()
    store.put_idempotency(
        IdempotencyRecord(
            owner_user_id=principal.user_id,
            key=key,
            request_hash=body_hash,
            route=route,
            goal_id=goal_id,
            response_status=status,
        )
    )


def attach_opening(goal: GoalEntity, raw_text: str) -> None:
    settings = get_settings()
    goal.status = GoalStatus.diagnosing
    goal.diagnostic_json = new_session(
        opening_answer=raw_text.strip(),
        followup_limit=int(settings.diagnostic_followup_max),
    )
    goal.plan_json = None
    goal.course_version_id = None


def _session(goal: GoalEntity) -> dict[str, Any]:
    session = load_session(goal.diagnostic_json)
    if session is None:
        raise _denied(
            "Diagnostic session is not on the personal follow-up path",
            goal_status=goal.status.value,
        )
    return session


def _save_session(goal: GoalEntity, session: dict[str, Any], store: GoalStore) -> GoalEntity:
    _reject_retired_write()
    goal.diagnostic_json = session
    goal.updated_at = utc_now()
    return store.put(goal)


def _public_item(session: dict[str, Any]) -> dict[str, Any] | None:
    pending = session.get("pending_question")
    if not isinstance(pending, dict):
        return None
    question = str(pending.get("question") or "")
    if not question:
        return None
    return {
        "question_id": str(pending.get("question_id")),
        "order": int(session["counted_answers"]) + 1,
        "skill_theme": "followup",
        "item_type": "short_text",
        "stem": question,
        "options": None,
        "estimated_seconds": 60,
    }


def _map_model_error(exc: AppError) -> AppError:
    if exc.code == "MODEL_OUTPUT_REJECTED":
        return AppError(
            code="UPSTREAM_MODEL_ERROR",
            message="Could not produce the next diagnostic question",
            status_code=502,
            details={**exc.details, "reason": exc.details.get("reason") or "rejected"},
        )
    return exc


def _fetch_question(session: dict[str, Any], *, locale: str) -> str:
    ordinal = max(1, int(session["counted_answers"]))
    limit = int(session["followup_limit"])
    if ordinal > limit:
        raise _denied("Follow-up cap reached", counted=session["counted_answers"])
    context = {
        "locale": locale,
        "trusted": {
            "followup_ordinal": min(ordinal, limit),
            "followup_limit": limit,
            "locale": locale,
        },
        "untrusted": {"turns": list(session["turns"])},
    }
    settings = get_settings()
    try:
        question = call_json_role(
            role="diagnostic_followup",
            context=context,
            parse=DiagnosticFollowupV1.model_validate,
            contract_ref=ContractRef(id="DiagnosticFollowup", version="1"),
            timeout_ms=20_000,
            max_output_tokens=256,
            settings=settings,
        )
    except AppError as exc:
        raise _map_model_error(exc) from exc
    return str(cast(DiagnosticFollowupV1, question).question)


def ensure_pending_question(
    goal: GoalEntity,
    store: GoalStore,
    *,
    locale: str,
) -> GoalEntity:
    # Read callers may still ask for a pending legacy question.  Preserve the
    # persisted view and never perform a model call or create a new question.
    return store.get(goal.id) or goal


def diagnostic_view(goal: GoalEntity) -> dict[str, Any]:
    session = _session(goal)
    return {
        "goal": goal,
        "session": session,
        "current_item": _public_item(session),
        "answered_count": int(session["counted_answers"]),
        "required_question_count": answer_cap(session),
        "session_status": "completed" if session.get("finished") else "in_progress",
    }


def submit_answer(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    question_id: str,
    text: str,
    idempotency_key: str,
    locale: str,
) -> tuple[dict[str, Any], int]:
    _reject_retired_write(goal=goal, principal=principal)
    key = _require_key(idempotency_key)
    body_hash = hash_request_body({"question_id": question_id, "text": text, "locale": locale})
    replay = _replay(store, principal, key, ANSWER_ROUTE, goal.id, body_hash)
    if replay is not None:
        return diagnostic_view(replay), 200
    session = _session(goal)
    pending = session.get("pending_question")
    if not isinstance(pending, dict):
        raise _denied("Next question is not ready", counted=False)
    if str(pending.get("question_id")) != question_id:
        raise AppError(
            code="VERSION_CONFLICT",
            message="Answer does not match the current question",
            status_code=409,
            details={"expected": pending.get("question_id"), "got": question_id, "counted": False},
        )
    cleaned = text.strip()
    if not cleaned:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Answer must not be blank",
            status_code=400,
            details={"counted": False, "field": "answer.text"},
        )
    next_count = int(session["counted_answers"]) + 1
    if next_count >= answer_cap(session):
        session["turns"].append({"question": pending.get("question"), "answer": cleaned})
        session["counted_answers"] = next_count
        session["pending_question"] = None
        session["finished"] = True
        session["finish_reason"] = "cap"
        goal.status = GoalStatus.diagnosing
        stored = _save_session(goal, session, store)
        _remember(store, principal, key, ANSWER_ROUTE, stored.id, body_hash, 200)
        return diagnostic_view(stored), 200

    session["turns"].append({"question": pending.get("question"), "answer": cleaned})
    session["counted_answers"] = next_count
    session["pending_question"] = None
    session["locale"] = locale if locale in {"zh", "en"} else session.get("locale") or "zh"
    stored = _save_session(goal, session, store)
    _remember(store, principal, key, ANSWER_ROUTE, stored.id, body_hash, 200)
    return diagnostic_view(stored), 200


def finish_diagnostic(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    idempotency_key: str,
) -> tuple[GoalEntity, int]:
    _reject_retired_write(goal=goal, principal=principal)
    key = _require_key(idempotency_key)
    body_hash = hash_request_body({"finish": True})
    replay = _replay(store, principal, key, FINISH_ROUTE, goal.id, body_hash)
    if replay is not None:
        return replay, 202
    session = _session(goal)
    if int(session["counted_answers"]) < 1:
        raise _denied("Opening answer is required", reason="opening_required")
    session["finished"] = True
    session["finish_reason"] = "user_finish"
    session["pending_question"] = None
    goal.status = GoalStatus.generating
    stored = _save_session(goal, session, store)
    return stored, 202


def run_finish_syllabus(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    idempotency_key: str,
) -> GoalEntity:
    """Finish diagnostic and generate on this request. Disconnect restores the prior goal."""
    _reject_retired_write(goal=goal, principal=principal)
    import copy

    key = _require_key(idempotency_key)
    body_hash = hash_request_body({"finish": True})
    replay = _replay(store, principal, key, FINISH_ROUTE, goal.id, body_hash)
    if replay is not None:
        return replay
    snap_status = goal.status
    snap_plan = copy.deepcopy(goal.plan_json)
    snap_diag = copy.deepcopy(goal.diagnostic_json)
    try:
        stored, _status = finish_diagnostic(store, principal, goal, idempotency_key=idempotency_key)
        run_generate_for_goal(stored.id, purpose="initial")
    except GenerationCancelled:
        _restore_goal(store, goal.id, snap_status, snap_plan, snap_diag)
        raise
    fresh = store.get(goal.id)
    if fresh is None or fresh.status != GoalStatus.awaiting_confirmation:
        raise AppError(
            code="PLAN_GENERATION_FAILED",
            message="Syllabus generation failed",
            status_code=502,
        )
    _remember(store, principal, key, FINISH_ROUTE, fresh.id, body_hash, 200)
    return fresh


def run_retry_syllabus(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    idempotency_key: str,
) -> GoalEntity:
    _reject_retired_write(goal=goal, principal=principal)
    import copy

    key = _require_key(idempotency_key)
    body_hash = hash_request_body({"retry": True})
    replay = _replay(store, principal, key, RETRY_ROUTE, goal.id, body_hash)
    if replay is not None:
        return replay
    snap_status = goal.status
    snap_plan = copy.deepcopy(goal.plan_json)
    snap_diag = copy.deepcopy(goal.diagnostic_json)
    try:
        stored, _status = retry_plan(store, principal, goal, idempotency_key=idempotency_key)
        run_generate_for_goal(stored.id, purpose="initial")
    except GenerationCancelled:
        _restore_goal(store, goal.id, snap_status, snap_plan, snap_diag)
        raise
    fresh = store.get(goal.id)
    if fresh is None or fresh.status != GoalStatus.awaiting_confirmation:
        raise AppError(
            code="PLAN_GENERATION_FAILED",
            message="Syllabus generation failed",
            status_code=502,
        )
    _remember(store, principal, key, RETRY_ROUTE, fresh.id, body_hash, 200)
    return fresh


def run_abandon_syllabus(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    idempotency_key: str,
) -> GoalEntity:
    _reject_retired_write(goal=goal, principal=principal)
    key = _require_key(idempotency_key)
    body_hash = hash_request_body({"abandon": True})
    replay = _replay(store, principal, key, ABANDON_ROUTE, goal.id, body_hash)
    if replay is not None:
        return replay
    stored, _status = abandon_plan(store, principal, goal, idempotency_key=idempotency_key)
    try:
        run_generate_for_goal(stored.id, purpose="regenerate")
    except GenerationCancelled:
        current = store.get(stored.id)
        if current is not None and current.status == GoalStatus.generating:
            current.status = GoalStatus.generation_failed
            doc = _plan_doc(current)
            doc["phase"] = "abandoned"
            doc["draft"] = None
            current.plan_json = doc
            store.put(current)
        raise
    fresh = store.get(goal.id)
    if fresh is None or fresh.status != GoalStatus.awaiting_confirmation:
        raise AppError(
            code="PLAN_GENERATION_FAILED",
            message="Syllabus generation failed",
            status_code=502,
        )
    _remember(store, principal, key, ABANDON_ROUTE, fresh.id, body_hash, 200)
    return fresh


def _restore_goal(
    store: GoalStore,
    goal_id: str,
    status: GoalStatus,
    plan_json: dict[str, Any] | None,
    diagnostic_json: dict[str, Any] | None,
) -> None:
    _reject_retired_write()
    goal = store.get(goal_id)
    if goal is None or goal.status == GoalStatus.awaiting_confirmation:
        return
    goal.status = status
    goal.plan_json = plan_json
    goal.diagnostic_json = diagnostic_json
    store.put(goal)


def _empty_plan() -> dict[str, Any]:
    return {
        "flow": "mvp54",
        "phase": "generating",
        "draft": None,
        "locked": False,
        "optimize_rounds": 0,
        "plan_version": 1,
        "audit_abandoned": [],
    }


def _plan_doc(goal: GoalEntity) -> dict[str, Any]:
    raw = goal.plan_json if isinstance(goal.plan_json, dict) else None
    if raw is None or raw.get("flow") != "mvp54":
        return _empty_plan()
    return raw


def _server_versioned_draft(draft: dict[str, Any], version: int) -> dict[str, Any]:
    result = {
        **draft,
        "version": version,
        "nodes": [{**node, "node_id": f"node_{secrets.token_hex(8)}"} for node in draft["nodes"]],
    }
    return SyllabusDraftV1.model_validate(result).model_dump(mode="json")


def _public_draft(goal: GoalEntity) -> dict[str, Any] | None:
    doc = _plan_doc(goal)
    if goal.status not in {GoalStatus.awaiting_confirmation, GoalStatus.active}:
        return None
    if doc.get("phase") == "abandoned":
        return None
    draft = doc.get("draft")
    return dict(draft) if isinstance(draft, dict) else None


def plan_payload(goal: GoalEntity) -> dict[str, Any]:
    status = goal.status
    if status == GoalStatus.generating:
        return {
            "phase": "generating",
            "plan": None,
            "confirmable": False,
            "can_confirm": False,
            "error_code": None,
        }
    if status == GoalStatus.generation_failed:
        return {
            "phase": "generation_failed",
            "plan": None,
            "confirmable": False,
            "can_confirm": False,
            "error_code": "PLAN_GENERATION_FAILED",
        }
    if status in {GoalStatus.awaiting_confirmation, GoalStatus.active}:
        draft = _public_draft(goal)
        complete = syllabus_is_complete(draft) and status == GoalStatus.awaiting_confirmation
        return {
            "phase": status.value,
            "plan": draft,
            "confirmable": complete,
            "can_confirm": complete,
            "error_code": None,
        }
    raise _plan_not_confirmable(status.value)


def _recover_lost_job(goal: GoalEntity) -> None:
    _reject_retired_write()
    if goal.status != GoalStatus.generating:
        return
    if goal.id in _IN_FLIGHT:
        return
    jobs = [
        job
        for job in get_job_store().list_jobs()
        if job.job_type == JOB_TYPE_PLAN_GENERATE
        and str((job.payload or {}).get("goal_id")) == goal.id
    ]
    if any(job.status in _LIVE_JOB for job in jobs):
        return
    # No live job: do not restore an abandoned draft.
    goal.status = GoalStatus.generation_failed
    doc = _plan_doc(goal)
    doc["phase"] = "failed"
    doc["draft"] = None
    goal.plan_json = doc
    goal.updated_at = utc_now()


def _kick_generate(goal: GoalEntity, *, purpose: str) -> None:
    """Request-bound generation. Detached workers must not write the draft later."""
    _reject_retired_write()
    _ = goal
    run_generate_for_goal(goal.id, purpose=purpose)


def run_generate_for_goal(goal_id: str, *, purpose: str) -> None:
    """Generate on the current request. Failure does not restore an abandoned draft."""
    _reject_retired_write()

    _IN_FLIGHT.add(goal_id)
    try:
        _run_generate_for_goal(goal_id, purpose=purpose)
    finally:
        _IN_FLIGHT.discard(goal_id)


def _run_generate_for_goal(goal_id: str, *, purpose: str) -> None:
    _reject_retired_write()
    from app.core.goals import get_goal_store

    store = get_goal_store()
    goal = store.get(goal_id)
    if goal is None or goal.status != GoalStatus.generating:
        return
    session = load_session(goal.diagnostic_json)
    if session is None or int(session.get("counted_answers") or 0) < 1:
        goal.status = GoalStatus.generation_failed
        store.put(goal)
        return
    locale = str(session.get("locale") or "zh")
    context = {
        "locale": locale,
        "trusted": {
            "purpose": "regenerate" if purpose == "regenerate" else "initial",
            "locale": locale,
        },
        "untrusted": {"turns": list(session["turns"])},
    }
    try:
        generated = call_json_role(
            role="syllabus_generate",
            context=context,
            parse=SyllabusGenerateV1.model_validate,
            contract_ref=ContractRef(id="SyllabusGenerate", version="1"),
            timeout_ms=90_000,
            max_output_tokens=8192,
        )
    except GenerationCancelled:
        raise
    except AppError as exc:
        logger.warning(
            "syllabus_generation_failed goal_id=%s code=%s reason=%s",
            goal_id,
            exc.code,
            str((exc.details or {}).get("reason") or ""),
        )
        doc = _plan_doc(goal)
        doc["phase"] = "failed"
        doc["draft"] = None
        goal.plan_json = doc
        goal.status = GoalStatus.generation_failed
        goal.updated_at = utc_now()
        store.put(goal)
        return
    if isinstance(generated.root, SyllabusGenerateUnableV1):
        doc = _plan_doc(goal)
        doc["phase"] = "failed"
        doc["draft"] = None
        goal.plan_json = doc
        goal.status = GoalStatus.generation_failed
        goal.updated_at = utc_now()
        store.put(goal)
        return
    next_version = int(_plan_doc(goal).get("plan_version") or 1) + 1
    draft = _server_versioned_draft(generated.root.as_draft().model_dump(mode="json"), next_version)
    raise_if_cancelled()
    previous_rounds = int(_plan_doc(goal).get("optimize_rounds") or 0)
    goal.plan_json = {
        "flow": "mvp54",
        "phase": "draft",
        "draft": draft,
        "locked": False,
        "optimize_rounds": 0 if purpose == "regenerate" else previous_rounds,
        "plan_version": next_version,
        "audit_abandoned": list(_plan_doc(goal).get("audit_abandoned") or []),
    }
    goal.status = GoalStatus.awaiting_confirmation
    goal.course_version_id = None
    goal.updated_at = utc_now()
    store.put(goal)


def retry_plan(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    idempotency_key: str,
) -> tuple[GoalEntity, int]:
    _reject_retired_write(goal=goal, principal=principal)
    key = _require_key(idempotency_key)
    body_hash = hash_request_body({"retry": True})
    replay = _replay(store, principal, key, RETRY_ROUTE, goal.id, body_hash)
    if replay is not None:
        return replay, 202
    if goal.status != GoalStatus.generation_failed:
        raise _denied(
            "Retry is only allowed after generation_failed",
            from_status=goal.status.value,
        )
    doc = _plan_doc(goal)
    doc["phase"] = "generating"
    doc["draft"] = None
    goal.plan_json = doc
    goal.status = GoalStatus.generating
    stored = store.put(goal)
    return stored, 202


def put_plan(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    draft: dict[str, Any],
    idempotency_key: str,
) -> tuple[dict[str, Any], int]:
    _reject_retired_write(goal=goal, principal=principal)
    key = _require_key(idempotency_key)
    body_hash = hash_request_body({"draft": draft})
    replay = _replay(store, principal, key, PUT_PLAN_ROUTE, goal.id, body_hash)
    if replay is not None:
        return plan_payload(replay), 200
    if goal.status != GoalStatus.awaiting_confirmation:
        raise _plan_not_confirmable(goal.status.value)
    doc = _plan_doc(goal)
    if not syllabus_is_complete(draft):
        raise AppError(
            code="INVALID_SYLLABUS",
            message="Draft does not satisfy SyllabusDraftV1",
            status_code=422,
        )
    next_version = int(doc.get("plan_version") or 1) + 1
    doc["draft"] = _server_versioned_draft(draft, next_version)
    doc["phase"] = "draft"
    doc["locked"] = False
    doc["plan_version"] = next_version
    goal.plan_json = doc
    stored = store.put(goal)
    _remember(store, principal, key, PUT_PLAN_ROUTE, stored.id, body_hash, 200)
    return plan_payload(stored), 200


def refine_plan(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    message: str,
    locale: str,
    idempotency_key: str,
) -> tuple[dict[str, Any], int]:
    _reject_retired_write(goal=goal, principal=principal)
    key = _require_key(idempotency_key)
    body_hash = hash_request_body({"message": message, "locale": locale})
    replay = _replay(store, principal, key, REFINE_ROUTE, goal.id, body_hash)
    if replay is not None:
        return plan_payload(replay), 200
    if goal.status != GoalStatus.awaiting_confirmation:
        raise _plan_not_confirmable(goal.status.value)
    doc = _plan_doc(goal)
    limit = int(get_settings().outline_optimize_max_rounds)
    rounds = int(doc.get("optimize_rounds") or 0)
    if rounds >= limit:
        raise AppError(
            code="REFINE_LIMIT_REACHED",
            message="Outline optimize limit reached",
            status_code=422,
            details={"rounds": rounds, "limit": limit},
        )
    draft = doc.get("draft")
    if not isinstance(draft, dict):
        raise _plan_not_confirmable(goal.status.value)
    context = {
        "locale": locale,
        "trusted": {"round_ordinal": rounds + 1, "round_limit": limit, "locale": locale},
        "untrusted": {"current_draft": draft, "message": message},
    }
    try:
        parsed = call_json_role(
            role="syllabus_optimize",
            context=context,
            parse=SyllabusOptimizeV1.model_validate,
            contract_ref=ContractRef(id="SyllabusOptimize", version="1"),
            timeout_ms=60_000,
            max_output_tokens=8192,
        )
    except AppError as exc:
        raise _map_model_error(exc) from exc
    if parsed.updated and parsed.draft is not None:
        raise_if_cancelled()
        next_version = int(doc.get("plan_version") or 1) + 1
        doc["draft"] = _server_versioned_draft(parsed.draft.model_dump(mode="json"), next_version)
        doc["optimize_rounds"] = rounds + 1
        doc["plan_version"] = next_version
        goal.plan_json = doc
        stored = store.put(goal)
    else:
        stored = goal
    raise_if_cancelled()
    _remember(store, principal, key, REFINE_ROUTE, stored.id, body_hash, 200)
    payload = plan_payload(stored)
    payload["assistant_message"] = parsed.assistant_message or ""
    return payload, 200


def abandon_plan(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    idempotency_key: str,
) -> tuple[GoalEntity, int]:
    _reject_retired_write(goal=goal, principal=principal)
    key = _require_key(idempotency_key)
    body_hash = hash_request_body({"abandon": True})
    replay = _replay(store, principal, key, ABANDON_ROUTE, goal.id, body_hash)
    if replay is not None:
        return replay, 202
    if goal.status != GoalStatus.awaiting_confirmation:
        raise _denied(
            "Abandon is only allowed while awaiting confirmation",
            from_status=goal.status.value,
        )
    doc = _plan_doc(goal)
    audit = list(doc.get("audit_abandoned") or [])
    if isinstance(doc.get("draft"), dict):
        audit.append({"draft": doc["draft"], "abandoned": True})
    goal.plan_json = {
        "flow": "mvp54",
        "phase": "abandoned",
        "draft": None,
        "locked": False,
        "optimize_rounds": 0,
        "plan_version": int(doc.get("plan_version") or 1) + 1,
        "audit_abandoned": audit,
    }
    goal.status = GoalStatus.generating
    stored = store.put(goal)
    return stored, 202


def confirm_plan_mvp54(
    store: GoalStore,
    principal: Principal,
    goal: GoalEntity,
    *,
    plan_version: int | None,
    idempotency_key: str,
    client_confirm_id: str | None,
) -> tuple[GoalEntity, dict[str, Any], int]:
    _reject_retired_write(goal=goal, principal=principal)
    key = _require_key(idempotency_key)
    body_hash = hash_request_body(
        {"plan_version": plan_version, "client_confirm_id": client_confirm_id}
    )
    replay = _replay(store, principal, key, CONFIRM_ROUTE, goal.id, body_hash)
    if replay is not None and replay.status == GoalStatus.active:
        return replay, _public_draft(replay) or {}, 200
    if goal.status != GoalStatus.awaiting_confirmation:
        raise _plan_not_confirmable(goal.status.value)
    doc = _plan_doc(goal)
    if plan_version is not None and int(doc.get("plan_version") or 0) != plan_version:
        raise AppError(
            code="VERSION_CONFLICT",
            message="plan_version does not match the current draft",
            status_code=409,
            details={"expected": doc.get("plan_version"), "got": plan_version},
        )
    raw_draft = doc.get("draft")
    draft = raw_draft if isinstance(raw_draft, dict) else None
    if draft is None or not syllabus_is_complete(draft):
        raise AppError(
            code="PLAN_INCOMPLETE",
            message="Draft is incomplete and cannot be confirmed",
            status_code=422,
            details={"goal_status": goal.status.value},
        )
    doc["phase"] = "locked"
    doc["locked"] = True
    doc["current_node_id"] = str(draft["nodes"][0]["node_id"])
    goal.plan_json = doc
    goal.status = GoalStatus.active
    goal.confirmed_version = int(draft["version"])
    goal.course_version_id = f"personal:{goal.id}:{doc['plan_version']}"
    goal.updated_at = utc_now()
    stored = store.put(goal)
    _remember(store, principal, key, CONFIRM_ROUTE, stored.id, body_hash, 200)
    return stored, dict(draft), 200
