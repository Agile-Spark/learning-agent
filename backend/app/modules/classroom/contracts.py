"""Classroom v2 对外 DTO / 命令形状（契约冻结对齐；可精简）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

TaskSemantics = Literal["explain_execution", "general_tutor", "explicit_help"]
RunIntent = Literal["user_turn", "request_help", "cancel", "retry", "approval"]
RunStatus = Literal[
    "queued",
    "running",
    "waiting",
    "reconciling",
    "cancel_requested",
    "succeeded",
    "failed",
    "cancelled",
    "recovering",
]
RunOutcome = Literal["completed", "limited", "failed", "cancelled"] | None
ApprovalStatus = Literal["pending", "approved", "rejected", "expired", "consumed"]


class ContextRef(BaseModel):
    """已鉴权资源引用（客户端只报引用；语义由服务端解析）。"""

    ref: str
    ref_type: str = Field(description="如 practice_snapshot | curriculum_version")


class AcceptRunCommand(BaseModel):
    """POST /threads/{id}/runs 命令体骨架。"""

    intent: RunIntent
    input: dict[str, Any] = Field(default_factory=dict)
    context_refs: list[ContextRef] = Field(default_factory=list)
    expected_resource_version: int | None = None


class AcceptRunResult(BaseModel):
    run_id: str
    thread_id: str
    status: RunStatus
    task_semantics: TaskSemantics | None = None
    attempt_no: int = 0
    replayed: bool = False


class CreateThreadCommand(BaseModel):
    goal_id: str
    curriculum_version: str
    business_version: int = 0


class ThreadView(BaseModel):
    thread_id: str
    owner_user_id: str
    goal_id: str
    curriculum_version: str
    business_version: int
    active_run_id: str | None
    event_head: int


class ActiveRunSnapshot(BaseModel):
    """快照内 active Run 最小投影（织梦 Session Store）。"""

    run_id: str
    status: RunStatus
    outcome: RunOutcome = None
    original_task_completed: bool | None = None
    task_semantics: TaskSemantics | None = None
    attempt_no: int = 0
    cancel_requested: bool = False


class JournalEventView(BaseModel):
    """公共 journal 事件（classroom.events.v1 形状精简）。"""

    event_id: str
    thread_id: str
    seq: int
    type: str
    schema_version: int = 1
    run_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class ThreadSnapshot(BaseModel):
    """GET .../snapshot 一致性快照（最小字段）。

    重进：取 ``last_seq`` → ``GET .../journal?after_seq=`` 或 SSE ``after_seq``。
    SSE 断开 ≠ 取消；``can_send`` 仅服务端权威（M8）。
    """

    thread_id: str
    goal_id: str
    curriculum_version: str
    business_version: int
    last_seq: int
    can_send: bool
    can_send_block_reason: str | None = None
    active_run: ActiveRunSnapshot | None = None
    messages: list[dict[str, Any]] = Field(default_factory=list)
    notices: list[dict[str, Any]] = Field(default_factory=list)
    draft: dict[str, Any] | None = None
    waiting: dict[str, Any] | None = None
    recent_events: list[JournalEventView] = Field(default_factory=list)


class CancelRunResult(BaseModel):
    run_id: str
    thread_id: str
    status: RunStatus
    cancel_requested: bool
    replayed: bool = False


class JournalPage(BaseModel):
    thread_id: str
    last_seq: int
    after_seq: int
    events: list[JournalEventView]


class MessageView(BaseModel):
    """历史消息投影项（自 journal／权威；不启模型）。"""

    seq: int
    event_id: str
    type: str
    role: Literal["user", "assistant", "system", "notice"] | None = None
    run_id: str | None = None
    content: str | None = None
    parts: list[dict[str, Any]] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)


class MessagesPage(BaseModel):
    """GET .../messages?before_seq= 分页（契约冻结 §4.1）。"""

    thread_id: str
    last_seq: int
    before_seq: int
    has_more: bool = False
    messages: list[MessageView] = Field(default_factory=list)


class ApprovalView(BaseModel):
    approval_id: str
    action_id: str
    snapshot_hash: str
    parameter_hash: str
    expires_at: datetime
    status: ApprovalStatus
    version: int


class ApprovalDecisionCommand(BaseModel):
    decision: Literal["approve", "reject"]
    expected_version: int = Field(ge=1)
