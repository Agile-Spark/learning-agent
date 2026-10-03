"""Drain durable goal conversation runs after message admission commits."""

from __future__ import annotations

import logging
import secrets
import threading
from typing import Any

from app.adapters.db.owner_scope import owner_scope
from app.application.model_call import call_json_role
from app.contracts.model_outputs import (
    ContractRef,
    GoalClarifyReplyV1,
    SyllabusGenerateV1,
    SyllabusOptimizeV1,
)
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.goal_profiles import get_goal_profile_store
from app.core.goal_read_only import assert_goal_writes_enabled
from app.core.goals import GoalStore, get_goal_store
from app.domain.goal.conversation import policy_limit
from app.ports.model_gateway import ModelGateway

logger = logging.getLogger(__name__)
_stop = threading.Event()
_pump_lock = threading.Lock()
_thread: threading.Thread | None = None
_RUN_LEASE_SECONDS = 240


def _profile_summary(owner_user_id: str, goal_id: str) -> dict[str, Any]:
    profile = get_goal_profile_store().get(owner_user_id, goal_id)
    if profile is None:
        return {}
    payload = profile.payload
    summary: dict[str, Any] = {}
    for field in ("role", "tech_basics", "preferences"):
        value = payload.get(field)
        if isinstance(value, str):
            summary[field] = value[:200]
        elif isinstance(value, dict):
            summary[field] = {
                str(key)[:80]: str(item)[:200] for key, item in list(value.items())[:8]
            }
    return summary


def _process_run(store: GoalStore, run: dict[str, Any], gateway: ModelGateway | None) -> None:
    assert_goal_writes_enabled()
    goal_id = str(run["goal_id"])
    owner_user_id = str(run["owner_user_id"])
    goal = store.get(goal_id)
    session = store.get_creation_session(goal_id, owner_user_id, limit=12)
    if goal is None or session is None:
        raise AppError(code="NOT_FOUND", message="Goal run source is unavailable", status_code=404)
    turns = session["turns"]
    current = next((turn for turn in turns if turn["turn_id"] == run["turn_id"]), None)
    if current is None:
        raise AppError(code="RUN_IN_FLIGHT", message="Run turn is unavailable", status_code=409)
    if run["kind"] in {"generate_initial", "regenerate"}:
        generated = call_json_role(
            role="syllabus_generate",
            context={
                "trusted": {
                    "generation_purpose": run["kind"],
                    "current_version": goal.current_draft_version,
                    "quota_policy": goal.quota_policy,
                },
                "untrusted": {
                    "goal_text": goal.raw_text[:4000],
                    "turns": [
                        {"answer": str(turn["content"])[:1000]}
                        for turn in turns
                        if turn["role"] == "user"
                        and turn["kind"] not in {"generate_initial", "regenerate"}
                    ],
                    "goal_profile_summary": _profile_summary(owner_user_id, goal_id),
                },
            },
            parse=SyllabusGenerateV1.model_validate,
            contract_ref=ContractRef(id="SyllabusGenerate", version="1"),
            timeout_ms=90_000,
            max_output_tokens=8192,
            gateway=gateway,
        )
        if generated.root.result_type == "unable":
            raise AppError(
                code="MODEL_OUTPUT_REJECTED",
                message="The model did not produce an outline for a verified topic",
                status_code=502,
            )
        assert_goal_writes_enabled()
        store.finish_conversation_run(
            run["run_id"],
            owner_user_id,
            "已生成学习大纲，请查看并确认是否符合预期。",
            None,
            True,
            lease_token=run["lease_token"],
            draft_payload=generated.root.as_draft().model_dump(mode="json"),
        )
        return
    if run["kind"] == "outline_adjustment":
        version = goal.current_draft_version
        draft = (
            store.get_syllabus_version(goal_id, owner_user_id, version)
            if version is not None
            else None
        )
        if draft is None:
            raise AppError(
                code="VERSION_CONFLICT", message="Outline is unavailable", status_code=409
            )
        optimized = call_json_role(
            role="syllabus_optimize",
            context={
                "trusted": {"current_version": version},
                "untrusted": {"message": current["content"], "current_draft": draft},
            },
            parse=SyllabusOptimizeV1.model_validate,
            contract_ref=ContractRef(id="SyllabusOptimize", version="1"),
            timeout_ms=90_000,
            max_output_tokens=8192,
            gateway=gateway,
        )
        draft_payload = (
            optimized.draft.model_dump(mode="json")
            if optimized.updated and optimized.draft is not None
            else None
        )
        message = optimized.assistant_message or (
            "已生成新版学习大纲。" if draft_payload is not None else "大纲保持不变。"
        )
        assert_goal_writes_enabled()
        store.finish_conversation_run(
            run["run_id"],
            owner_user_id,
            message,
            None,
            True,
            lease_token=run["lease_token"],
            draft_payload=draft_payload,
        )
        return
    policy = goal.quota_policy
    clarification_limit = policy_limit(policy, "clarification_limit")
    used = int(session["clarification_count"])
    reply = call_json_role(
        role="goal_clarify",
        context={
            "trusted": {
                "clarification_count": used,
                "remaining_clarifications": max(0, clarification_limit - used),
                "quota_policy": policy,
            },
            "untrusted": {
                "goal_text": goal.raw_text[:4000],
                "current_message": str(current["content"])[:4000],
                "recent_turns": [
                    {"role": turn["role"], "content": str(turn["content"])[:1000]}
                    for turn in turns[-8:]
                ],
                "goal_profile_summary": _profile_summary(owner_user_id, goal_id),
            },
        },
        parse=GoalClarifyReplyV1.model_validate,
        contract_ref=ContractRef(id="GoalClarifyReply", version="1"),
        timeout_ms=30_000,
        max_output_tokens=1024,
        gateway=gateway,
    )
    assert_goal_writes_enabled()
    store.finish_conversation_run(
        run["run_id"],
        owner_user_id,
        reply.assistant_message,
        reply.question,
        reply.ready_to_generate,
        lease_token=run["lease_token"],
    )


def drain_goal_conversation_runs(
    *, max_runs: int = 8, worker_id: str | None = None, gateway: ModelGateway | None = None
) -> int:
    if get_settings().goal_read_only:
        return 0
    store = get_goal_store()
    worker = worker_id or f"goal_worker_{secrets.token_urlsafe(8)}"
    processed = 0
    for _ in range(max_runs):
        if get_settings().goal_read_only:
            break
        run = store.claim_next_conversation_run(worker, _RUN_LEASE_SECONDS)
        if run is None:
            break
        with owner_scope(str(run["owner_user_id"])):
            try:
                _process_run(store, run, gateway)
            except Exception as exc:
                error_code = exc.code if isinstance(exc, AppError) else "GOAL_AGENT_FAILED"
                try:
                    assert_goal_writes_enabled()
                    store.fail_conversation_run(
                        run["run_id"], run["owner_user_id"], run["lease_token"], error_code
                    )
                except (AppError, KeyError):
                    pass
                logger.warning(
                    "goal_conversation_run_failed error_code=%s details=%s "
                    "error_type=%s error=%s",
                    error_code,
                    exc.details if isinstance(exc, AppError) else None,
                    type(exc).__name__,
                    str(exc),
                )
        processed += 1
    return processed


def _pump_loop() -> None:
    settings = get_settings()
    interval = float(settings.sandbox_worker_poll_seconds)
    worker_id = f"goal_worker_{secrets.token_urlsafe(8)}"
    while not _stop.is_set():
        try:
            processed = drain_goal_conversation_runs(worker_id=worker_id)
        except Exception:
            logger.exception("goal_conversation_pump_error")
            processed = 0
        if _stop.wait(0 if processed else interval):
            break


def start_goal_conversation_pump() -> None:
    global _thread
    if get_settings().app_env == "test" or get_settings().goal_read_only:
        return
    with _pump_lock:
        if _thread is not None and _thread.is_alive():
            return
        _stop.clear()
        _thread = threading.Thread(target=_pump_loop, name="goal-conversation-pump", daemon=True)
        _thread.start()


def stop_goal_conversation_pump() -> None:
    _stop.set()
