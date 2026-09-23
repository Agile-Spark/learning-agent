"""教学图本地枚举（与契约终名对齐；agents 禁止 import modules）。"""

from __future__ import annotations

from typing import Any, Literal, TypedDict

TaskSemantics = Literal["explain_execution", "general_tutor", "explicit_help"]
ResponseMode = Literal["teach", "limited", "safe"]
RunStatus = Literal["succeeded", "failed"]
RunOutcome = Literal["completed", "limited", "failed"]
RequirementKind = Literal["authority", "task_required", "optional"]
Availability = Literal["ok", "unavailable", "transient"]
NextAction = Literal["reply", "tool_read", "forbidden", "safe"]

PartKind = Literal[
    "text",
    "citation",
    "tool_activity",
    "execution_fact",
    "safe_notice",
    "limited_help",
]


class DependencyItem(TypedDict, total=False):
    requirement: RequirementKind
    availability: Availability
    ref: str
    ref_type: str


class CandidatePart(TypedDict, total=False):
    kind: PartKind
    text: str
    source_ref: str
    binds_task_ref: str
    tool_name: str


class PlanProposal(TypedDict, total=False):
    response_mode: ResponseMode
    next_action: NextAction
    tool_name: str
    arguments: dict[str, Any]
    source_refs: list[str]


class ActionReceipt(TypedDict, total=False):
    tool_name: str
    # observed＝图内占位观察（≠真实工具副作用）
    # executed＝授权工具已产生可证副作用（Fake 副作用记录或生产工具链）
    # 禁止将 observed 改名冒充 executed
    status: Literal["executed", "rejected", "observed"]
    reason: str
    receipt_id: str
    # Fake／Recorded 可测副作用快照（生产真工具可另写 adapter 字段）
    side_effect: dict[str, Any]
