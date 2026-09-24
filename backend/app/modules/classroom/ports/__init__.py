"""Classroom v2 仓储 Port（业务模块内接口；实现可在 adapters 或测试 Memory）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


@dataclass
class ThreadRecord:
    thread_id: str
    owner_user_id: str
    goal_id: str
    curriculum_version: str
    business_version: int = 0
    active_run_id: str | None = None
    event_head: int = 0


@dataclass
class RunRecord:
    run_id: str
    thread_id: str
    owner_user_id: str
    intent: str
    status: str
    task_semantics: str | None = None
    outcome: str | None = None
    original_task_completed: bool | None = None
    input_snapshot_ref: str | None = None
    context_refs: list[dict[str, Any]] = field(default_factory=list)
    fixed_input: dict[str, Any] = field(default_factory=dict)
    active_attempt: int = 0
    idempotency_key: str | None = None
    request_hash: str | None = None


@dataclass
class AttemptRecord:
    attempt_id: str
    run_id: str
    attempt_no: int
    status: str = "pending"
    worker_id: str | None = None
    lease_until: datetime | None = None
    fencing_token: int = 0
    graph_thread_id: str | None = None


@dataclass
class RunJobRecord:
    run_id: str
    status: str = "queued"
    worker_id: str | None = None
    lease_until: datetime | None = None
    fencing_token: int = 0
    attempt_no: int = 1
    side_effect_dispatched: bool = False


@dataclass
class ActionRecord:
    action_id: str
    run_id: str
    owner_user_id: str
    semantic_slot: str
    practice_id: str
    snapshot_id: str
    snapshot_hash: str
    parameter_hash: str
    resource_policy_version: str
    status: str = "proposed"
    version: int = 1
    execution_token: str | None = None
    execution_audience: str = "sandbox-worker"
    execution_nonce: str | None = None
    execution_expires_at: datetime | None = None
    result_idempotency_key: str | None = None
    result_status: str | None = None
    result_payload: dict[str, Any] = field(default_factory=dict)
    result_received_at: datetime | None = None


@dataclass
class ApprovalRecord:
    approval_id: str
    action_id: str
    run_id: str
    owner_user_id: str
    actor_user_id: str
    snapshot_hash: str
    parameter_hash: str
    resource_policy_version: str
    business_version: int
    curriculum_version: str
    authorization_version: str
    expires_at: datetime
    status: str = "pending"
    version: int = 1
    decision_key: str | None = None
    decision: str | None = None
    consumed_at: datetime | None = None


@dataclass
class JournalEventRecord:
    event_id: str
    thread_id: str
    seq: int
    event_type: str
    payload: dict[str, Any]
    run_id: str | None = None
    schema_version: int = 1


@dataclass
class SandboxDispatchOutboxRecord:
    """跨进程 Sandbox 派发 outbox 的一次租约。"""

    event_id: str
    run_id: str
    event_type: str
    payload: dict[str, Any]
    attempts: int = 0
    lease_owner: str | None = None
    lease_until: datetime | None = None
    delivered_at: datetime | None = None


class ClassroomV2UnitOfWork(Protocol):
    """Application UoW：Run／attempt／journal／thread 头同事务提交（H1／H3 意识）。

    实现须在单一 ``commit()`` 边界内落库；禁止各仓储各自 commit。
    """

    def get_thread(self, thread_id: str) -> ThreadRecord | None: ...

    def find_thread_by_goal(self, *, owner_user_id: str, goal_id: str) -> ThreadRecord | None: ...

    def lock_thread(self, thread_id: str) -> ThreadRecord | None: ...

    def save_thread(self, thread: ThreadRecord) -> None: ...

    def create_thread_if_absent(self, thread: ThreadRecord) -> ThreadRecord | None: ...

    def get_run(self, run_id: str) -> RunRecord | None: ...

    def lock_run(self, run_id: str) -> RunRecord | None: ...

    def find_run_by_idempotency(
        self, *, owner_user_id: str, idempotency_key: str
    ) -> RunRecord | None: ...

    def save_run(self, run: RunRecord) -> None: ...

    def get_attempt(self, *, run_id: str, attempt_no: int) -> AttemptRecord | None: ...

    def save_attempt(self, attempt: AttemptRecord) -> None: ...

    def save_job(self, job: RunJobRecord) -> None: ...

    def get_job(self, run_id: str) -> RunJobRecord | None: ...

    def lock_job(self, run_id: str) -> RunJobRecord | None: ...

    def list_claimable_jobs(self, *, limit: int = 10) -> list[RunJobRecord]: ...

    def append_outbox(self, *, event_id: str, run_id: str, event_type: str) -> None: ...

    def claim_sandbox_dispatch(
        self, *, worker_id: str, lease_seconds: int = 60
    ) -> SandboxDispatchOutboxRecord | None: ...

    def ack_sandbox_dispatch(
        self, *, event_id: str, worker_id: str, delivered: bool
    ) -> None: ...

    def get_action(self, action_id: str) -> ActionRecord | None: ...

    def lock_action(self, action_id: str) -> ActionRecord | None: ...

    def find_action_by_slot(self, *, run_id: str, semantic_slot: str) -> ActionRecord | None: ...

    def save_action(self, action: ActionRecord) -> None: ...

    def get_approval(self, approval_id: str) -> ApprovalRecord | None: ...

    def find_approval_by_action(self, action_id: str) -> ApprovalRecord | None: ...

    def lock_approval(self, approval_id: str) -> ApprovalRecord | None: ...

    def save_approval(self, approval: ApprovalRecord) -> None: ...

    def next_journal_seq(self, thread_id: str) -> int: ...

    def append_journal(self, event: JournalEventRecord) -> None: ...

    def list_queued_runs(self, *, limit: int = 10) -> list[RunRecord]: ...

    def list_journal(self, thread_id: str) -> list[JournalEventRecord]:
        """按 seq 升序读已提交 journal（可测路径；PG 实现可后补）。"""
        ...

    def list_journal_after(
        self, thread_id: str, *, after_seq: int, limit: int = 100
    ) -> list[JournalEventRecord]:
        """增量游标：``seq > after_seq``，升序，最多 ``limit`` 条。"""
        ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


class ClassroomV2StoreFactory(Protocol):
    def begin(self) -> ClassroomV2UnitOfWork: ...
