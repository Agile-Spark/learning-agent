"""Classroom 工具派发／结果归档（IMP-21c · MAP-06／H2 · SB-08a／b）。

- **SB-08a 归档权**：``ingest_tool_result_archive`` — token＋原派发＋幂等＋冻检；
  仅写 ``action_receipt``／对账事实并通知协调器；**禁止**恢复旧图／草稿／Commit／再派发。
- **SB-08b 执行权**：``assert_execution_grant_for_resume`` — 须 Grant＋active attempt＋fencing；
  迟到归档路径**不得**调用本门闸冒充执行。

进程内账本可测；≠ Compose 真机 sandbox／YZ。合法归档 **≠** fencing「晚写通过」。
"""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.drill_fault import (
    force_tool_unknown_after_dispatch_if_active,
    mark_late_tool_result_archive_if_active,
)
from app.core.errors import AppError
from app.core.jobs import new_execution_token
from app.modules.classroom.application.deletion_barrier import assert_v2_writes_allowed
from app.modules.classroom.ports import ClassroomV2UnitOfWork
from app.runtime.contracts import ExecutionGrant

ToolActionStatus = Literal[
    "dispatched",
    "reconciling",
    "archived",
    "succeeded",
    "failed",
]

CoordinatorPhase = Literal["idle", "reconciling", "notified_archive"]


@dataclass
class ActionReceiptRecord:
    """可观察收据／对账事实（SB-08a 允许写面）。"""

    receipt_id: str
    action_id: str
    run_id: str
    execution_token_fingerprint: str
    tool_name: str
    payload: dict[str, Any]
    late: bool = False
    fencing_late_write_passed: bool = False  # 钉死：合法归档永不置 True


@dataclass
class ToolActionRecord:
    action_id: str
    run_id: str
    thread_id: str
    owner_user_id: str
    tool_name: str
    semantic_slot: str
    execution_token: str
    status: ToolActionStatus = "dispatched"
    attempt_no: int | None = None
    idempotency_consumed: str | None = None
    receipt: ActionReceiptRecord | None = None
    coordinator_phase: CoordinatorPhase = "idle"
    dispatch_count: int = 1
    resume_attempted: bool = False
    draft_written: bool = False
    message_committed: bool = False
    redispatch_count: int = 0


@dataclass
class DispatchResult:
    action: ToolActionRecord
    redispatched: bool = False


@dataclass
class AwaitResult:
    """派发后等待面出口。"""

    action: ToolActionRecord
    phase: Literal["awaiting", "reconciling"]
    result_visible: bool
    run_status: str | None = None


@dataclass
class ArchiveResult:
    """SB-08a 归档出口。"""

    receipt: ActionReceiptRecord
    action: ToolActionRecord
    coordinator_notified: bool
    replayed: bool = False
    late: bool = False
    # 显式：本成功 **不** 计入 fencing 晚写通过（AC-H2-03）
    fencing_late_write_passed: bool = False


@dataclass
class _ToolActionBook:
    by_id: dict[str, ToolActionRecord] = field(default_factory=dict)
    by_token: dict[str, str] = field(default_factory=dict)
    by_slot: dict[tuple[str, str], str] = field(default_factory=dict)
    # 侧效计数器（负向断言：伪造／错绑不得增）
    receipt_writes: int = 0
    coordinator_notices: int = 0
    execute_calls: int = 0
    dispatch_calls: int = 0


_lock = threading.RLock()
_book = _ToolActionBook()


def reset_tool_action_book_for_tests() -> None:
    global _book
    with _lock:
        _book = _ToolActionBook()


def _token_fingerprint(token: str) -> str:
    stripped = token.strip()
    return f"{stripped[:8]}…len={len(stripped)}"


def _new_action_id() -> str:
    return f"act_{secrets.token_urlsafe(10)}"


def _new_receipt_id() -> str:
    return f"rcpt_{secrets.token_urlsafe(10)}"


def get_tool_action(action_id: str) -> ToolActionRecord | None:
    with _lock:
        row = _book.by_id.get(action_id)
        return None if row is None else _copy_action(row)


def get_tool_action_by_token(execution_token: str) -> ToolActionRecord | None:
    with _lock:
        aid = _book.by_token.get(execution_token)
        if not aid:
            return None
        row = _book.by_id.get(aid)
        return None if row is None else _copy_action(row)


def tool_action_book_stats() -> dict[str, int]:
    with _lock:
        return {
            "receipt_writes": _book.receipt_writes,
            "coordinator_notices": _book.coordinator_notices,
            "execute_calls": _book.execute_calls,
            "dispatch_calls": _book.dispatch_calls,
            "actions": len(_book.by_id),
        }


def _copy_action(row: ToolActionRecord) -> ToolActionRecord:
    receipt = None
    if row.receipt is not None:
        receipt = ActionReceiptRecord(
            receipt_id=row.receipt.receipt_id,
            action_id=row.receipt.action_id,
            run_id=row.receipt.run_id,
            execution_token_fingerprint=row.receipt.execution_token_fingerprint,
            tool_name=row.receipt.tool_name,
            payload=dict(row.receipt.payload),
            late=row.receipt.late,
            fencing_late_write_passed=row.receipt.fencing_late_write_passed,
        )
    return ToolActionRecord(
        action_id=row.action_id,
        run_id=row.run_id,
        thread_id=row.thread_id,
        owner_user_id=row.owner_user_id,
        tool_name=row.tool_name,
        semantic_slot=row.semantic_slot,
        execution_token=row.execution_token,
        status=row.status,
        attempt_no=row.attempt_no,
        idempotency_consumed=row.idempotency_consumed,
        receipt=receipt,
        coordinator_phase=row.coordinator_phase,
        dispatch_count=row.dispatch_count,
        resume_attempted=row.resume_attempted,
        draft_written=row.draft_written,
        message_committed=row.message_committed,
        redispatch_count=row.redispatch_count,
    )


def dispatch_tool_action(
    *,
    run_id: str,
    thread_id: str,
    owner_user_id: str,
    tool_name: str,
    semantic_slot: str,
    attempt_no: int | None = None,
    execution_token: str | None = None,
) -> DispatchResult:
    """登记原派发（prepared→dispatched）。同 slot 已在未知／等待窗 → **拒重派**。"""
    assert_v2_writes_allowed(owner_user_id, surface="business")
    with _lock:
        _book.dispatch_calls += 1
        slot_key = (run_id, semantic_slot)
        existing_id = _book.by_slot.get(slot_key)
        if existing_id:
            existing = _book.by_id[existing_id]
            if existing.status in ("dispatched", "reconciling"):
                existing.redispatch_count += 1
                raise AppError(
                    code="TOOL_REDISPATCH_FORBIDDEN",
                    message=(
                        "blind redispatch refused while tool result unknown "
                        "or still awaiting reconcile"
                    ),
                    status_code=409,
                    details={
                        "action_id_prefix": existing.action_id[:12],
                        "run_id_prefix": run_id[:12],
                        "semantic_slot": semantic_slot,
                        "action_status": existing.status,
                        "note": "F1-b_no_blind_redispatch",
                    },
                )
        token = execution_token or new_execution_token()
        action_id = _new_action_id()
        row = ToolActionRecord(
            action_id=action_id,
            run_id=run_id,
            thread_id=thread_id,
            owner_user_id=owner_user_id,
            tool_name=tool_name,
            semantic_slot=semantic_slot,
            execution_token=token,
            status="dispatched",
            attempt_no=attempt_no,
            coordinator_phase="idle",
        )
        _book.by_id[action_id] = row
        _book.by_token[token] = action_id
        _book.by_slot[slot_key] = action_id
        return DispatchResult(action=_copy_action(row))


def await_tool_result_after_dispatch(
    uow: ClassroomV2UnitOfWork,
    *,
    action_id: str,
    external_result: dict[str, Any] | None = None,
) -> AwaitResult:
    """派发成功后的等待面：``tool_unknown`` 武装 → 吞回执／进入对账中。"""
    with _lock:
        row = _book.by_id.get(action_id)
        if row is None:
            raise AppError(
                code="NOT_FOUND",
                message="tool action not found",
                status_code=404,
                details={"action_id_prefix": action_id[:12]},
            )
        if row.status == "reconciling":
            run = uow.get_run(row.run_id)
            return AwaitResult(
                action=_copy_action(row),
                phase="reconciling",
                result_visible=False,
                run_status=run.status if run else None,
            )
        if row.status != "dispatched":
            raise AppError(
                code="CONFLICT_REJECT",
                message=f"action not awaiting result; status={row.status}",
                status_code=409,
                details={
                    "action_id_prefix": row.action_id[:12],
                    "action_status": row.status,
                },
            )

        unknown = force_tool_unknown_after_dispatch_if_active(
            run_id=row.run_id,
            action_id=row.action_id,
            execution_token=row.execution_token,
        )
        if unknown:
            # 吞回执：即使夹具传入 external_result 也不可见
            row.status = "reconciling"
            row.coordinator_phase = "reconciling"
            run = uow.get_run(row.run_id)
            if run is not None and run.status in ("running", "waiting"):
                run.status = "reconciling"
                uow.save_run(run)
                uow.commit()
            return AwaitResult(
                action=_copy_action(row),
                phase="reconciling",
                result_visible=False,
                run_status="reconciling",
            )

        # 非演练：结果可见（进程内同步回执占位）
        run = uow.get_run(row.run_id)
        return AwaitResult(
            action=_copy_action(row),
            phase="awaiting",
            result_visible=external_result is not None,
            run_status=run.status if run else None,
        )


def query_reconcile_by_token(execution_token: str) -> ToolActionRecord | None:
    """对账查询入口：按 execution token 取原派发绑定（结论前仍禁重派）。"""
    return get_tool_action_by_token(execution_token)


def ingest_tool_result_archive(
    *,
    execution_token: str,
    action_id: str,
    run_id: str,
    result_payload: dict[str, Any],
    idempotency_key: str,
    late: bool = False,
) -> ArchiveResult:
    """SB-08a · Tool Result Ingestor 归档面。

    须：token 匹配、action 绑定、幂等、主体未冻。
    **仅**写收据／通知协调器；禁止 resume／draft／Commit／再派发。
    ``late=True`` 或 ``late_tool_result`` 武装 → 合法迟到归档观测。
    合法归档成功时 ``fencing_late_write_passed`` **恒为 False**（≠ P4-D3 晚写通过）。
    """
    with _lock:
        row = _book.by_id.get(action_id)
        if row is None:
            raise AppError(
                code="TOOL_TOKEN_REJECT",
                message="action not found for archive",
                status_code=401,
                details={"reason": "unknown_action", "gate": "SB-08a"},
            )

        # 错绑：token／action／run 不一致
        if row.execution_token != execution_token:
            raise AppError(
                code="TOOL_TOKEN_REJECT",
                message="execution token mismatch",
                status_code=401,
                details={
                    "reason": "token_mismatch",
                    "gate": "SB-08a",
                    "action_id_prefix": action_id[:12],
                    "execution_token_prefix": execution_token.strip()[:8],
                    "execution_token_len": len(execution_token.strip()),
                },
            )
        if row.run_id != run_id:
            raise AppError(
                code="TOOL_TOKEN_REJECT",
                message="action/run binding mismatch",
                status_code=401,
                details={
                    "reason": "run_mismatch",
                    "gate": "SB-08a",
                    "action_id_prefix": action_id[:12],
                    "run_id_prefix": run_id[:12],
                },
            )

        owner_user_id = row.owner_user_id

    # 冻检在锁外（可能抛）；鉴权失败 vs 冻检须可区分
    try:
        assert_v2_writes_allowed(owner_user_id, surface="business")
    except AppError as exc:
        if exc.code == "DELETION_IN_PROGRESS":
            raise AppError(
                code="DELETION_IN_PROGRESS",
                message="archive refused: subject frozen",
                status_code=409,
                details={
                    "reason": "freeze_reject",
                    "gate": "SB-08a",
                    "action_id_prefix": action_id[:12],
                },
            ) from exc
        raise

    with _lock:
        row = _book.by_id.get(action_id)
        if row is None:
            raise AppError(
                code="TOOL_TOKEN_REJECT",
                message="action not found for archive",
                status_code=401,
                details={"reason": "unknown_action", "gate": "SB-08a"},
            )

        # 幂等：已归档同键 → no-op（无新副作用）
        if row.receipt is not None and row.idempotency_consumed == idempotency_key:
            return ArchiveResult(
                receipt=row.receipt,
                action=_copy_action(row),
                coordinator_notified=row.coordinator_phase == "notified_archive",
                replayed=True,
                late=row.receipt.late,
                fencing_late_write_passed=False,
            )
        if row.receipt is not None and row.idempotency_consumed != idempotency_key:
            raise AppError(
                code="TOOL_IDEMPOTENCY_CONFLICT",
                message="idempotency key conflict; archive already consumed",
                status_code=409,
                details={
                    "reason": "idempotency_replay_conflict",
                    "gate": "SB-08a",
                    "action_id_prefix": action_id[:12],
                },
            )

        receipt_id = _new_receipt_id()
        drill_late = mark_late_tool_result_archive_if_active(
            run_id=row.run_id,
            action_id=row.action_id,
            receipt_id=receipt_id,
            execution_token=row.execution_token,
        )
        treat_late = bool(late or drill_late)

        receipt = ActionReceiptRecord(
            receipt_id=receipt_id,
            action_id=row.action_id,
            run_id=row.run_id,
            execution_token_fingerprint=_token_fingerprint(row.execution_token),
            tool_name=row.tool_name,
            payload=dict(result_payload),
            late=treat_late,
            fencing_late_write_passed=False,
        )
        row.receipt = receipt
        row.idempotency_consumed = idempotency_key
        row.status = "archived"
        row.coordinator_phase = "notified_archive"
        _book.receipt_writes += 1
        _book.coordinator_notices += 1
        return ArchiveResult(
            receipt=receipt,
            action=_copy_action(row),
            coordinator_notified=True,
            replayed=False,
            late=receipt.late,
            fencing_late_write_passed=False,
        )


def assert_execution_grant_for_resume(
    *,
    grant: ExecutionGrant | None,
    action_id: str | None = None,
    require_active_attempt: bool = True,
    attempt_active: bool = False,
    fencing_valid: bool = False,
) -> None:
    """SB-08b 执行门闸：恢复图／派发／Commit／草稿前须 Grant＋当前 attempt＋fencing。

    迟到归档路径**禁止**调用本函数冒充执行；无 Grant 一律拒。
    """
    with _lock:
        _book.execute_calls += 1
        if action_id and action_id in _book.by_id:
            _book.by_id[action_id].resume_attempted = True

    if grant is None:
        raise AppError(
            code="EXECUTION_GRANT_REQUIRED",
            message="SB-08b: ExecutionGrant required for resume/dispatch/commit",
            status_code=403,
            details={"gate": "SB-08b", "reason": "missing_grant"},
        )
    if require_active_attempt and not attempt_active:
        raise AppError(
            code="EXECUTION_GRANT_REQUIRED",
            message="SB-08b: active attempt required",
            status_code=403,
            details={"gate": "SB-08b", "reason": "no_active_attempt"},
        )
    if not fencing_valid:
        raise AppError(
            code="STALE_FENCING",
            message="SB-08b: fencing rejected on execute path",
            status_code=409,
            details={"gate": "SB-08b", "reason": "stale_fencing"},
        )


def refuse_archive_side_effects_on_execute_path(
    *,
    action_id: str,
    op: Literal["resume_graph", "write_draft", "commit_message", "redispatch"],
) -> None:
    """归档权持有者尝试执行面动作 → 一律拒绝（AC-H2-02）。"""
    with _lock:
        row = _book.by_id.get(action_id)
        if row is not None:
            if op == "resume_graph":
                row.resume_attempted = True
            elif op == "write_draft":
                row.draft_written = True
            elif op == "commit_message":
                row.message_committed = True
            elif op == "redispatch":
                row.redispatch_count += 1
    raise AppError(
        code="ARCHIVE_EXECUTE_FORBIDDEN",
        message=f"SB-08a archive path cannot perform execute op={op}",
        status_code=403,
        details={"gate": "SB-08a", "forbidden_op": op, "note": "AC-H2-02"},
    )
