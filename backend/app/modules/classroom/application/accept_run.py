"""Run 受理用例：幂等 + task_semantics 解析 + queued 写入 + journal（同 UoW）。

对齐：契约冻结 §1／§4.1；补丁 H1（同 UoW）／H3（conflict_reject）／M5。
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from app.core.admit import assert_admit_execution_commands, assert_admit_new_v2_thread
from app.core.errors import AppError
from app.modules.classroom.application.deletion_barrier import assert_v2_writes_allowed
from app.modules.classroom.contracts import (
    AcceptRunCommand,
    AcceptRunResult,
    CreateThreadCommand,
    ThreadView,
)
from app.modules.classroom.domain.task_semantics import (
    is_teaching_intent,
    resolve_task_semantics,
)
from app.modules.classroom.ports import (
    AttemptRecord,
    ClassroomV2UnitOfWork,
    JournalEventRecord,
    RunJobRecord,
    RunRecord,
    ThreadRecord,
)

_ACTIVE_STATUSES = frozenset(
    {"queued", "running", "waiting", "recovering", "cancel_requested"}
)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _request_hash(command: AcceptRunCommand) -> str:
    payload = command.model_dump(mode="json")
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_thread(
    uow: ClassroomV2UnitOfWork,
    *,
    owner_user_id: str,
    command: CreateThreadCommand,
    thread_id: str | None = None,
) -> ThreadView:
    """Get the owner's existing goal thread or create it once."""
    existing = (
        uow.get_thread(thread_id)
        if thread_id is not None
        else uow.find_thread_by_goal(owner_user_id=owner_user_id, goal_id=command.goal_id)
    )
    if existing is not None:
        if existing.owner_user_id != owner_user_id or existing.goal_id != command.goal_id:
            raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)
        return _thread_view(existing)

    assert_v2_writes_allowed(owner_user_id, surface="business")
    # IMP-18a／M7：仅新建路径；幂等取回上面已 early-return
    assert_admit_new_v2_thread()

    tid = thread_id or _new_id("cth")
    thread = ThreadRecord(
        thread_id=tid,
        owner_user_id=owner_user_id,
        goal_id=command.goal_id,
        curriculum_version=command.curriculum_version,
        business_version=command.business_version,
        active_run_id=None,
        event_head=0,
    )
    stored = uow.create_thread_if_absent(thread)
    if stored is None:
        raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)
    uow.commit()
    return _thread_view(stored)


def accept_run(
    uow: ClassroomV2UnitOfWork,
    *,
    owner_user_id: str,
    thread_id: str,
    command: AcceptRunCommand,
    idempotency_key: str,
) -> AcceptRunResult:
    """受理 user_turn／request_help：写入 queued Run + journal ``run.accepted``。"""
    if not idempotency_key or not idempotency_key.strip():
        raise AppError(
            code="VALIDATION_ERROR",
            message="Idempotency-Key must be a non-empty string",
            status_code=400,
            details={"header": "Idempotency-Key"},
        )

    thread = uow.lock_thread(thread_id)
    if thread is None or thread.owner_user_id != owner_user_id:
        raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)

    req_hash = _request_hash(command)
    prior = uow.find_run_by_idempotency(
        owner_user_id=owner_user_id, idempotency_key=idempotency_key.strip()
    )
    if prior is not None:
        if prior.request_hash != req_hash:
            raise AppError(
                code="IDEMPOTENCY_CONFLICT",
                message="Idempotency-Key reused with a different request body",
                status_code=409,
                details={"idempotency_key": idempotency_key},
            )
        return AcceptRunResult(
            run_id=prior.run_id,
            thread_id=prior.thread_id,
            status=prior.status,  # type: ignore[arg-type]
            task_semantics=prior.task_semantics,  # type: ignore[arg-type]
            attempt_no=prior.active_attempt,
            replayed=True,
        )

    # 幂等回放不写权威；新受理须冻检（journal＋run）＋执行准入
    assert_v2_writes_allowed(owner_user_id, surface="journal")
    # IMP-18a／M7：新 Run／Help；幂等回放上面已 early-return
    assert_admit_execution_commands()

    if not is_teaching_intent(command.intent):
        raise AppError(
            code="VALIDATION_ERROR",
            message=f"intent={command.intent!r} does not create a teaching run",
            status_code=400,
            details={"intent": command.intent},
        )

    # H3：conflict_reject — 已有 active Run 则拒绝
    if thread.active_run_id:
        active = uow.get_run(thread.active_run_id)
        if active is not None and active.status in _ACTIVE_STATUSES:
            raise AppError(
                code="RUN_IN_FLIGHT",
                message="Thread already has an active run",
                status_code=409,
                details={"active_run_id": active.run_id, "status": active.status},
            )

    semantics = resolve_task_semantics(
        intent=command.intent, context_refs=command.context_refs
    )
    assert semantics is not None

    run_id = _new_id("run")
    attempt_no = 1
    fixed_input: dict[str, Any] = {
        "task_semantics": semantics,
        "intent": command.intent,
        "input": command.input,
        "context_refs": [r.model_dump() for r in command.context_refs],
        "expected_resource_version": command.expected_resource_version,
        # 版本钉扎占位；灵枢波次填真实 graph/policy/prompt
        "graph_version": "classroom.teach.v2.skeleton",
        "policy_version": "policy.skeleton",
        "prompt_version": "prompt.skeleton",
    }
    run = RunRecord(
        run_id=run_id,
        thread_id=thread_id,
        owner_user_id=owner_user_id,
        intent=command.intent,
        status="queued",
        task_semantics=semantics,
        outcome=None,
        original_task_completed=None,
        input_snapshot_ref=None,
        context_refs=[r.model_dump() for r in command.context_refs],
        fixed_input=fixed_input,
        active_attempt=attempt_no,
        idempotency_key=idempotency_key.strip(),
        request_hash=req_hash,
    )
    attempt = AttemptRecord(
        attempt_id=_new_id("att"),
        run_id=run_id,
        attempt_no=attempt_no,
        status="pending",
        fencing_token=0,
        graph_thread_id=f"lg_{run_id}_{attempt_no}",
    )
    seq = uow.next_journal_seq(thread_id)
    event = JournalEventRecord(
        event_id=_new_id("evt"),
        thread_id=thread_id,
        seq=seq,
        event_type="run.accepted",
        payload={
            "run_id": run_id,
            "intent": command.intent,
            "task_semantics": semantics,
            "status": "queued",
        },
        run_id=run_id,
        schema_version=1,
    )

    thread.active_run_id = run_id
    thread.event_head = seq
    uow.save_run(run)
    uow.save_attempt(attempt)
    uow.save_job(RunJobRecord(run_id=run_id))
    uow.append_journal(event)
    uow.append_outbox(event_id=event.event_id, run_id=run_id, event_type=event.event_type)
    uow.save_thread(thread)
    # IMP-15b／DRILL-F7：提交前注入 → 缓冲脏写丢弃，无半写入 Run／消息
    from app.core.drill_fault import raise_if_accept_precommit_fault

    raise_if_accept_precommit_fault(idempotency_key=idempotency_key)
    # 同 UoW 提交：run + attempt + journal + thread 头
    uow.commit()

    # IMP-16b／DRILL-F8：权威 **已 commit** 后、返回成功体前丢响应。
    # 禁放 commit 前（与 F7 假绿）；同键再请求取回原 Run，消息不双写。
    from app.core.drill_fault import raise_if_accept_postcommit_lost_fault

    raise_if_accept_postcommit_lost_fault(
        run_id=run_id,
        idempotency_key=idempotency_key,
    )

    return AcceptRunResult(
        run_id=run_id,
        thread_id=thread_id,
        status="queued",
        task_semantics=semantics,
        attempt_no=attempt_no,
        replayed=False,
    )


def _thread_view(thread: ThreadRecord) -> ThreadView:
    return ThreadView(
        thread_id=thread.thread_id,
        owner_user_id=thread.owner_user_id,
        goal_id=thread.goal_id,
        curriculum_version=thread.curriculum_version,
        business_version=thread.business_version,
        active_run_id=thread.active_run_id,
        event_head=thread.event_head,
    )
