"""教学图 State（可 checkpoint 字段；不含 Session／密钥）。"""

from __future__ import annotations

from typing import Any, NotRequired, TypedDict

from app.agents.classroom.types import (
    ActionReceipt,
    CandidatePart,
    DependencyItem,
    PlanProposal,
    ResponseMode,
    RunOutcome,
    RunStatus,
    TaskSemantics,
)


class TeachingGraphState(TypedDict):
    """单回合教学图状态。

    ``task_semantics`` 必须来自 Run 固定输入（受理写入），节点只读、不可由模型改写。
    """

    run_id: str
    task_semantics: TaskSemantics
    dependency_resolution: list[DependencyItem]
    authorized_source_refs: list[str]
    # 冻检／thread 命名空间（受理／worker 注入；节点只读）
    owner_user_id: NotRequired[str]
    # Fake／Recorded：注入候选；生产由 Reply 节点生成
    fake_candidate_parts: NotRequired[list[CandidatePart]]
    model_candidate_parts: NotRequired[list[CandidatePart]]
    fake_plan: NotRequired[PlanProposal]
    fake_observation: NotRequired[dict[str, Any]]
    # Fake／Recorded：授权工具副作用记录 → observe 发 status=executed（≠改名 observed）
    fake_tool_side_effect: NotRequired[dict[str, Any]]
    allowed_tools: NotRequired[list[str]]

    # 节点填充
    response_mode: NotRequired[ResponseMode]
    authority_ok: NotRequired[bool]
    task_required_ok: NotRequired[bool]
    missing_task_refs: NotRequired[list[str]]
    help_receipt: NotRequired[dict[str, Any] | None]
    plan: NotRequired[PlanProposal]
    gate_decision: NotRequired[str]
    action_receipts: NotRequired[list[ActionReceipt]]
    observations: NotRequired[list[dict[str, Any]]]
    # 可测 Fake 副作用账本（与 action_receipts.executed 对齐；≠生产沙箱）
    fake_side_effects: NotRequired[list[dict[str, Any]]]
    candidate_parts: NotRequired[list[CandidatePart]]
    guard_rejected: NotRequired[list[CandidatePart]]
    guard_reasons: NotRequired[list[str]]
    committed_parts: NotRequired[list[CandidatePart]]
    status: NotRequired[RunStatus]
    outcome: NotRequired[RunOutcome]
    original_task_completed: NotRequired[bool]
    route_trace: NotRequired[list[str]]
